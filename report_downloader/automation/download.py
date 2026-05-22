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
    # The worker should have called wait_for_ready already, but call it again
    # defensively in case we're re-entered from a previous run-and-download.
    wait_for_ready(page, timeout_ms=execute_timeout_ms)

    page.locator("#execute_button").click()
    try:
        wait_for_ready(page, timeout_ms=execute_timeout_ms)
    except Exception as e:
        raise ResultsTimedOut(f"Report did not finish within {execute_timeout_ms // 1000}s") from e

    # Open Results dropdown
    results_toggle = page.locator(
        "a.dropdown-toggle:has-text('Results'), button:has-text('Results'), a:has-text('Results')"
    ).first
    results_toggle.click()

    pdf_item = page.locator(
        "a:has-text('View PDF Result'), li:has-text('View PDF Result') a"
    ).first
    if pdf_item.count() == 0:
        raise PdfExportFailed("'View PDF Result' option not found in Results dropdown")

    try:
        with page.expect_download(timeout=download_timeout_ms) as dl_info:
            pdf_item.click()
        downloaded = dl_info.value
    except Exception as e:
        raise PdfExportFailed("PDF download did not start within timeout") from e

    target_name = build_filename(client, start_date)
    target_path = resolve_unique_path(output_dir / target_name)
    downloaded.save_as(target_path)
    return target_path
