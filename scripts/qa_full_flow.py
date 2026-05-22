"""Interactive end-to-end QA probe.

Opens a visible Chromium window, lets the user log in manually (one time —
your credentials never touch this script), then drives the rest of the flow:
  1. Detect that login succeeded
  2. Click the 'Reports' nav item if needed
  3. Find and click 'Client Time Dashboard V5'
  4. Wait for the new tab with #execute_button
  5. Inspect the report parameters page (client filter, date inputs, results dropdown)

Run with:
    set PYTHONPATH=. && .\\.venv\\Scripts\\python.exe scripts\\qa_full_flow.py

You enter credentials in the browser window. The terminal will prompt you
to press Enter after you've logged in successfully.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from report_downloader.automation import browser, report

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
    log("Opening visible Chromium (incognito). Please log in manually.")
    log(f"URL: {URL}")

    with browser.launch(headless=False, downloads_dir=downloads) as (br, ctx, page):
        page.goto(URL, wait_until="load", timeout=60_000)
        try:
            page.wait_for_load_state("networkidle", timeout=10_000)
        except Exception:
            pass

        print("\n" + "=" * 70)
        print("BROWSER IS OPEN. Please log in using your real credentials.")
        print("After you see the post-login page (any view), come back here")
        print("and press Enter.")
        print("=" * 70)
        try:
            input(">>> Press Enter after you have successfully logged in: ")
        except EOFError:
            log("No interactive input available; aborting.")
            return 2

        log("Got it. Verifying login succeeded ...")
        # The visible password input should now be gone.
        if browser._first_visible(page, browser._PASSWORD_SELECTOR) is not None:
            log("FAIL: a visible password input is still on the page — did login succeed?")
            page.screenshot(path=str(OUT / "qa_01_not_logged_in.png"), full_page=True)
            input("Press Enter to close the browser...")
            return 1
        log("PASS: no visible password input — login confirmed.")

        log(f"Current URL: {page.url}")
        page.screenshot(path=str(OUT / "qa_01_post_login.png"), full_page=True)

        # Snapshot: is the report link already visible, or do we need to click Reports?
        link_visible = report._wait_for_report_link_visible(page, timeout_ms=2_000)
        log(f"'{report.REPORT_NAME}' link visible immediately after login? {link_visible}")

        if not link_visible:
            log("Looking for 'Reports' nav item to click ...")
            # Catalogue candidates so we know what selectors actually match
            for sel in report._REPORTS_NAV_SELECTORS:
                try:
                    n = page.locator(sel).count()
                    log(f"  selector {sel!r}: {n} match(es)")
                    if n > 0:
                        for i in range(min(n, 3)):
                            try:
                                vis = page.locator(sel).nth(i).is_visible(timeout=500)
                                txt = (page.locator(sel).nth(i).inner_text() or "").strip()[:60]
                                log(f"    [{i}] visible={vis} text={txt!r}")
                            except Exception as e:
                                log(f"    [{i}] error: {e}")
                except Exception as e:
                    log(f"  selector {sel!r} raised: {e}")

            clicked = report._try_open_reports_panel(page)
            log(f"_try_open_reports_panel returned: {clicked}")
            page.screenshot(path=str(OUT / "qa_02_after_reports_click.png"), full_page=True)

            link_visible = report._wait_for_report_link_visible(page, timeout_ms=15_000)
            log(f"'{report.REPORT_NAME}' link visible after Reports click? {link_visible}")

        if not link_visible:
            log("FAIL: could not get the report list to show the target report.")
            page.screenshot(path=str(OUT / "qa_03_no_report_link.png"), full_page=True)
            input("Press Enter to close the browser...")
            return 3

        log(f"PASS: '{report.REPORT_NAME}' link is visible. Clicking it ...")
        link = page.locator(f"a:has-text('{report.REPORT_NAME}')").first
        try:
            with ctx.expect_page(timeout=30_000) as popup_info:
                link.click()
            new_page = popup_info.value
            log(f"New tab opened. URL: {new_page.url}")
            new_page.wait_for_load_state("load", timeout=30_000)
            new_page.wait_for_selector("#execute_button", timeout=30_000)
            log("PASS: #execute_button visible on the new tab.")
            new_page.screenshot(path=str(OUT / "qa_04_report_params_page.png"), full_page=True)
        except Exception as e:
            log(f"FAIL: opening report tab raised: {type(e).__name__}: {e}")
            page.screenshot(path=str(OUT / "qa_04_open_report_failed.png"), full_page=True)
            input("Press Enter to close the browser...")
            return 4

        # Catalogue the report-parameters page
        log("--- Inspecting report-parameters DOM ---")
        labels = new_page.evaluate("""() => {
            const out = [];
            const rows = document.querySelectorAll('tr');
            rows.forEach(tr => {
                const txt = (tr.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 120);
                const inputs = tr.querySelectorAll('input.form-control');
                if (inputs.length > 0 || /CLIENT|DATE/i.test(txt)) {
                    out.push({text: txt, inputs: inputs.length});
                }
            });
            return out.slice(0, 30);
        }""")
        log(f"Relevant rows: {json.dumps(labels, indent=2)}")

        # Look for Results dropdown candidates
        results_btn = new_page.evaluate("""() => {
            const all = Array.from(document.querySelectorAll('button, a'));
            return all
                .filter(el => /^\\s*Results\\s*$/i.test((el.textContent || '').trim()))
                .map(el => ({tag: el.tagName, cls: el.className, id: el.id, text: el.textContent.trim()}))
                .slice(0, 5);
        }""")
        log(f"Results dropdown candidates: {json.dumps(results_btn)}")

        print("\n" + "=" * 70)
        print("QA PROBE COMPLETE. Screenshots and log are in:")
        print(f"  {OUT}")
        print("Press Enter to close the browser.")
        print("=" * 70)
        try:
            input("")
        except EOFError:
            pass

    (OUT / "qa_full_flow.log").write_text("\n".join(log_lines), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
