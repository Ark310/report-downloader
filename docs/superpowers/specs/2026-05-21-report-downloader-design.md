# Report Downloader — Design

**Date:** 2026-05-21
**Status:** Approved by user, ready for implementation plan
**Target site:** `http://reports.contoso.example/`
**Target report:** Client Time Dashboard V5

## Problem

Each month the user manually downloads the *Client Time Dashboard V5* report from `reports.contoso.example` for several client organizations. The process is repetitive: log in, open the report, set the client filter, set two date ranges (TASK DATE and APPROVAL DATE) to the previous month, click Execute, wait for results, export as PDF, and save with a specific filename. This needs to be automated end-to-end with a GUI so the user only enters inputs once per run.

## Goals

- One-click monthly run for one or many client organizations
- GUI captures all inputs (URL, credentials, client list, date range, output folder)
- Live progress and an itemized log so the user can see what's happening
- Robust to per-client failures (one bad client doesn't kill the whole run)
- Credentials never logged; optionally remembered via Windows-account-bound encryption
- Distributable as a single Windows `.exe` (no Python install required on the user's machine)

## Non-Goals

- Other reports (only *Client Time Dashboard V5*)
- Scheduling / unattended runs (this is GUI-triggered only)
- Cross-platform support (Windows only)
- 2FA handling (login is username + password only on this site)
- Editing or post-processing the downloaded PDFs

## Tech Stack

| Concern | Choice | Reason |
|---|---|---|
| Language | Python 3.11+ | Mature browser-automation ecosystem; user is on Windows |
| Browser automation | Playwright (sync API, Chromium) | Faster and more reliable than Selenium; first-class download interception |
| GUI | Tkinter (`ttk`) + `tkcalendar` | Built into Python; no extra runtime deps; lightweight `.exe` |
| Credential storage | Windows DPAPI via `pywin32` (`win32crypt`) | Encryption bound to the Windows user account; no master password to manage |
| Packaging | PyInstaller (one-file) | Produces a single `.exe` |
| Tests | pytest | Standard |

## Architecture

A single-process Windows desktop app with three layers:

```
┌─────────────────────────────────────────┐
│  GUI layer (Tkinter, main thread)       │
│  - Inputs, Start/Stop, log pane,        │
│    progress bar, file-picker            │
└──────────────┬──────────────────────────┘
               │ thread-safe queue (events)
┌──────────────▼──────────────────────────┐
│  Worker thread                          │
│  - Drives the automation loop           │
│  - Emits log + progress events          │
│  - Checks stop flag between steps       │
└──────────────┬──────────────────────────┘
               │ calls
┌──────────────▼──────────────────────────┐
│  Automation module (Playwright sync)    │
│  - Login, navigate, set filters,        │
│    execute, download PDF, rename        │
└─────────────────────────────────────────┘
```

- The GUI runs on the main thread.
- Clicking **Start** spawns one worker thread that runs the whole job.
- The worker pushes events through a `queue.Queue`; the GUI polls every 100 ms via `root.after()` and updates the log + progress bar.
- The worker calls Playwright synchronously (one Chromium browser per run).
- A `threading.Event` is the cooperative stop signal; the worker checks it between every Playwright action.

## File Layout

```
report_downloader/
├── main.py                  # Entry point; launches GUI
├── gui.py                   # Tkinter window + controls
├── worker.py                # Background thread runs jobs, emits events
├── automation/
│   ├── __init__.py
│   ├── browser.py           # Playwright lifecycle, login detection + login
│   ├── report.py            # Navigate to "Client Time Dashboard V5"
│   ├── filters.py           # Client autocomplete + date pickers
│   └── download.py          # Execute → Results → PDF capture & save
├── config.py                # Load/save encrypted credentials (DPAPI)
├── naming.py                # Build "<Client> <Month> <Year> Total Effort.pdf"
├── events.py                # Event dataclasses + queue helpers
├── requirements.txt
└── build.spec               # PyInstaller spec
```

**Boundaries:** `gui.py` knows nothing about Playwright; `automation/*` knows nothing about Tkinter. The bridge is `events.py`. This lets the automation be invoked from a script for debugging without launching the GUI.

## GUI

### Layout

```
┌─ Report Downloader ──────────────────────────────────────────┐
│  Site URL    [ http://reports.contoso.example/        ]      │
│  Username    [ ________________________ ]                    │
│  Password    [ •••••••••••••••••••••••• ]                    │
│              [x] Remember credentials                        │
│                                                              │
│  Clients     [ Acme Corp, Beta Inc, Gamma LLC          ]     │
│              (comma-separated — one report per client)       │
│                                                              │
│  Start date  [ 2026-04-01 📅 ]   End date [ 2026-04-30 📅 ]  │
│                                                              │
│  Output      [ C:\Users\...\Reports          ] [ Browse ]    │
│                                                              │
│  [x] Show browser window                                     │
│  ─────────────────────────────────────────────────────────   │
│  [ ████████████░░░░░░░░░░░░░ ]   Org 2 of 3 — Beta Inc       │
│                                                              │
│  ┌─ Progress log ─────────────────────────────────────────┐  │
│  │ [14:02:11] Launching browser…                          │  │
│  │ [14:02:14] Login screen detected. Logging in.          │  │
│  │ [14:02:17] Opening 'Client Time Dashboard V5'.         │  │
│  │ [14:02:20] [1/3] Acme Corp — selecting client…         │  │
│  │ [14:02:23] [1/3] Acme Corp — Execute pressed.          │  │
│  │ [14:02:31] [1/3] Acme Corp — saved: Acme Corp April…   │  │
│  └────────────────────────────────────────────────────────┘  │
│            [   Start   ]    [   Stop   ]                     │
└──────────────────────────────────────────────────────────────┘
```

### Defaults on launch

- **Site URL** = `http://reports.contoso.example/` (overridable, persisted if Remember)
- **Username / Password** = blank, or restored if Remember was previously set
- **Start date** = first day of the previous month
- **End date** = last day of the previous month
- **Output folder** = last used (persisted across runs even without Remember)
- **Show browser window** = checked

### Validation (runs on Start click)

| Field | Rule | Failure message |
|---|---|---|
| Site URL | non-empty, parses as URL | "Enter a valid URL" |
| Username | non-empty | "Username required" |
| Password | non-empty | "Password required" |
| Clients | at least one non-empty after comma-split & trim | "Enter at least one client" |
| Start/End dates | start ≤ end | "Start date must be on or before end date" |
| Output folder | exists and is writable | "Output folder is not writable" |

The first invalid field is highlighted with an inline error message. The run does not start until all are valid.

### Button states

| State | Start | Stop |
|---|---|---|
| Idle | enabled | disabled |
| Running | disabled | enabled |

### Log behavior

- Auto-scrolls to bottom
- Selectable (copy-paste supported)
- Errors rendered in red
- Final line of each run: `Done. N succeeded, M failed (Beta Inc, Gamma LLC).`

## Workflow (per run)

```
1. launch_browser(headless = not show_browser)
       context with accept_downloads=True

2. page.goto(url)
   if login_screen_visible():        # #username + #password present
       fill #username, fill #password, submit
       wait for landing page (report list visible)
       if still on login page → raise LoginFailed

3. click link "Client Time Dashboard V5" in report list
   → opens in new tab; switch context to new tab
   wait for #execute_button visible
   snapshot_url = page.url           # parameters page

4. for i, client in enumerate(clients, 1):
       if stop_flag set → break
       try:
           emit progress(i, total, client)
           page.goto(snapshot_url)        # clean reset

           # Client filter (autocomplete)
           type client into the client input
           wait for suggestions list
           pick item whose visible text == client (case-insensitive, trimmed)
           if no exact match → raise ClientNotFound(client)

           # Date filters — both rows get the same range
           set TASK DATE start, TASK DATE end
           set APPROVAL DATE start, APPROVAL DATE end

           # Execute and wait for results
           click #execute_button
           wait_for_results_loaded()      # see Tricky Bits

           # Export PDF
           open Results dropdown
           with page.expect_download(timeout=60_000) as dl:
               click "View PDF Result"
           target = naming.build(client, start_date)
           dl.value.save_as(output_dir / target)
           emit log(f"[{i}/{total}] {client} — saved: {target}")
           successes.append(client)
       except StopRequested:
           break
       except Exception as e:
           emit log_error(f"[{i}/{total}] {client} — FAILED: {e}")
           failures.append((client, str(e)))
           continue

5. emit summary(successes, failures)
6. browser.close()
```

### Filename format

`<Client> <FullMonthName> <Year> Total Effort.pdf`

Examples (start date = 2026-04-01):
- `Acme Corp April 2026 Total Effort.pdf`
- `Beta Inc April 2026 Total Effort.pdf`

The month and year are derived from the **start date** (not the end date). Client name is taken verbatim from what the user entered after trimming whitespace. Characters illegal in Windows filenames (`<>:"/\|?*`) are replaced with `-`. If the target file already exists, append ` (2)`, ` (3)`, etc. — never overwrite.

### Tricky bits

- **`wait_for_results_loaded()`** — after clicking Execute, the site shows a progress bar and then the page refreshes / re-renders with the data. Wait strategy: (1) wait for the progress bar element to disappear, (2) wait for the post-refresh page to settle (`networkidle` or `load`), (3) confirm `#execute_button` is enabled again. Exact selector for the progress bar will be confirmed during implementation by inspecting the live page. Hard timeout: 5 minutes per client.

- **Date picker entry** — dates show as `M/D/YYYY` (e.g. `4/1/2026`) in a text input next to a calendar icon. Strategy: try typing the date directly and pressing Tab to commit. Fallback (if typing is rejected): click the calendar icon and navigate the popup to the correct month/day. Implementation detects which path works on first run.

- **Client autocomplete match** — strict: case-insensitive, trimmed, exact string match against suggestion text. Zero or multiple matches with no exact hit → `ClientNotFound`. No fuzzy matching — silent wrong matches would be worse than a clean failure.

## Stop button

Cooperative cancellation via `threading.Event`:

- Worker checks the flag between every Playwright action.
- When set: close the browser context immediately (cancels any in-flight requests and discards any partial download), then emit summary with whatever succeeded so far and jump out of the loop.
- Stop does **not** wait for the current client's PDF — it aborts immediately. Any in-progress download is discarded.

## Credential storage

Triggered by the "Remember credentials" checkbox.

- File: `%LOCALAPPDATA%\ReportDownloader\config.json`
- Schema:
  ```json
  {
    "url": "http://reports.contoso.example/",
    "username": "<plaintext>",
    "password_encrypted": "<base64 DPAPI ciphertext>",
    "last_output_folder": "C:\\Users\\...\\Reports"
  }
  ```
- Password is encrypted with `win32crypt.CryptProtectData(..., CRYPTPROTECT_LOCAL_MACHINE=False)`. DPAPI binds the ciphertext to the current Windows user account — another account on the same machine cannot decrypt it.
- `last_output_folder` is persisted regardless of the Remember checkbox (it's a convenience, not a credential).
- If "Remember" is unchecked on a Save, the credential file is rewritten with `username` blank and `password_encrypted` empty (but URL + last_output_folder are kept).

## Error handling

| Category | Example | Behavior |
|---|---|---|
| Bad input | empty URL, end < start, no clients | Inline GUI validation; run never starts |
| Login failed | wrong username/password | Stop entire run; log: `Login failed — check credentials` |
| Network / site down | unreachable, timeout on initial goto | Stop entire run with clear message |
| Report missing | "Client Time Dashboard V5" link absent | Stop entire run: `Report 'Client Time Dashboard V5' not found` |
| Client not found | autocomplete yields no exact match | Per-client failure; continue |
| Execute hangs | progress bar never finishes | Per-client failure (5 min timeout); continue |
| PDF download fails | dropdown click works, no download fires | Per-client failure (60 s timeout); continue |
| Disk write fails | folder no longer writable, file locked | Per-client failure; continue |
| User clicks Stop | mid-run cancellation | Abort current client immediately, jump to summary |
| Unexpected exception | anything else | Full stack trace written to `run_<timestamp>.log` next to the output folder; GUI shows: `Unexpected error — see run log: <path>` |

## Security & privacy

- Passwords never appear in log lines. Log templates use only URL and username.
- Credential file is per-Windows-user via DPAPI (no other user account can decrypt it).
- HTTPS is preferred; the default URL is `http://` because that's what the user provided — the GUI accepts either.
- No telemetry, no remote logging, no third-party services.

## Testing

- **Unit tests (pytest):**
  - `naming.py`: filename builder across months, leap years, illegal-character substitution, collision suffixing
  - `config.py`: DPAPI encrypt/decrypt round-trip (marked Windows-only)
  - `gui.py` validators extracted as pure functions and tested directly
- **Integration test for the worker:** mock the Playwright boundary; verify the call sequence (login → navigate → for each client: filter → execute → download) and the per-client failure path (one client raises, others still run)
- **Manual smoke test:** documented in `TESTING.md`. Run against the real site with one known-good client and a one-day date range; verify the PDF lands in the chosen folder with the expected name.
- **No automated end-to-end tests** against the live site — would require real credentials in CI and would be brittle against site changes. We rely on the manual smoke test instead.

## Packaging

- `pyinstaller --onefile --windowed --icon=icon.ico --add-data "<playwright-browsers>;ms-playwright" build.spec`
- Playwright's bundled Chromium is embedded in the `.exe` (no separate browser install needed on the target machine)
- Output: a single `ReportDownloader.exe` placed in `dist/`

## Open implementation questions

These do not block design approval — they will be resolved during implementation by inspecting the live site:

1. Exact selector for the post-Execute progress bar
2. Exact selector path for the Client autocomplete suggestion list
3. Whether typing dates directly into the date input commits cleanly or requires the calendar popup

The plan will include a discovery step at the start of implementation to confirm these.
