"""Interactive end-to-end QA probe (deep version).

Drives the FULL automation flow against a live login session you provide
manually:
  1. Open visible incognito Chromium
  2. You log in manually (credentials never touch this script)
  3. Script verifies login, clicks Reports nav, opens 'Client Time Dashboard V5'
  4. Dumps the params-page HTML + an inventory of every visible input
  5. Asks you for a test client name + date range (typed in terminal)
  6. Cancels any in-progress auto-execution
  7. Tries to set the client filter, set both date ranges
  8. Clicks Execute, waits for completion
  9. Opens Results dropdown, clicks View PDF Result, saves the PDF

Each step writes a screenshot + log line; on failure, the relevant DOM
context is captured to scripts/probe_output/ so selectors can be tuned.

Run with:
    set PYTHONPATH=. && .\\.venv\\Scripts\\python.exe scripts\\qa_full_flow.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

from report_downloader.automation import browser, download as download_mod, filters, report
from report_downloader.automation.download import wait_for_ready

URL = "http://reports.contoso.example/"
OUT = Path(__file__).parent / "probe_output"
OUT.mkdir(parents=True, exist_ok=True)

log_lines: list[str] = []


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    log_lines.append(line)
    print(line, flush=True)


def dump_dom(page, name: str) -> None:
    """Best-effort: navigation in progress can make these calls raise."""
    try:
        (OUT / f"{name}.html").write_text(page.content(), encoding="utf-8")
    except Exception as e:
        log(f"  (dump_dom html {name} skipped: {type(e).__name__}: {e})")
    try:
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
    except Exception as e:
        log(f"  (screenshot {name} skipped: {type(e).__name__}: {e})")


def _safe_evaluate(page, js: str, *, retries: int = 3, retry_delay_ms: int = 1500):
    """Run page.evaluate but tolerate transient navigation-destroy errors."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            return page.evaluate(js)
        except Exception as e:
            msg = str(e)
            if "Execution context was destroyed" in msg or "Target closed" in msg:
                last_err = e
                try:
                    page.wait_for_timeout(retry_delay_ms)
                except Exception:
                    pass
                continue
            raise
    raise RuntimeError(f"evaluate failed after {retries} retries: {last_err}")


def catalogue_visible_inputs(page) -> list[dict]:
    return _safe_evaluate(page, """() => {
        const out = [];
        const inputs = document.querySelectorAll('input, button, a.dropdown-toggle');
        inputs.forEach(el => {
            const rect = el.getBoundingClientRect();
            if (rect.width === 0 || rect.height === 0) return;
            // Find a label/description: previous text node, parent text, sibling text
            let context = '';
            let p = el.parentElement;
            for (let i = 0; i < 4 && p; i++) {
                const t = (p.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 80);
                if (t && t !== context) { context = t; break; }
                p = p.parentElement;
            }
            out.push({
                tag: el.tagName,
                type: el.type || '',
                id: el.id,
                cls: (el.className || '').toString().slice(0, 80),
                placeholder: el.placeholder || '',
                value: (el.value || '').slice(0, 40),
                text: (el.textContent || '').trim().slice(0, 40),
                context: context.slice(0, 120),
                x: Math.round(rect.x),
                y: Math.round(rect.y),
                w: Math.round(rect.width),
            });
        });
        return out;
    }""")


def find_disconnect_candidates(page) -> list[dict]:
    """Catalogue candidate disconnect/logout links."""
    return _safe_evaluate(page, """() => {
        const out = [];
        const els = document.querySelectorAll('a, button');
        els.forEach(el => {
            const rect = el.getBoundingClientRect();
            if (rect.width === 0 || rect.height === 0) return;
            const text = (el.textContent || '').trim();
            if (/disconnect|log\\s*out|sign\\s*out/i.test(text)) {
                out.push({
                    tag: el.tagName,
                    id: el.id,
                    cls: (el.className || '').toString().slice(0, 80),
                    text: text.slice(0, 60),
                });
            }
        });
        return out;
    }""")


