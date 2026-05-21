"""Playwright lifecycle + login screen detection and submission."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright


class LoginFailed(Exception):
    pass


@contextmanager
def launch(*, headless: bool, downloads_dir: Path) -> Iterator[tuple[Browser, BrowserContext, Page]]:
    """Launch Chromium, yield (browser, context, page); guarantee close on exit."""
    downloads_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        try:
            yield browser, context, page
        finally:
            context.close()
            browser.close()


def is_login_screen(page: Page) -> bool:
    """Login is visible when both username and password inputs are present."""
    return (
        page.locator("input[name='username'], input#username").count() > 0
        and page.locator("input[type='password']").count() > 0
    )


def login(page: Page, *, username: str, password: str, timeout_ms: int = 15_000) -> None:
    """Fill credentials and submit. Raise LoginFailed if the login form is still showing afterward."""
    page.locator("input[name='username'], input#username").first.fill(username)
    page.locator("input[type='password']").first.fill(password)
    # Submit by clicking the visible Login button or pressing Enter
    submit = page.locator("button:has-text('Login'), input[type='submit']").first
    if submit.count() > 0:
        submit.click()
    else:
        page.locator("input[type='password']").first.press("Enter")
    # Wait for either the form to disappear or a visible error
    try:
        page.wait_for_function(
            "() => !document.querySelector(\"input[type='password']\")",
            timeout=timeout_ms,
        )
    except Exception as e:
        raise LoginFailed("Login form still visible after submit — check credentials") from e
