"""Run the report and capture the PDF download.

The site's behaviour:
- Navigating to /SWExecuteReport for *Client Time Dashboard V5* auto-runs the
  report with the previous session's parameters. While that run is in
  progress, the Execute button is replaced by a Cancel button.
- After execution completes, the Execute button reappears and is enabled.
- Clicking Execute re-runs with the currently-set filter values.

`wait_for_ready` is used twice by the worker:
  1. Right after opening the report tab — wait for the initial auto-run.
  2. Inside `run_report_and_download` — wait for the explicit Execute click.

It polls for visibility (not DOM-detach) because the site keeps hidden
modal-template progress-bar elements in the DOM permanently.
"""
from __future__ import annotations

import time
from datetime import date
from pathlib import Path

from playwright.sync_api import Page

from report_downloader.naming import build_filename, resolve_unique_path


class ResultsTimedOut(Exception):
    pass


class PdfExportFailed(Exception):
    pass


class ExcelExportFailed(Exception):
    pass


_PROGRESS_SELECTORS = ".progress, .progress-bar, [role='progressbar']"


def _any_progress_visible(page: Page) -> bool:
    """True if at least one progress indicator is currently visible.

    Returns False on any exception (page navigating, frame detached, etc.).
    Callers should treat "False" as "couldn't determine — try again".
    """
    try:
        bars = page.locator(_PROGRESS_SELECTORS)
        n = bars.count()
    except Exception:
        return False
    for i in range(n):
        try:
            if bars.nth(i).is_visible(timeout=200):
                return True
        except Exception:
            continue
    return False


def _execute_button_busy(page: Page) -> bool:
    """True iff #execute_button currently shows 'Cancel' (execution in progress)."""
    try:
        info = page.evaluate(
            """() => {
                const b = document.getElementById('execute_button');
                if (!b) return null;
                return {
                    text: (b.textContent || '').trim(),
                    cls: (b.className || '').toString(),
                };
            }"""
        )
        if not info:
            return False
        text = (info.get("text") or "").strip().lower()
        cls = (info.get("cls") or "").lower()
        return text == "cancel" or "btn-warning" in cls
    except Exception:
        return False


def _wait_for_execution_started(page: Page, *, timeout_ms: int = 15_000, step_ms: int = 250) -> bool:
    """Wait until execution has visibly STARTED (Cancel button OR progress bar).

    Returns True if we observed the busy state, False on timeout. Failing to
    observe is not fatal — sometimes the report completes faster than our
    polling interval — but seeing it lets us avoid a false-positive 'ready'
    before the page has even started navigating.
    """
    elapsed = 0
    while elapsed < timeout_ms:
        try:
            if page.is_closed():
                return False
        except Exception:
            pass
        if _execute_button_busy(page) or _any_progress_visible(page):
            return True
        time.sleep(step_ms / 1000.0)
        elapsed += step_ms
    return False


def _execute_button_ready(page: Page) -> bool:
    """True iff #execute_button currently shows 'Execute' (not 'Cancel').

    The same DOM element is reused for both states:
      - Running: text='Cancel', class includes 'btn-warning'
      - Ready:   text='Execute', class includes 'btn-success'
    Checking text/class is the only reliable way to know the report has
    finished, because the element is visible and enabled in both states.
    """
    try:
        info = page.evaluate(
            """() => {
                const b = document.getElementById('execute_button');
                if (!b) return null;
                if (b.disabled) return null;
                const r = b.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) return null;
                const s = window.getComputedStyle(b);
                if (s.display === 'none' || s.visibility === 'hidden') return null;
                return {
                    text: (b.textContent || '').trim(),
                    cls: (b.className || '').toString(),
                };
            }"""
        )
        if not info:
            return False
        text = (info.get("text") or "").strip().lower()
        cls = (info.get("cls") or "").lower()
        return text == "execute" or "btn-success" in cls
    except Exception:
        return False