def _flush_log() -> None:
    """Always write the log file on exit, even from early-return paths."""
    try:
        (OUT / "qa_full_flow.log").write_text("\n".join(log_lines), encoding="utf-8")
    except Exception:
        pass


def main() -> int:
    import atexit
    atexit.register(_flush_log)
    downloads_dir = OUT / "downloads"
    downloads_dir.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 70)
    print("QA full-flow probe — drives the automation against the live site")
    print("=" * 70)
    test_client = input("Enter a TEST client name (must exist in the site): ").strip()
    if not test_client:
        print("No client provided — aborting.")
        return 2
    start_str = input("Start date YYYY-MM-DD (Enter for 2026-04-01): ").strip() or "2026-04-01"
    end_str = input("End date YYYY-MM-DD (Enter for 2026-04-30): ").strip() or "2026-04-30"
    try:
        start_date = date.fromisoformat(start_str)
        end_date = date.fromisoformat(end_str)
    except ValueError as e:
        print(f"Bad date: {e}")
        return 2
    log(f"Test client: {test_client!r}, dates: {start_date} → {end_date}")

    with browser.launch(headless=False, downloads_dir=downloads_dir) as (br, ctx, page):
        logged_in = False
        try:
            log(f"Navigating to {URL}")
            page.goto(URL, wait_until="load", timeout=60_000)
            try:
                page.wait_for_load_state("networkidle", timeout=10_000)
            except Exception:
                pass

            print("\n" + "=" * 70)
            print("Browser open. LOG IN MANUALLY in the browser window.")
            print("Then come back here and press Enter.")
            print("=" * 70)
            try:
                input(">>> Press Enter after you have successfully logged in: ")
            except EOFError:
                return 2

            if browser._first_visible(page, browser._PASSWORD_SELECTOR) is not None:
                log("FAIL: visible password input still present — login not detected.")
                dump_dom(page, "01_login_not_detected")
                return 1
            log("PASS: login confirmed (no visible password input).")
            logged_in = True
            dump_dom(page, "01_post_login")

            log("--- Step 1: Open report list and click target report ---")
            try:
                new_page = report.open_report(ctx, page)
                log(f"PASS: opened report tab at {new_page.url}")
            except Exception as e:
                log(f"FAIL at open_report: {type(e).__name__}: {e}")
                dump_dom(page, "02_open_report_failed")
                return 3

            # IMPORTANT: wait for the auto-execute to settle BEFORE introspecting.
            # Doing DOM dumps / page.evaluate while the page is mid-navigation
            # raises 'Execution context was destroyed'.
            log("--- Step 2: Wait for the initial auto-execution to complete ---")
            try:
                wait_for_ready(new_page, timeout_ms=180_000)
                log("PASS: report is ready (Execute button shows 'Execute' again).")
            except Exception as e:
                log(f"FAIL waiting for auto-execution to finish: {type(e).__name__}: {e}")
                dump_dom(new_page, "04_wait_for_ready_failed")
                # Don't return — try to introspect anyway
            dump_dom(new_page, "04_after_wait_for_ready")

            log("--- Step 3: Dump visible-input catalogue from the now-stable page ---")
            try:
                cat = catalogue_visible_inputs(new_page)
                (OUT / "03_visible_inputs.json").write_text(
                    json.dumps(cat, indent=2), encoding="utf-8"
                )
                log(f"  Wrote {len(cat)} visible elements to 03_visible_inputs.json")
            except Exception as e:
                log(f"  catalogue failed: {type(e).__name__}: {e}")

            log("--- Step 4: Try set_client ---")
            try:
                filters.set_client(new_page, test_client)
                log(f"PASS: set_client({test_client!r}) returned")
                dump_dom(new_page, "05_after_set_client")
            except Exception as e:
                log(f"FAIL at set_client: {type(e).__name__}: {e}")
                dump_dom(new_page, "05_set_client_failed")
                log("  Continuing diagnostics ...")

            log("--- Step 5: Try set_task_date + set_approval_date ---")
            try:
                filters.set_task_date(new_page, start_date, end_date)
                log(f"PASS: set_task_date({start_date}, {end_date})")
            except Exception as e:
                log(f"FAIL at set_task_date: {type(e).__name__}: {e}")
                dump_dom(new_page, "06_set_task_date_failed")

            try:
                filters.set_approval_date(new_page, start_date, end_date)
                log(f"PASS: set_approval_date({start_date}, {end_date})")
            except Exception as e:
                log(f"FAIL at set_approval_date: {type(e).__name__}: {e}")
                dump_dom(new_page, "06_set_approval_date_failed")

            dump_dom(new_page, "06_after_filters_set")

            log("--- Step 6: Click Execute and wait for results ---")
            try:
                proceed = input("Proceed with Execute + PDF download? [y/N]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                proceed = "n"
            if proceed != "y":
                log("User declined to proceed past filter-setting. Stopping diagnostics here.")
            else:
                try:
                    saved = download_mod.run_report_and_download(
                        new_page,
                        client=test_client,
                        start_date=start_date,
                        output_dir=downloads_dir,
                    )
                    log(f"PASS: PDF saved to {saved}")
                except Exception as e:
                    log(f"FAIL at run_report_and_download: {type(e).__name__}: {e}")
                    dump_dom(new_page, "07_download_failed")

            log("--- Step 7: Catalogue Disconnect button candidates ---")
            try:
                cand = find_disconnect_candidates(page)
                log(f"Disconnect candidates on original tab: {json.dumps(cand)}")
            except Exception as e:
                log(f"  candidates on main tab failed: {type(e).__name__}: {e}")
            try:
                cand_report = find_disconnect_candidates(new_page)
                log(f"Disconnect candidates on report tab: {json.dumps(cand_report)}")
            except Exception as e:
                log(f"  candidates on report tab failed: {type(e).__name__}: {e}")
            dump_dom(page, "08_pre_disconnect_main")
            dump_dom(new_page, "08_pre_disconnect_report")

        except KeyboardInterrupt:
            log("Interrupted by user (Ctrl-C).")
        except Exception as e:
            import traceback
            log(f"UNEXPECTED FAILURE: {type(e).__name__}: {e}")
            for line in traceback.format_exc().splitlines():
                log(f"  {line}")
        finally:
            # ALWAYS attempt clean disconnect when we got past login. If the
            # auto-disconnect can't find the button (or raises), drop the user
            # into a manual prompt before tearing down the browser.
            if logged_in:
                log("--- Disconnect: attempting clean session end ---")
                auto_ok = False
                try:
                    auto_ok = browser.disconnect(page)
                    log(f"browser.disconnect(page=main_tab) returned: {auto_ok}")
                except Exception as e:
                    log(f"disconnect on main tab raised: {type(e).__name__}: {e}")
                if not auto_ok:
                    print()
                    print("=" * 70)
                    print("ACTION REQUIRED — auto-disconnect failed or did not find the button.")
                    print("Please click 'Disconnect' in the browser window now, then press Enter.")
                    print("(If you can't, just press Enter to close — the session will go stale.)")
                    print("=" * 70)
                    try:
                        input("")
                    except (EOFError, KeyboardInterrupt):
                        pass
                else:
                    print("\n" + "=" * 70)
                    print("Probe finished. Disconnected cleanly.")
                    print(f"Output: {OUT}")
                    print("Press Enter to close the browser.")
                    print("=" * 70)
                    try:
                        input("")
                    except (EOFError, KeyboardInterrupt):
                        pass
            else:
                # Never logged in — nothing to disconnect from. Just confirm.
                print("\nNot logged in; nothing to disconnect. Press Enter to close.")
                try:
                    input("")
                except (EOFError, KeyboardInterrupt):
                    pass

    _flush_log()
    return 0


if __name__ == "__main__":
    sys.exit(main())
