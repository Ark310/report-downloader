# Report Downloader

Automates the monthly *Client Time Dashboard V5* ("Total Effort") and *Client Momentum Dashboard V4* ("Momentum") exports from `reports.contoso.example` for one or many client organizations, with a checkbox to pick either or both. Total Effort downloads both a PDF and an Excel file per client; Momentum downloads a PDF only. After the client loop, a Litware billing CSV is generated from the Total Effort Excel files.

Windows desktop app. Single-window GUI, browser automation in a background thread, downloads land in the save locations you pick.

## Running from source

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
python -m report_downloader.main
```

## Using the app

1. **Site URL** — pre-filled with `http://reports.contoso.example/`
2. **Username / Password** — your credentials. Tick *Remember credentials* to save them DPAPI-encrypted for next time.
3. **Clients** — a scrollable checklist of your client roster. Tick the clients to run this time; **Select all** / **Select none** toggle every row at once, and a live "N of M selected" count sits to the right. **Manage clients…** opens a dialog to add, rename or remove clients — see [Client roster](#client-roster) below. One PDF is produced per client **per selected report**.
4. **Reports** — tick which reports to run:
   - **Total Effort** (Client Time Dashboard V5) — the V1 report
   - **Momentum** (Client Momentum Dashboard V4) — the V2 addition

   Both are ticked by default. When both are ticked, the script runs the Total Effort report for every client first, then the Momentum report for every client.
5. **Start date / End date** — calendar pickers. Default is the first/last day of the previous month.
6. **Save locations** — four labelled folder pickers:
   - **Total Effort PDF** — where Total Effort PDFs land
   - **Total Effort Excel** — where Total Effort Excel files land
   - **Momentum** — where Momentum PDFs land
   - **Billing output** — where the monthly `Litware Billing {Month} {Year}.csv` lands

   Only the locations needed by your ticked reports are validated: ticking **Total Effort** requires the PDF, Excel and Billing folders; ticking **Momentum** requires only the Momentum folder.
7. **Show browser window** — leave checked the first few runs to watch what's happening; uncheck once you trust it.
8. Click **Start**.

The progress log shows each step. **Copy log** copies the whole log to clipboard; **Save log…** writes it to a file. Both are useful for support.

## Client roster

The Clients checklist is backed by a roster file at
`%LOCALAPPDATA%\ReportDownloader\clients.json`, next to `config.json`. On
first run it seeds itself with 32 known clients; every tick and untick in
the main checklist saves immediately — there's no separate "last selection"
to lose track of, so whatever is ticked when you close the app is what's
ticked when you reopen it.

**Manage clients…** opens a dialog to add, rename or remove clients. Add
and rename confirm inline in the dialog; **Remove** asks in a popup first,
since it destroys a name that exists nowhere else. Edits there are staged
until you click the dialog's own **Save**.

If `clients.json` exists but can't be parsed (for example, it was hand-edited
into invalid JSON), the app does not silently reseed or discard it: the
checklist shows the problem and the file's path inline, and **Select all**
and **Select none** are disabled. The Manage dialog still opens, but its
**Save** stays enabled and refuses when clicked, showing "Save refused —
…" with the same reason in the dialog's own status line. Either way, you
have to fix or move the file yourself and reopen the app before edits can be
saved again. That refusal is deliberate — the alternative is a single stray
comma silently wiping out every client you've added or unticked since the
roster's first run.

## Filename format

Each PDF is saved as `<Client> <Month> <Year> <Suffix>.pdf`. The suffix depends on which report produced it:
- Total Effort: `<Client> <Month> <Year> Total Effort.pdf`
- Momentum: `<Client> <Month> <Year> Momentum.pdf`

Total Effort also saves an Excel file per client, using the same naming scheme with an `.xlsx` extension: `<Client> <Month> <Year> Total Effort.xlsx`.

Example for April 2026 / client "Fabrikam" with both reports selected:
- `Fabrikam April 2026 Total Effort.pdf`
- `Fabrikam April 2026 Total Effort.xlsx`
- `Fabrikam April 2026 Momentum.pdf`

Illegal Windows filename characters in the client name are replaced with `-`. If a file with the same name already exists, a numeric suffix is added (e.g. ` (2)`, ` (3)`).