def wait_for_ready(page: Page, *, timeout_ms: int = 300_000, step_ms: int = 500) -> None:
    """Wait until no progress indicator is visible AND #execute_button is 'Execute'.

    Uses OS-level time.sleep rather than page.wait_for_timeout so the polling
    loop survives heavy page navigation without our sleep call itself raising.

    Tolerates a continuous burst of transient errors lasting up to 20 seconds
    (e.g. the long server round-trip when generating a fresh report) before
    treating the page as unreachable.
    """
    deadline = time.monotonic() + (timeout_ms / 1000.0)
    error_burst_start: float | None = None
    last_error: Exception | None = None
    error_burst_limit_s = 20.0

    while time.monotonic() < deadline:
        # If the page itself was closed, no amount of polling will help.
        try:
            if page.is_closed():
                raise ResultsTimedOut(
                    "Report page was closed before wait_for_ready could complete"
                )
        except ResultsTimedOut:
            raise
        except Exception:
            pass  # is_closed() itself raising is fine

        try:
            no_progress = not _any_progress_visible(page)
            ready = _execute_button_ready(page)
            if no_progress and ready:
                return
            # Got a clean read — reset the error burst window
            error_burst_start = None
        except Exception as e:
            last_error = e
            now = time.monotonic()
            if error_burst_start is None:
                error_burst_start = now
            elif (now - error_burst_start) >= error_burst_limit_s:
                raise ResultsTimedOut(
                    f"Report page unreachable for {error_burst_limit_s:.0f}+ seconds. "
                    f"Last error: {type(e).__name__}: {e}"
                ) from None

        # OS-level sleep — independent of page state.
        time.sleep(step_ms / 1000.0)

    msg = (
        f"Report did not reach 'ready' state within {timeout_ms // 1000}s "
        f"(execute_button never returned to 'Execute' state)."
    )
    if last_error is not None:
        msg += f" Last transient error: {type(last_error).__name__}: {last_error}"
    raise ResultsTimedOut(msg)


def _first_visible(page: Page, selector: str) -> object | None:
    """Return the first visible Locator match for selector, or None."""
    loc = page.locator(selector)
    n = loc.count()
    for i in range(n):
        try:
            if loc.nth(i).is_visible(timeout=200):
                return loc.nth(i)
        except Exception:
            continue
    return None


def _wait_for_any_visible(page: Page, selector: str, *, timeout_ms: int, step_ms: int = 300):
    """Poll for any visible match of `selector`. Returns the Locator or None."""
    elapsed = 0
    while elapsed < timeout_ms:
        found = _first_visible(page, selector)
        if found is not None:
            return found
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms
    return None


def _open_results_dropdown_for(
    page: Page,
    item_text: str,
    *,
    timeout_ms: int = 5_000,
    failure_exc: type = PdfExportFailed,
) -> None:
    """Open the Results dropdown and wait for `item_text` to become visible."""
    selector = f"a:has-text('{item_text}')"
    if _first_visible(page, selector) is not None:
        return
    toggle = (
        _first_visible(page, "a.dropdown-toggle:has-text('Results')")
        or _first_visible(page, "button:has-text('Results')")
        or _first_visible(page, "a:has-text('Results')")
    )
    if toggle is None:
        raise failure_exc("Results dropdown toggle not found on the page")
    toggle.click()
    visible_item = _wait_for_any_visible(page, selector, timeout_ms=timeout_ms)
    if visible_item is None:
        raise failure_exc(
            f"Results dropdown did not show '{item_text}' within {timeout_ms // 1000}s"
        )


def _pick_pdf_download(captured: list):
    """From the list of captured Download objects, return the most-likely PDF.

    Strategy: prefer a download whose suggested filename ends with '.pdf';
    otherwise fall back to the first capture.
    """
    for d in captured:
        try:
            suggested = (d.suggested_filename or "").lower()
        except Exception:
            suggested = ""
        if suggested.endswith(".pdf"):
            return d
    return captured[0]


def _pick_xlsx_download(captured: list):
    """From captured downloads, prefer .xlsx or .xls; fall back to first."""
    for d in captured:
        try:
            suggested = (d.suggested_filename or "").lower()
        except Exception:
            suggested = ""
        if suggested.endswith(".xlsx") or suggested.endswith(".xls"):
            return d
    return captured[0]


