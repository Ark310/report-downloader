"""Find and open a named report from the post-login report list.

After login the user lands on a default panel (e.g. Personal items). To
reach the report list we may need to click the left-sidebar 'Reports' nav
item first. We try that lazily — only if the report link isn't already
visible — so re-entering the page on later runs is also handled.
"""
from __future__ import annotations

from playwright.sync_api import BrowserContext, Page


class ReportNotFound(Exception):
    pass


class WrongReportPage(Exception):
    """The tab that opened is not a report parameters page."""


def close_stray_pages(context: BrowserContext, *, keep: Page) -> int:
    """Close every tab in the context except `keep`. Returns how many closed.

    This exists because of a real failure. On a slow day the first report's
    30s wait for its tab expired, the worker logged the failure and moved to
    the next report — and the first tab then opened late. The next report's
    `context.expect_page()` returns the next page to open *anywhere in the
    context*, so it swallowed that orphan. Every downstream check passed,
    because every report parameters page has an `#execute_button`, and the
    second report proceeded to drive the first report's page. Its date
    filters sit at different indices, so all 31 clients failed on a missing
    selector in under a second.

    Clearing strays before the click means `expect_page` can only return the
    tab that click produced. It is a cheaper and far more robust guarantee
    than trying to fingerprint a page after the fact.
    """
    closed = 0
    for page in list(getattr(context, "pages", [])):
        if page is keep:
            continue
        try:
            if page.is_closed():
                continue
            page.close()
            closed += 1
        except Exception:
            # A tab that refuses to close is not worth failing the run over;
            # the identity check below is the second line of defence.
            continue
    return closed


_REPORTS_NAV_SELECTORS = (
    'a:text-is("Reports")',
    'a:has-text("Reports"):not(:has-text("Common")):not(:has-text("My"))',
    'li > a:has-text("Reports")',
    '[data-target]:has-text("Reports")',
    '[role="tab"]:text-is("Reports")',
)


def _try_open_reports_panel(page: Page, *, timeout_ms: int = 5_000) -> bool:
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


def _wait_for_report_link_visible(page: Page, link_text: str, *, timeout_ms: int) -> bool:
    elapsed = 0
    step_ms = 500
    selector = f"a:has-text('{link_text}')"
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


def open_report(
    context: BrowserContext,
    page: Page,
    link_text: str,
    *,
    timeout_ms: int = 90_000,
) -> Page:
    """Click the named report link; return the new tab's Page once #execute_button is visible.

    The default timeout is 90s rather than 30s: on the run this was reported
    from, logging in alone took 29 seconds, and the first report's 30s wait
    expired while the site was still working. A wait that expires while the
    server is merely slow turns a slow run into a failed one.
    """
    if not _wait_for_report_link_visible(page, link_text, timeout_ms=3_000):
        clicked = _try_open_reports_panel(page)
        if not clicked:
            raise ReportNotFound(
                f"Could not find the 'Reports' nav item to open the report list. "
                f"Check the open browser to confirm you're on the post-login page."
            )
        if not _wait_for_report_link_visible(page, link_text, timeout_ms=timeout_ms):
            raise ReportNotFound(
                f"Report '{link_text}' did not appear in the report list within "
                f"{timeout_ms // 1000}s after clicking 'Reports'. The list may "
                f"have failed to load — check the open browser."
            )

    # Before clicking, not after: a tab left over from a previous report's
    # expired wait is exactly what expect_page() would otherwise return.
    close_stray_pages(context, keep=page)

    link = page.locator(f"a:has-text('{link_text}')").first
    try:
        with context.expect_page(timeout=timeout_ms) as popup_info:
            link.click()
        new_page = popup_info.value
    except Exception as exc:
        raise ReportNotFound(
            f"Report {link_text!r} did not open a tab within "
            f"{timeout_ms // 1000}s: {exc}"
        ) from exc

    try:
        new_page.wait_for_load_state("load", timeout=timeout_ms)
        new_page.wait_for_selector("#execute_button", timeout=timeout_ms)
    except Exception as exc:
        # Leaving a rejected tab open makes it the next report's orphan —
        # the precise bug this function was fixed for.
        try:
            new_page.close()
        except Exception:
            pass
        raise WrongReportPage(
            f"The tab opened for {link_text!r} is not a report parameters page "
            f"(no #execute_button within {timeout_ms // 1000}s): {exc}"
        ) from exc
    return new_page
