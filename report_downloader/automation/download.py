"""Run the report and capture the PDF download."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from playwright.sync_api import Page

from report_downloader.naming import build_filename, resolve_unique_path


class ResultsTimedOut(Exception):
    pass


class PdfExportFailed(Exception):
    pass


# Selectors for the post-Execute progress indicator. The site uses a Bootstrap
# progress bar; we wait for any of these signals to clear.
_PROGRESS_SELECTORS = ".progress, .progress-bar, [role='progressbar']"


def _wait_for_results_loaded(page: Page, *, timeout_ms: int = 300_000) -> None:
    """Wait until the post-Execute progress bar is gone and #execute_button is enabled."""
    # 1. Wait for the progress bar to disappear (or never appear)
    try:
        page.wait_for_selector(_PROGRESS_SELECTORS, state="detached", timeout=timeout_ms)
    except Exception:
        # If it never appeared / was already gone, fall through to the next signal
        pass
    # 2. Wait for navigation/refresh to settle
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    # 3. Confirm execute_button is interactable again
    page.wait_for_function(
        "() => { const b = document.getElementById('execute_button'); "
        "return b && !b.disabled; }",
        timeout=timeout_ms,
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
    page.locator("#execute_button").click()
    try:
        _wait_for_results_loaded(page, timeout_ms=execute_timeout_ms)
    except Exception as e:
        raise ResultsTimedOut(f"Report did not finish within {execute_timeout_ms // 1000}s") from e

    # Open Results dropdown
    results_toggle = page.locator(
        "button:has-text('Results'), a:has-text('Results')"
    ).first
    results_toggle.click()

    pdf_item = page.locator("a:has-text('View PDF Result'), li:has-text('View PDF Result') a").first
    if pdf_item.count() == 0:
        raise PdfExportFailed("'View PDF Result' option not found in Results dropdown")

    try:
        with page.expect_download(timeout=download_timeout_ms) as dl_info:
            pdf_item.click()
        download = dl_info.value
    except Exception as e:
        raise PdfExportFailed("PDF download did not start within timeout") from e

    target_name = build_filename(client, start_date)
    target_path = resolve_unique_path(output_dir / target_name)
    download.save_as(target_path)
    return target_path