def run_report_and_download(
    page: Page,
    *,
    client: str,
    start_date: date,
    output_dir: Path,
    filename_suffix: str,
    execute_timeout_ms: int = 300_000,
    download_timeout_ms: int = 300_000,
    extra_settle_ms: int = 2_000,
) -> Path:
    """Click Execute, wait for completion, export PDF, save under output_dir. Return saved path.

    Args:
        filename_suffix: Trailing word(s) before .pdf in the saved filename,
            e.g. 'Total Effort' or 'Momentum'. Passed through to build_filename.
        download_timeout_ms: maximum time to wait for the FIRST download event
            after clicking 'View PDF Result'. Default is 3 minutes — larger
            clients with more data take longer server-side to generate.
        extra_settle_ms: after the first download is captured, wait this many
            additional milliseconds before picking one. Lets us prefer a later
            '.pdf'-suffixed download over an earlier non-PDF event (e.g. a
            redirect stub).
    """
    # Pre-condition: page must be in a ready state before we click Execute.
    wait_for_ready(page, timeout_ms=execute_timeout_ms)

    page.locator("#execute_button").click()

    # CRITICAL: the page typically navigates after the Execute click, but the
    # button can briefly remain visible in its 'Execute' state before the
    # form submission kicks off. If we go straight into wait_for_ready, we
    # can see that stale 'Execute' state and falsely conclude the report
    # finished before it even started — then race the navigation when we
    # try to open the Results dropdown.
    #
    # Block here until we either observe the busy state (button changed to
    # 'Cancel' or a progress bar appeared) or 15s elapse. If we never see
    # the busy state, the execute may have been a no-op (e.g. report
    # cached server-side), and proceeding is the right thing to do.
    _wait_for_execution_started(page, timeout_ms=15_000)

    try:
        wait_for_ready(page, timeout_ms=execute_timeout_ms)
    except ResultsTimedOut:
        # Already has a useful message — re-raise as-is.
        raise
    except Exception as e:
        # Unexpected exception class — wrap with the real type + message.
        raise ResultsTimedOut(
            f"Report wait failed after Execute click: {type(e).__name__}: {e}"
        ) from e

    # Open the Results dropdown (idempotent — skips if already open).
    _open_results_dropdown_for(page, "View PDF Result", timeout_ms=10_000)

    pdf_item = _first_visible(page, "a:has-text('View PDF Result')")
    if pdf_item is None:
        raise PdfExportFailed("'View PDF Result' option not visible in Results dropdown")

    # Capture downloads at the context level so popup-initiated downloads are
    # also caught. Hook every existing page AND any new page opened later.
    context = page.context
    captured: list = []
    new_pages: list = []

    def _on_download(dl):
        captured.append(dl)

    def _hook_page(p):
        try:
            p.on("download", _on_download)
        except Exception:
            pass

    def _on_new_page(p):
        new_pages.append(p)
        _hook_page(p)

    for existing in context.pages:
        _hook_page(existing)
    context.on("page", _on_new_page)

    try:
        try:
            pdf_item.click()
        except Exception as e:
            raise PdfExportFailed(f"Click on 'View PDF Result' failed: {e}") from None

        # Poll for the FIRST download event.
        elapsed = 0
        step_ms = 500
        while elapsed < download_timeout_ms and not captured:
            try:
                page.wait_for_timeout(step_ms)
            except Exception:
                break
            elapsed += step_ms

        if not captured:
            urls = []
            for p in new_pages:
                try:
                    urls.append(p.url)
                except Exception:
                    pass
            detail = f" New pages opened: {urls}" if urls else " No new pages opened."
            raise PdfExportFailed(
                f"PDF download did not start within {download_timeout_ms // 1000}s."
                + detail
            )

        # Once the first event fires, wait briefly for any follow-up
        # downloads — sometimes a stub event fires before the real PDF.
        try:
            page.wait_for_timeout(extra_settle_ms)
        except Exception:
            pass

        downloaded = _pick_pdf_download(captured)
        target_name = build_filename(client, start_date, suffix=filename_suffix)
        target_path = resolve_unique_path(output_dir / target_name)

        # save_as is documented to block until the download is fully copied.
        try:
            downloaded.save_as(target_path)
        except Exception as e:
            raise PdfExportFailed(f"save_as failed for {target_path.name}: {e}") from None

        # Defensive: confirm the download finished and the file is on disk
        # with reasonable size before we let the caller move on to the next
        # client. Without this we have observed iterating ahead before the
        # PDF was fully written, which corrupted the previous client's file.
        try:
            actual = downloaded.path()
            if actual is None or not Path(str(actual)).exists():
                raise PdfExportFailed(
                    f"Playwright reports download.path() missing for {target_name}"
                )
        except Exception as e:
            # path() can raise if the browser context was closed; tolerate
            # only if our copy already exists with non-zero size.
            if not (target_path.exists() and target_path.stat().st_size > 0):
                raise PdfExportFailed(
                    f"Download did not complete cleanly for {target_name}: {e}"
                ) from None

        if not target_path.exists():
            raise PdfExportFailed(f"Saved PDF missing at {target_path}")
        if target_path.stat().st_size == 0:
            try:
                target_path.unlink()
            except Exception:
                pass
            raise PdfExportFailed(f"Saved PDF is empty (0 bytes) at {target_path.name}")

        # Only NOW is it safe to close popup tabs (the download is fully
        # written and we don't need the page anymore).
        for p in new_pages:
            try:
                p.close()
            except Exception:
                pass

        return target_path
    finally:
        # Detach the listeners we installed so they don't accumulate across
        # consecutive client iterations and fire into dead lists.
        try:
            context.remove_listener("page", _on_new_page)
        except Exception:
            pass
        for p in list(context.pages):
            try:
                p.remove_listener("download", _on_download)
            except Exception:
                pass


