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

from datetime import date
from pathlib import Path

from playwright.sync_api import Page

from report_downloader.naming import build_filename, resolve_unique_path


class ResultsTimedOut(Exception):
    pass


class PdfExportFailed(Exception):
    pass


_PROGRESS_SELECTORS = ".progress, .progress-bar, [role='progressbar']"


def _any_progress_visible(page: Page) -> bool:
    """True if at least one progress indicator is currently visible."""
    bars = page.locator(_PROGRESS_SELECTORS)
    n = bars.count()
    for i in range(n):
        try:
            if bars.nth(i).is_visible(timeout=200):
                return True
        except Exception:
            continue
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
    """Wait until no progress indicator is visible AND #execute_button is interactable."""
    elapsed = 0
    while elapsed < timeout_ms:
        if not _any_progress_visible(page) and _execute_button_ready(page):
            return
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms
    raise ResultsTimedOut(
        f"Report did not reach 'ready' state within {timeout_ms // 1000}s "
        f"(execute_button not enabled or a progress bar remained visible)."
    )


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


def _open_results_dropdown(page: Page, *, timeout_ms: int = 5_000) -> None:
    """Click the Results dropdown if it's not already showing menu items."""
    # If a PDF item is already visible, the menu is open.
    if _first_visible(page, "a:has-text('View PDF Result')") is not None:
        return
    toggle = (
        _first_visible(page, "a.dropdown-toggle:has-text('Results')")
        or _first_visible(page, "button:has-text('Results')")
        or _first_visible(page, "a:has-text('Results')")
    )
    if toggle is None:
        raise PdfExportFailed("Results dropdown toggle not found on the page")
    toggle.click()
    visible_item = _wait_for_any_visible(
        page,
        "a:has-text('View PDF Result')",
        timeout_ms=timeout_ms,
    )
    if visible_item is None:
        raise PdfExportFailed(
            f"Results dropdown did not show 'View PDF Result' within {timeout_ms // 1000}s"
        )


def run_report_and_download(
    page: Page,
    *,
    client: str,
    start_date: date,
    output_dir: Path,
    execute_timeout_ms: int = 300_000,
    download_timeout_ms: int = 60_000,
) -> Path:
    """Click Execute, wait for completion, export PDF, save under output_dir. Return saved path."""
    # Pre-condition: page must be in a ready state before we click Execute.
    wait_for_ready(page, timeout_ms=execute_timeout_ms)

    page.locator("#execute_button").click()
    try:
        wait_for_ready(page, timeout_ms=execute_timeout_ms)
    except Exception as e:
        raise ResultsTimedOut(f"Report did not finish within {execute_timeout_ms // 1000}s") from e

    # Open the Results dropdown (idempotent — skips if already open).
    _open_results_dropdown(page, timeout_ms=10_000)

    pdf_item = _first_visible(page, "a:has-text('View PDF Result')")
    if pdf_item is None:
        raise PdfExportFailed("'View PDF Result' option not visible in Results dropdown")

    # Capture downloads at the context level so popup-initiated downloads are
    # also caught. Hook every existing page AND any new page opened later.
    context = page.context
    captured: list = []

    def _on_download(dl):
        captured.append(dl)

    def _hook_page(p):
        try:
            p.on("download", _on_download)
        except Exception:
            pass

    for existing in context.pages:
        _hook_page(existing)
    context.on("page", _hook_page)

    # Also wait for new pages — if the PDF opens in a popup tab we want to
    # close it afterwards (so subsequent clients don't pile up extra tabs).
    new_pages: list = []

    def _on_new_page(p):
        new_pages.append(p)

    context.on("page", _on_new_page)

    try:
        pdf_item.click()
    except Exception as e:
        raise PdfExportFailed(f"Click on 'View PDF Result' failed: {e}") from None

    # Poll for a download event from any page in the context.
    elapsed = 0
    step_ms = 500
    while elapsed < download_timeout_ms and not captured:
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms

    if not captured:
        # Helpful diagnostics: did a new page open at least?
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

    downloaded = captured[0]
    target_name = build_filename(client, start_date)
    target_path = resolve_unique_path(output_dir / target_name)
    downloaded.save_as(target_path)

    # Tidy up any popup tabs the export may have opened so the next client
    # doesn't see a stale or in-progress popup.
    for p in new_pages:
        try:
            p.close()
        except Exception:
            pass

    return target_path