The billing CSV is saved as `Litware Billing {Month} {Year}.csv` (e.g. `Litware Billing April 2026.csv`), one row per client, with the same numeric-suffix collision handling.

## What the script does behind the scenes

For each run:

1. Launches Chromium in incognito mode
2. Navigates to the site → detects login modal → submits your credentials (once for the whole run)
3. For each report you ticked:
   1. Clicks the "Reports" left-nav item to reveal the report list
   2. Clicks the report's link — opens in a new tab
   3. Waits for the initial auto-execution to finish (the site auto-runs the report on landing)
   4. For each client in your list:
      - Sets the Client filter (skipped if already correct)
      - Sets the report's date filter(s) to your range
      - Clicks Execute → waits for the report to actually start, then to finish
      - Opens the Results dropdown → clicks "View PDF Result" → captures the download
      - Saves the PDF with the proper filename; verifies the file is non-empty
      - For Total Effort only: re-opens the Results dropdown → clicks "View Excel Result" → saves the Excel file alongside the PDF
      - Per-client failures don't stop subsequent clients
   5. For Total Effort only, after every client has run: reads each client's Excel file's "Billable Distribution" tab, extracts the Offshore / Onshore / Premier Services totals from the "Total" row, and writes them to `Litware Billing {Month} {Year}.csv` in the Billing output folder. Clients whose PDF or Excel download failed get a blank row instead of stopping the CSV write.
   6. Closes the report tab and goes back to the main page
4. Clicks **Disconnect** to cleanly end the server-side session
5. Closes the browser

## Building a standalone .exe

See `BUILD.md` for the PyInstaller workflow. The resulting `ReportDownloader.exe` bundles Python + Chromium and runs on any Windows 10/11 box without preinstalling anything.

## Diagnostics

If something goes wrong:

- The **Save log** button writes the full run log to disk — attach that to any support request
- `scripts\qa_full_flow.py` is an interactive end-to-end probe that exercises every step against the live site with manual login. Run it with:
  ```powershell
  $env:PYTHONPATH = "."
  .\.venv\Scripts\python.exe scripts\qa_full_flow.py
  ```
  It dumps DOM snapshots and screenshots into `scripts\probe_output\` so selector regressions can be diagnosed without a debug session.

## Security

- Passwords are never written to the log — the worker thread sanitizes any error message containing the password before emitting it
- Credentials, when remembered, are encrypted with Windows DPAPI bound to your Windows user account. Another user on the same machine cannot decrypt them.
- Each run uses a fresh incognito browser context — no shared cookies with your real browser
- The session is always ended via the **Disconnect** button before the browser closes, including on errors or Stop

## Layout

```
report_downloader/
├── main.py                 # entry point — launches the GUI
├── gui.py                  # Tkinter window, validation, log pane, progress bar
├── splash.py               # branded startup splash, shown while the window is built
├── worker.py               # background thread; per-client loop; disconnect-on-finally
├── automation/
│   ├── __init__.py         # PlaywrightAutomation — the Protocol that worker drives
│   ├── browser.py          # launch, login detection, login, disconnect
│   ├── report.py           # navigate to the report list, open Client Time Dashboard V5
│   ├── filters.py          # client filter (bootstrap-select), date pickers
│   └── download.py         # Execute + wait + Results dropdown + PDF/Excel capture
├── branding/
│   ├── palette.py          # the one definition of every colour, spacing unit and font
│   └── assets.py           # logo/icon resolution — works from source and from a bundle
├── billing.py              # Excel "Billable Distribution" extraction + Litware billing CSV writer
├── config.py               # DPAPI-encrypted credential persistence
├── roster.py               # client roster: seed, load, save, add/rename/remove
├── client_list.py          # the main window's client checklist, backed by roster.py
├── roster_dialog.py        # the "Manage clients…" add/rename/remove dialog
├── naming.py               # filename builder with collision suffixing
├── events.py               # LogEvent / ProgressEvent / SummaryEvent + StopRequested
└── validators.py           # GUI input validation (pure functions)

tests/                      # 225 unit tests
scripts/                    # diagnostic probes against the live site, and the icon generator
docs/superpowers/           # original design spec + implementation plan
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
