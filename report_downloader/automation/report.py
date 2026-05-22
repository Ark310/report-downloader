"""Find and open the 'Client Time Dashboard V5' report from the report list."""
from __future__ import annotations

from playwright.sync_api import BrowserContext, Page

REPORT_NAME = "Client Time Dashboard V5"


class ReportNotFound(Exception):
    pass


def open_report(context: BrowserContext, page: Page, *, timeout_ms: int = 15_000) -> Page:
    """Click the report link; return the new tab's Page once #execute_button is visible."""
    link = page.locator(f"a:has-text('{REPORT_NAME}')").first
    if link.count() == 0:
        raise ReportNotFound(f"Report '{REPORT_NAME}' not found in the report list")
    with context.expect_page(timeout=timeout_ms) as popup_info:
        link.click()
    new_page = popup_info.value
    new_page.wait_for_selector("#execute_button", timeout=timeout_ms)
    return new_page
