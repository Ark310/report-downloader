"""Find and open the 'Client Time Dashboard V5' report from the report list.

After login the user lands on a default panel (e.g. Personal items). To
reach the report list we may need to click the left-sidebar "Reports" nav
item first. We try that lazily — only if the report link isn't already
visible — so re-entering the page on later runs is also handled.
"""
from __future__ import annotations

from playwright.sync_api import BrowserContext, Page

REPORT_NAME = "Client Time Dashboard V5"


class ReportNotFound(Exception):
    pass


# Candidate selectors for the left-sidebar "Reports" nav item. Tried in order;
# first visible match wins. `:text-is("Reports")` is exact text (case-sensitive)
# so it won't collide with "Common reports" / "Personal items" etc.
_REPORTS_NAV_SELECTORS = (
    'a:text-is("Reports")',
    'a:has-text("Reports"):not(:has-text("Common")):not(:has-text("My"))',
    'li > a:has-text("Reports")',
    '[data-target]:has-text("Reports")',
    '[role="tab"]:text-is("Reports")',
)


def _try_open_reports_panel(page: Page, *, timeout_ms: int = 5_000) -> bool:
    """Try to click a visible 'Reports' nav item. Returns True if a click happened."""
    for sel in _REPORTS_NAV_SELECTORS:
        try:
            loc = page.locator(sel)
            n = loc.count()
            for i in range(n):
                item = loc.nth(i)
                try:
                    if item.is_visible(timeout=500):
                        item.click(timeout=timeout_ms)
                        return True
                except Exception:
                    continue
        except Exception:
            continue
    return False


def _wait_for_report_link_visible(page: Page, *, timeout_ms: int) -> bool:
    """Poll for the report link being visible. Returns True if found within timeout."""
    elapsed = 0
    step_ms = 500
    selector = f"a:has-text('{REPORT_NAME}')"
    while elapsed < timeout_ms:
        try:
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible(timeout=500):
                return True
        except Exception:
            pass
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms
    return False


def open_report(context: BrowserContext, page: Page, *, timeout_ms: int = 30_000) -> Page:
    """Click the report link; return the new tab's Page once #execute_button is visible.

    Handles the case where the report list isn't shown by default after login by
    clicking the left-sidebar 'Reports' nav item first.
    """
    # First check: is the link already visible? (e.g. if Reports panel was already open)
    if not _wait_for_report_link_visible(page, timeout_ms=3_000):
        # Not visible — try opening the Reports panel
        clicked = _try_open_reports_panel(page)
        if not clicked:
            raise ReportNotFound(
                f"Could not find the 'Reports' nav item to open the report list. "
                f"Check the open browser to confirm you're on the post-login page."
            )
        # Now wait for the link with the full timeout
        if not _wait_for_report_link_visible(page, timeout_ms=timeout_ms):
            raise ReportNotFound(
                f"Report '{REPORT_NAME}' did not appear in the report list within "
                f"{timeout_ms // 1000}s after clicking 'Reports'. The list may "
                f"have failed to load — check the open browser."
            )

    link = page.locator(f"a:has-text('{REPORT_NAME}')").first
    with context.expect_page(timeout=timeout_ms) as popup_info:
        link.click()
    new_page = popup_info.value
    new_page.wait_for_load_state("load", timeout=timeout_ms)
    new_page.wait_for_selector("#execute_button", timeout=timeout_ms)
    return new_page