def download_excel_result(
    page: Page,
    *,
    client: str,
    start_date: date,
    output_dir: Path,
    filename_suffix: str,
    download_timeout_ms: int = 300_000,
    extra_settle_ms: int = 2_000,
) -> Path:
    """Open the Results dropdown on an already-executed report and download the Excel export.

    The report must already be in a ready state (PDF was just downloaded).
    Does NOT re-execute the report — it only re-opens the dropdown.
    """
    _open_results_dropdown_for(page, "View Excel Result", timeout_ms=10_000, failure_exc=ExcelExportFailed)

    excel_item = _first_visible(page, "a:has-text('View Excel Result')")
    if excel_item is None:
        raise ExcelExportFailed("'View Excel Result' option not visible in Results dropdown")

    context = page.context
    captured: list = []
    new_pages: list = []

    def _on_download(dl):
        captured.append(dl)

    def _hook_page(p):
        try:
            p.on("download", _on_download)
        except Exception:
            pass

    def _on_new_page(p):
        new_pages.append(p)
        _hook_page(p)

    for existing in context.pages:
        _hook_page(existing)
    context.on("page", _on_new_page)

    try:
        try:
            excel_item.click()
        except Exception as e:
            raise ExcelExportFailed(f"Click on 'View Excel Result' failed: {e}") from None

        elapsed = 0
        step_ms = 500
        while elapsed < download_timeout_ms and not captured:
            try:
                page.wait_for_timeout(step_ms)
            except Exception:
                break
            elapsed += step_ms

        if not captured:
            raise ExcelExportFailed(
                f"Excel download did not start within {download_timeout_ms // 1000}s."
            )

        try:
            page.wait_for_timeout(extra_settle_ms)
        except Exception:
            pass

        downloaded = _pick_xlsx_download(captured)
        target_name = build_filename(client, start_date, suffix=filename_suffix, ext=".xlsx")
        target_path = resolve_unique_path(output_dir / target_name)

        try:
            downloaded.save_as(target_path)
        except Exception as e:
            raise ExcelExportFailed(f"save_as failed for {target_path.name}: {e}") from None

        try:
            actual = downloaded.path()
            if actual is None or not Path(str(actual)).exists():
                raise ExcelExportFailed(
                    f"Playwright reports download.path() missing for {target_name}"
                )
        except Exception as e:
            if not (target_path.exists() and target_path.stat().st_size > 0):
                raise ExcelExportFailed(
                    f"Download did not complete cleanly for {target_name}: {e}"
                ) from None

        if not target_path.exists():
            raise ExcelExportFailed(f"Saved Excel missing at {target_path}")
        if target_path.stat().st_size == 0:
            try:
                target_path.unlink()
            except Exception:
                pass
            raise ExcelExportFailed(f"Saved Excel is empty (0 bytes) at {target_path.name}")

        for p in new_pages:
            try:
                p.close()
            except Exception:
                pass

        return target_path
    finally:
        try:
            context.remove_listener("page", _on_new_page)
        except Exception:
            pass
        for p in list(context.pages):
            try:
                p.remove_listener("download", _on_download)
            except Exception:
                pass
