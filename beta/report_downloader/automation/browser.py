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
    "#login-modal-submit",
    "button[type='submit']",
    "input[type='submit']",
    "button:has-text('Login')",
    "button:has-text('Log in')",
    "button:has-text('Sign in')",
)
_DISCONNECT_SELECTORS = (
    '#disconnect-nav-item a',  # site-specific exact match
    '#disconnect-nav-item',
    '#logout',
    '#disconnect',
    'a:text-is("Disconnect")',
    'button:text-is("Disconnect")',
    'a:has-text("Disconnect")',
    'button:has-text("Disconnect")',
    'a:text-is("Logout")',
    'a:text-is("Log out")',
    'a:text-is("Sign out")',
    'a:has-text("Logout")',
    'a:has-text("Log out")',
    'a:has-text("Sign out")',
)


@contextmanager
def launch(*, headless: bool, downloads_dir: Path) -> Iterator[tuple[Browser, BrowserContext, Page]]:
    """Launch Chromium in an isolated (incognito-equivalent) session.

    Each call creates a fresh browser process with no shared cookies/cache from
    other runs or the system Chrome. The --incognito arg also surfaces the
    incognito badge in the Chrome window for visual confirmation.
    """
    downloads_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=headless,
            args=["--incognito", "--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        try:
            yield browser, context, page
        finally:
            try:
                context.close()
            except Exception:
                pass
            try:
                browser.close()
            except Exception:
                pass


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


def is_login_screen(page: Page, *, wait_ms: int = 25_000) -> bool:
    """Return True if a login form appears within `wait_ms`.

    Polls every 500ms instead of using a single wait_for. Crucially, it scans
    ALL password inputs (the target site has multiple — most are hidden modal
    fields; we want the one in the visible login modal). Only returns True
    after a visible password AND a visible username input have both been seen.
    """
    elapsed = 0
    step_ms = 500
    while elapsed < wait_ms:
        try:
            pwd = _first_visible(page, _PASSWORD_SELECTOR)
            if pwd is not None and _first_visible_any(page, _USERNAME_SELECTORS) is not None:
                return True
        except Exception:
            # Frame detached / page navigating / DOM not ready — keep polling.
            pass
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms
    return False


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


def _poll_for_visible(page: Page, selector: str, *, timeout_ms: int, step_ms: int = 500) -> Optional[Locator]:
    """Poll every step_ms for `selector` to be visible. Returns the Locator or None."""
    elapsed = 0
    while elapsed < timeout_ms:
        try:
            loc = _first_visible(page, selector)
            if loc is not None:
                return loc
        except Exception:
            pass
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms
    return None


def login(page: Page, *, username: str, password: str, timeout_ms: int = 30_000) -> None:
    """Fill credentials and submit. Raise LoginFailed on any failure (with redacted message)."""
    username_field: Optional[Locator] = None
    for sel in _USERNAME_SELECTORS:
        username_field = _poll_for_visible(page, sel, timeout_ms=5_000)
        if username_field is not None:
            break
    if username_field is None:
        raise LoginFailed("Username input not visible on login page")
    _safe_fill(username_field, username, timeout_ms=timeout_ms)

    # Some sites reveal the password field only after the username is entered.
    # Poll up to timeout_ms for it.
    password_field = _poll_for_visible(page, _PASSWORD_SELECTOR, timeout_ms=timeout_ms)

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

    # Successful login = no visible password input remains on the page.
    # (DOM may still contain hidden modal-template password inputs; we only
    # care about the visible login form going away.)
    elapsed = 0
    step_ms = 500
    while elapsed < timeout_ms:
        if _first_visible(page, _PASSWORD_SELECTOR) is None:
            return  # login succeeded
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms
    raise LoginFailed(
        "Login form still visible after submit — check credentials or the site state"
    )


def disconnect(page: Page, *, timeout_ms: int = 10_000) -> bool:
    """Click a visible Disconnect/Logout link to cleanly end the session.

    Returns True if a disconnect button was found and clicked, False otherwise.
    Does not raise — disconnecting is best-effort cleanup.
    """
    target = _first_visible_any(page, _DISCONNECT_SELECTORS)
    if target is None:
        return False
    try:
        target.click(timeout=timeout_ms)
    except Exception:
        return False
    # Best-effort: wait briefly for the page to navigate back to a logged-out
    # state (visible password input reappears, or URL changes). Don't fail if
    # neither happens.
    try:
        page.wait_for_timeout(1_500)
    except Exception:
        pass
    return True
