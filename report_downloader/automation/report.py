"""Find and open the 'Client Time Dashboard V5' report from the report list."""
from __future__ import annotations

from playwright.sync_api import BrowserContext, Page

REPORT_NAME = "Client Time Dashboard V5"


class ReportNotFound(Exception):
    pass


def open_report(context: BrowserContext, page: Page, *, timeout_ms: int = 30_000) -> Page:
    """Wait for the report link to appear, click it, and return the new tab's Page."""
    link_selector = f"a:has-text('{REPORT_NAME}')"
    try:
        page.locator(link_selector).first.wait_for(state="visible", timeout=timeout_ms)
    except Exception:
        raise ReportNotFound(
            f"Report '{REPORT_NAME}' did not appear in the report list within "
            f"{timeout_ms // 1000}s. The report list may have failed to load — "
            f"check the open browser to verify."
        ) from None

    link = page.locator(link_selector).first
    with context.expect_page(timeout=timeout_ms) as popup_info:
        link.click()
    new_page = popup_info.value
    new_page.wait_for_load_state("load", timeout=timeout_ms)
    new_page.wait_for_selector("#execute_button", timeout=timeout_ms)
    return new_page
