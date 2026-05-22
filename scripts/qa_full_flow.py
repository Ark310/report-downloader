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
    (OUT / f"{name}.html").write_text(page.content(), encoding="utf-8")
    try:
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
    except Exception as e:
        log(f"  (screenshot {name} failed: {e})")


def catalogue_visible_inputs(page) -> list[dict]:
    return page.evaluate("""() => {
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
    return page.evaluate("""() => {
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
        dump_dom(page, "01_post_login")

        log("--- Step 1: Open report list and click target report ---")
        try:
            new_page = report.open_report(ctx, page)
            log(f"PASS: opened report tab at {new_page.url}")
            dump_dom(new_page, "02_report_params_initial")
        except Exception as e:
            log(f"FAIL at open_report: {type(e).__name__}: {e}")
            dump_dom(page, "02_open_report_failed")
            input("Press Enter to close...")
            return 3

        log("--- Step 2: Dump full visible-input catalogue from params page ---")
        # Give it a beat for any auto-execute to render its widgets
        new_page.wait_for_timeout(3_000)
        dump_dom(new_page, "03_params_after_3s")
        cat = catalogue_visible_inputs(new_page)
        (OUT / "03_visible_inputs.json").write_text(
            json.dumps(cat, indent=2), encoding="utf-8"
        )
        log(f"  Wrote {len(cat)} visible elements to 03_visible_inputs.json")

        log("--- Step 3: Wait for the initial auto-execution to complete ---")
        try:
            wait_for_ready(new_page, timeout_ms=180_000)
            log("PASS: report is ready (auto-execution done, Execute button enabled).")
        except Exception as e:
            log(f"FAIL waiting for auto-execution to finish: {type(e).__name__}: {e}")
            dump_dom(new_page, "04_wait_for_ready_failed")
        dump_dom(new_page, "04_after_wait_for_ready")

        log("--- Step 4: Try set_client ---")
        try:
            filters.set_client(new_page, test_client)
            log(f"PASS: set_client({test_client!r}) returned")
            dump_dom(new_page, "05_after_set_client")
        except Exception as e:
            log(f"FAIL at set_client: {type(e).__name__}: {e}")
            dump_dom(new_page, "05_set_client_failed")
            # Don't bail — also probe what's there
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
        proceed = input("Proceed with Execute + PDF download? [y/N]: ").strip().lower()
        if proceed != "y":
            log("User declined to proceed past filter-setting. Stopping diagnostics here.")
            input("Press Enter to close...")
            return 0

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
        # Switch back to the original tab (where the menu lives, typically)
        cand = find_disconnect_candidates(page)
        log(f"Disconnect candidates on original tab: {json.dumps(cand)}")
        cand_report = find_disconnect_candidates(new_page)
        log(f"Disconnect candidates on report tab: {json.dumps(cand_report)}")
        dump_dom(page, "08_pre_disconnect_main")
        dump_dom(new_page, "08_pre_disconnect_report")

        log("--- Step 8: Try browser.disconnect ---")
        try:
            ok = browser.disconnect(page)
            log(f"browser.disconnect(page=main_tab) returned: {ok}")
            if not ok:
                ok_alt = browser.disconnect(new_page)
                log(f"browser.disconnect(page=report_tab) returned: {ok_alt}")
        except Exception as e:
            log(f"disconnect raised: {type(e).__name__}: {e}")

        print("\n" + "=" * 70)
        print("Probe finished. Output in:")
        print(f"  {OUT}")
        print("Press Enter to close the browser.")
        print("=" * 70)
        try:
            input("")
        except EOFError:
            pass

    _flush_log()
    return 0


if __name__ == "__main__":
    sys.exit(main())
