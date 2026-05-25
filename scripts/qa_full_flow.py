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

    print()
    print("Which reports to test?")
    print("  [1] Total Effort only")
    print("  [2] Momentum only")
    print("  [3] Both, sequentially (Enter)")
    pick = input("Pick 1, 2, or 3 (Enter for 3): ").strip() or "3"
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    reports_to_test = {
        "1": [TOTAL_EFFORT],
        "2": [MOMENTUM],
        "3": [TOTAL_EFFORT, MOMENTUM],
    }.get(pick)
    if reports_to_test is None:
        print("Bad selection; aborting.")
        return 2

    log(
        f"Test client: {test_client!r}, dates: {start_date} → {end_date}, "
        f"reports: {[r.filename_suffix for r in reports_to_test]}"
    )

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

            log("--- Step 3: Dump visible-input catalogue from the now-stable page ---")
            try:
                cat = catalogue_visible_inputs(page)
                (OUT / "03_visible_inputs.json").write_text(
                    json.dumps(cat, indent=2), encoding="utf-8"
                )
                log(f"  Wrote {len(cat)} visible elements to 03_visible_inputs.json")
            except Exception as e:
                log(f"  catalogue failed: {type(e).__name__}: {e}")

            for r_idx, rdef in enumerate(reports_to_test, 1):
                log(f"\n▶ Report {r_idx} of {len(reports_to_test)}: {rdef.filename_suffix} ({rdef.link_text!r})")
                try:
                    new_page = report.open_report(ctx, page, link_text=rdef.link_text)
                    log(f"PASS: opened report tab at {new_page.url}")
                except Exception as e:
                    log(f"FAIL at open_report({rdef.link_text!r}): {type(e).__name__}: {e}")
                    dump_dom(page, f"02_open_report_failed_{rdef.filename_suffix}")
                    continue

                log("--- Wait for the initial auto-execution to complete ---")
                try:
                    wait_for_ready(new_page, timeout_ms=180_000)
                    log("PASS: report is ready.")
                except Exception as e:
                    log(f"FAIL waiting for ready: {type(e).__name__}: {e}")
                    dump_dom(new_page, f"04_wait_for_ready_failed_{rdef.filename_suffix}")
                dump_dom(new_page, f"04_after_ready_{rdef.filename_suffix}")

                log(f"--- Try set_client('{test_client}') ---")
                try:
                    filters.set_client(new_page, test_client)
                    log("PASS: set_client returned")
                except Exception as e:
                    log(f"FAIL at set_client: {type(e).__name__}: {e}")
                    dump_dom(new_page, f"05_set_client_failed_{rdef.filename_suffix}")

                log(f"--- Try set_dates(indices={rdef.date_filter_indices}) ---")
                try:
                    filters.set_dates(
                        new_page, start_date, end_date, rdef.date_filter_indices,
                    )
                    log("PASS: set_dates returned")
                except Exception as e:
                    log(f"FAIL at set_dates: {type(e).__name__}: {e}")
                    dump_dom(new_page, f"06_set_dates_failed_{rdef.filename_suffix}")

                dump_dom(new_page, f"06_after_filters_set_{rdef.filename_suffix}")

                log("--- Click Execute, wait, download ---")
                try:
                    proceed = input(
                        f"Proceed with Execute + PDF download for {rdef.filename_suffix}? [y/N]: "
                    ).strip().lower()
                except (EOFError, KeyboardInterrupt):
                    proceed = "n"
                if proceed != "y":
                    log("User declined; skipping download for this report.")
                else:
                    try:
                        saved = download_mod.run_report_and_download(
                            new_page,
                            client=test_client,
                            start_date=start_date,
                            output_dir=downloads_dir,
                            filename_suffix=rdef.filename_suffix,
                        )
                        log(f"PASS: PDF saved to {saved}")
                    except Exception as e:
                        log(f"FAIL at run_report_and_download: {type(e).__name__}: {e}")
                        dump_dom(new_page, f"07_download_failed_{rdef.filename_suffix}")

                # Close the tab before opening the next report
                try:
                    new_page.close()
                except Exception:
                    pass

            log("--- Step 7: Catalogue Disconnect button candidates ---")
            try:
                cand = find_disconnect_candidates(page)
                log(f"Disconnect candidates on original tab: {json.dumps(cand)}")
            except Exception as e:
                log(f"  candidates on main tab failed: {type(e).__name__}: {e}")
            dump_dom(page, "08_pre_disconnect_main")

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
