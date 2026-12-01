# Report Downloader

> Month-end reporting on autopilot: one click pulls every client's PDF and Excel dashboards out of a web reporting portal, files them, and builds the billing CSV from the downloads.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Chromium-45ba4b?logo=playwright)
![Tkinter](https://img.shields.io/badge/GUI-Tkinter-3776ab)
![openpyxl](https://img.shields.io/badge/openpyxl-Excel%20parsing-217346)
![PyInstaller](https://img.shields.io/badge/PyInstaller-single%20exe-8a2be2)
![Tests](https://img.shields.io/badge/tests-266%20passing-0a9edc)
![License](https://img.shields.io/badge/license-MIT-green)
![Built with Claude Code](https://img.shields.io/badge/Built%20with-Claude%20Code-d97757?logo=anthropic)

<!-- showcase:banner:start -->
> 🧭 Part of **Abdul Raqeeb Khatri's portfolio**: [📂 Hub](https://github.com/Ark310/portfolio) · [🌐 Site](https://portfolio.khatris.ca) · [💼 Experience](https://github.com/Ark310/experience)
<!-- showcase:banner:end -->

> 🧩 Now also part of [reporting-tools-suite](https://github.com/Ark310/reporting-tools-suite), the unified desktop app.

## Overview

Every month, someone on the team had to log in to a web **reporting portal** (a Seal Report
server), open two dashboards, and for each of ~30 client organizations: pick the client,
set the date filters, execute, wait, export to PDF (and Excel), rename the file, and save it
to the right folder. Then they had to open every Excel export, copy the billable totals out of
a pivot tab, and type them into a billing sheet. That came to hours of clicking, with plenty of room for a wrong
filter or a misnamed file.

Report Downloader does the whole run unattended. Pick the clients, the reports and the month,
press **Start**, and it logs in once, walks every client through every selected report in a
real browser, saves each file under a predictable name, and writes the billing CSV at the
end. One client failing never stops the others, and the run ends with a single summary of
anything that needs a human.

<!-- showcase:why-impact:start -->
## 💡 Why I Built It

Every month someone clicked through a reporting portal for about 30 clients: set filters, execute, export, rename and file each report, then copy billable totals into a billing sheet by hand. That meant hours of clicking with plenty of room for error.

## 📈 Impact

- The whole month-end run happens unattended: pick clients, reports and month, press Start.
- The billing CSV is built straight from the Excel downloads, so no totals are retyped.
- One failing client never stops the others, and a single end-of-run summary lists anything that needs a human.
- Exe shrank from 1.53 GB to 291 MB through deferred imports and targeted browser bundling.

`~30 clients per run` · `266 tests` · `1.53 GB → 291 MB exe`
<!-- showcase:why-impact:end -->

## Features

- **Two dashboards per run**: *Total Effort* (PDF + Excel) and *Momentum* (PDF), each with its own date-filter layout, driven from one `ReportDefinition` table.
- **Billing CSV from the downloads**: reads each client's Total Effort workbook ("Billable Distribution" tab), extracts the Offshore / Onshore / Premier Services totals and writes `<Billing client> Billing <Month> <Year>.csv`.
- **Client roster**: a scrollable checklist backed by `clients.json`. Every tick saves atomically, and a **Manage clients…** dialog handles add, rename and remove with confirmations. A corrupt roster file is *refused*, never silently reseeded over.
- **Resilient automation**: redirect-safe login detection, stray-tab cleanup so one report can't drive another's page, a retry for a failed PDF that no longer costs the client its Excel and billing row, and always-disconnect-on-exit.
- **Four save locations**, created in one click inside a single parent folder you pick (or chosen individually), validated only for the reports you tick.
- **Safe credentials**: optional "remember me" encrypted with Windows DPAPI (bound to your Windows account). The password is redacted from every log line and failure record.
- **Responsive GUI**: background worker thread, queue-drained progress events, two-line progress (report *and* client), copy/save log, and a branded splash and masthead.
- **Fast single-file exe**: PyInstaller build that bundles only the Chromium revision Playwright needs (291 MB, down from 1.53 GB) and defers heavy imports until **Start**.

## Tech Stack

| Area | Choice |
|------|--------|
| GUI | Tkinter / ttk + tkcalendar, a single `palette.py` theme |
| Browser automation | Playwright (sync API, Chromium, incognito context) |
| Excel parsing | openpyxl |
| Credentials | Windows DPAPI via `pywin32` (`win32crypt`) |
| Icon generation | Pillow (`scripts/make_downloader_icon.py`) |
| Packaging | PyInstaller 6.11.1 (pinned; see `BUILD.md`) |
| Tests | pytest + pytest-mock (266 tests; GUI tests use a real Tk root) |

## Architecture

```mermaid
flowchart LR
    GUI["gui.py<br/>Tkinter window<br/>(client checklist, reports, dates, folders)"]
    Q[("queue<br/>LogEvent / ProgressEvent / SummaryEvent")]
    W["worker.py<br/>background thread<br/>report loop → client loop"]
    A["automation/<br/>browser · report · filters · download<br/>(Playwright)"]
    P["Reporting portal"]
    B["billing.py<br/>openpyxl → CSV"]
    R["roster.py<br/>clients.json"]
    C["config.py<br/>config.json (DPAPI)"]

    GUI -- JobSpec --> W
    W -- events --> Q --> GUI
    W --> A --> P
    A -- PDF / XLSX --> FS[("save folders")]
    W --> B --> FS
    GUI <--> R
    GUI <--> C
```

The worker only talks to automation through a small `Protocol`, so the whole job
orchestration (stop handling, per-client recovery, the end-of-run summary) is unit-tested
against a fake automation with no browser at all.

## Getting Started

```powershell
git clone https://github.com/Ark310/report-downloader.git
cd report-downloader
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
python -m report_downloader.main
```

**Run the tests**

```powershell
python -m pytest -q
```

**Build the standalone exe**: see [`BUILD.md`](BUILD.md). In short:
`python scripts/make_downloader_icon.py` then `pyinstaller build.spec` produces
`dist/ReportDownloader.exe` with Python and Chromium bundled.

## Configuration

Everything is entered in the window. Nothing is configured in source.

| Setting | Where it lives |
|---------|----------------|
| Site URL | GUI field, pre-filled with `http://reports.contoso.example/`; point it at your own portal |
| Username / password | GUI fields; *Remember credentials* stores them in `%LOCALAPPDATA%\ReportDownloader\config.json`, DPAPI-encrypted |
| Client roster | `%LOCALAPPDATA%\ReportDownloader\clients.json` (seeded with 32 fictional sample clients on first run) |
| Report names / filters | `report_downloader/reports.py` (`link_text`, `filename_suffix`, `date_filter_indices`) |
| Logo | `assets/Contoso-logo.png` is a placeholder wordmark; drop your own logo in `assets/` (see `branding/assets.py`) |

Output file names follow `<Client> <Month> <Year> <Suffix>.pdf|.xlsx`, e.g.
`Fabrikam April 2026 Total Effort.pdf`, with illegal characters replaced and ` (2)`-style
suffixes on collisions.

## Project Structure

```
report_downloader/
├── main.py / gui.py / splash.py     # entry point, main window, startup splash
├── worker.py                        # background job: report loop → client loop, recovery, summary
├── automation/                      # Playwright: browser/login, report tab, filters, download
├── billing.py                       # Excel "Billable Distribution" extraction → billing CSV
├── roster.py / client_list.py / roster_dialog.py   # client roster store, checklist, manage dialog
├── folders.py                       # one-click creation of the four save folders
├── config.py                        # DPAPI-encrypted settings
├── naming.py / validators.py / events.py / reports.py
└── branding/                        # palette (single source of colour/spacing/type), asset lookup
scripts/                             # live-site diagnostic probes + icon generator
tests/                               # 266 pytest tests
docs/superpowers/                    # design specs + implementation plans for V2, V2.1, V2.2
old/retired versions/                # V1 and V2 kept for reference when V2/V2.1 were promoted
```

## Project Journey

103 commits between **21 May 2026** and **18 Sep 2026**, in five releases. The original v1 design spec and plan (21 May) were never committed in the source repo and were added later from the working tree.

| Version | When | What changed |
|---------|------|--------------|
| **V1** | 21–22 May | One dashboard (*Total Effort*) → one PDF per client. Tkinter window, DPAPI credentials, background worker with per-client recovery, PyInstaller exe. |
| **V2** | 25 May | Added the *Momentum* dashboard. Built side-by-side in `beta/` from a 15-task TDD plan, shipped as `ReportDownloaderBeta.exe` for a parallel trial, then promoted to root with V1 archived. |
| **V2.1** | 27 May | Excel export for Total Effort, four per-report save locations, and the billing CSV generated from the Excel files. |
| **V2.2** | 9–11 Sep | Branding (palette, generated icon, masthead, splash), the client roster and checklist that replaced a comma-separated text box, and startup performance. |
| **V2.3 / 2.4** | 11–18 Sep | Scrollable form sized to the screen, one-click save locations, a fix for cross-tab confusion, PDF retry, and one end-of-run summary. |

**What didn't work at first (and the fixes are in the history):**

- **Login detection against the real DOM.** The first build assumed the login form disappears after login. It doesn't; it is hidden. About a dozen `fix(automation)` commits on 22 May moved to "no *visible* password input", redirect-safe polling, forced incognito, `[id=...]` selectors for digit-prefixed element IDs, and capturing downloads at the *context* rather than page level.
- **"Execute finished" was a race.** Polling started before the report went busy, so it sometimes saw the previous result as done. It now waits for the busy state first.
- **A slow morning failed 62 of 62 downloads.** Total Effort's tab opened after its 30 s timeout, and Momentum's `expect_page()` grabbed it and drove the wrong report, so the same selector was missing 31 times in one second. The fix closes stray tabs *before* clicking, raises `WrongReportPage`, and raises the timeout to 90 s.
- **One PDF timeout cost a client its Excel and billing row.** The worker now retries the PDF and still collects the Excel, and the run reports once at the end instead of burying failures mid-log.
- **Startup took too long.** Deferring `playwright` / `openpyxl` imports to **Start**, and bundling only the Chromium revisions Playwright resolves to, cut the exe from 1.53 GB to 291 MB. A pinned-PyInstaller mismatch (`Bootloader did not set sys._pyinstaller_pyz!`) is documented in `BUILD.md` because it only reproduces in windowed builds.

## 🤖 Built with AI

Built with [Claude Code](https://claude.com/claude-code) as pair programmer, using a
spec → plan → test-driven, task-by-task workflow. Every major version has a design spec and an
implementation plan in [`docs/superpowers/`](docs/superpowers/).

- **35** Claude Code sessions (4 in the main folder, 31 in the V2.2 worktree used for subagent-driven development)
- **103** commits, all co-authored with Claude; **58** already carried a Claude co-author trailer in the original history (37 Claude Opus, 21 Claude Sonnet), and **17** were made from Claude Code on the web
- **266** tests passing (up from 52 in the June portfolio snapshot)
- About **3,800** lines of application Python and **3,200** lines of tests

Claude wrote the specs and plans, implemented each task behind tests, and ran the reviews
that produced most of the `fix:` commits. The human side supplied the real-world failures:
live run logs pasted into sessions (the 62-of-62 failure, the lost billing row), plus the rules
the app must never break. It must never overwrite a roster it can't read, never log a password,
and always disconnect the portal session.

## License

MIT. See [LICENSE](LICENSE).

<!-- showcase:footer:start -->
---

<p align="center"><a href="https://github.com/Ark310/portfolio">← Back to the portfolio hub</a> · <a href="https://portfolio.khatris.ca">Interactive site</a> · <a href="https://github.com/Ark310/experience">Experience</a></p>

**Related projects:** [Incident Report Scraper](https://github.com/Ark310/incident-report-scraper) · [Portal Account De-Activator](https://github.com/Ark310/portal-account-deactivator) · [Mailing List Builder](https://github.com/Ark310/mailing-list-builder)
<!-- showcase:footer:end -->

## Author

**Abdul Raqeeb Khatri** · [GitHub @Ark310](https://github.com/Ark310)

<sub>Client names, the portal host and the logo in this repository are fictional placeholders; no real client data ships in any commit.</sub>
