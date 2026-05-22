"""Probe: drive our actual browser.py functions against the live site.

Run with:  .\\.venv\\Scripts\\python.exe scripts\\probe_login.py
Produces:  scripts/probe_output/ with screenshots and a log.

Uses fake credentials so it cannot actually log in. The goal is to verify the
script gets *past* is_login_screen detection, fills the form, clicks submit,
and then either lands on a real error message or fails the "form still
visible" check (both prove form interaction is working).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from report_downloader.automation import browser

URL = "http://reports.contoso.example/"
OUT = Path(__file__).parent / "probe_output"
OUT.mkdir(parents=True, exist_ok=True)

log_lines: list[str] = []


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    log_lines.append(line)
    print(line, flush=True)


def main() -> int:
    downloads = OUT / "downloads"
    with browser.launch(headless=True, downloads_dir=downloads) as (br, ctx, page):
        log(f"Navigating to {URL}")
        page.goto(URL, wait_until="load", timeout=60_000)
        try:
            page.wait_for_load_state("networkidle", timeout=10_000)
        except Exception:
            pass
        log(f"URL after navigate: {page.url}")
        page.screenshot(path=str(OUT / "live_01_landed.png"))

        log("Calling is_login_screen() ...")
        t0 = time.monotonic()
        detected = browser.is_login_screen(page)
        elapsed = time.monotonic() - t0
        log(f"is_login_screen returned {detected} in {elapsed:.2f}s")

        if not detected:
            log("FAIL: login screen NOT detected on a fresh visit. Aborting.")
            page.screenshot(path=str(OUT / "live_02_not_detected.png"))
            return 1

        log("PASS: login screen detected. Attempting login with FAKE credentials...")
        try:
            browser.login(page, username="test_invalid_user_xxx", password="fake_password_xxx")
            log("UNEXPECTED: login() returned without raising (fake creds were 'accepted'?)")
            page.screenshot(path=str(OUT / "live_03_unexpected_success.png"))
        except browser.LoginFailed as e:
            log(f"login() raised LoginFailed as expected: {e}")
            page.screenshot(path=str(OUT / "live_03_login_failed.png"))
            # Look at the page state to confirm form was actually submitted
            url = page.url
            log(f"URL after failed login: {url}")
            # Check for an error message rendered by the site
            error_text = page.evaluate("""() => {
                const els = Array.from(document.querySelectorAll(
                    '.alert, .alert-danger, .error, .text-danger, [class*="error"], #login-modal-error'
                ));
                return els.filter(e => e.offsetWidth > 0)
                          .map(e => (e.textContent || '').trim())
                          .filter(t => t)
                          .slice(0, 5);
            }""")
            log(f"Visible error message(s) on page: {error_text}")
            return 0
        except Exception as e:
            log(f"login() raised unexpected exception: {type(e).__name__}: {e}")
            page.screenshot(path=str(OUT / "live_03_unexpected_error.png"))
            return 2

    (OUT / "live_probe.log").write_text("\n".join(log_lines), encoding="utf-8")
    print(f"\nOutput: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
