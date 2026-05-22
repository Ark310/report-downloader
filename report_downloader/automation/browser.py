"""Playwright lifecycle + login screen detection and submission."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from playwright.sync_api import Browser, BrowserContext, Locator, Page, sync_playwright


class LoginFailed(Exception):
    pass


_USERNAME_SELECTORS = (
    "input[name='username']",
    "input#username",
    "input[type='email']",
    "input[name='email']",
    "input[type='text']",
)
_PASSWORD_SELECTOR = "input[type='password']"
_SUBMIT_SELECTORS = (
    "button[type='submit']",
    "input[type='submit']",
    "button:has-text('Login')",
    "button:has-text('Log in')",
    "button:has-text('Sign in')",
)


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


def _first_visible(page: Page, selector: str) -> Optional[Locator]:
    """Return the first visible element matching `selector`, or None if none are visible."""
    loc = page.locator(selector)
    n = loc.count()
    for i in range(n):
        item = loc.nth(i)
        try:
            if item.is_visible():
                return item
        except Exception:
            continue
    return None


def _first_visible_any(page: Page, selectors: tuple[str, ...]) -> Optional[Locator]:
    for sel in selectors:
        loc = _first_visible(page, sel)
        if loc is not None:
            return loc
    return None


def is_login_screen(page: Page, *, wait_ms: int = 10_000) -> bool:
    """Return True if a login form appears within `wait_ms`.

    Polls for a visible password input first (the most reliable signal of a login form).
    If no password input becomes visible within the window, assume the user is already
    authenticated.
    """
    try:
        page.locator(_PASSWORD_SELECTOR).first.wait_for(state="visible", timeout=wait_ms)
    except Exception:
        return False
    return _first_visible_any(page, _USERNAME_SELECTORS) is not None


def _safe_fill(field: Locator, value: str, *, timeout_ms: int) -> None:
    """Fill, falling back to focus+type if Playwright's actionability check rejects fill.

    Errors are re-raised with the value stripped so credentials never appear in messages.
    """
    try:
        field.click(timeout=timeout_ms)
    except Exception:
        # Some forms accept fill without prior focus; ignore click failures
        pass
    try:
        field.fill(value, timeout=timeout_ms)
        return
    except Exception:
        # Fall back to type-character-by-character which doesn't require fill's actionability
        try:
            field.press_sequentially(value, delay=20, timeout=timeout_ms)
            return
        except Exception as e:
            # Strip the value out of the exception message before re-raising
            msg = str(e).replace(value, "***") if value else str(e)
            raise LoginFailed(f"Could not enter credential into field: {msg}") from None


def login(page: Page, *, username: str, password: str, timeout_ms: int = 30_000) -> None:
    """Fill credentials and submit. Raise LoginFailed on any failure (with redacted message)."""
    username_field = _first_visible_any(page, _USERNAME_SELECTORS)
    if username_field is None:
        raise LoginFailed("Username input not visible on login page")
    _safe_fill(username_field, username, timeout_ms=timeout_ms)

    # Some sites reveal the password field only after the username is entered.
    # Wait briefly for it to become visible.
    password_field: Optional[Locator] = None
    deadline_ms = timeout_ms
    try:
        page.locator(_PASSWORD_SELECTOR).first.wait_for(state="visible", timeout=deadline_ms)
        password_field = _first_visible(page, _PASSWORD_SELECTOR)
    except Exception:
        password_field = None

    if password_field is None:
        raise LoginFailed(
            "Password input not visible after entering username — "
            "the login may be a multi-step form. Investigate in the open browser."
        )

    _safe_fill(password_field, password, timeout_ms=timeout_ms)

    submit = _first_visible_any(page, _SUBMIT_SELECTORS)
    if submit is not None:
        try:
            submit.click(timeout=timeout_ms)
        except Exception:
            # Last-ditch: press Enter on the password field
            password_field.press("Enter")
    else:
        password_field.press("Enter")

    # Wait for the password input to disappear from the DOM (successful login redirect)
    try:
        page.wait_for_function(
            "() => !document.querySelector(\"input[type='password']\")",
            timeout=timeout_ms,
        )
    except Exception:
        raise LoginFailed(
            "Login form still visible after submit — check credentials or the site state"
        ) from None
