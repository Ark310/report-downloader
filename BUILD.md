# Building Report Downloader

Produces a single `ReportDownloader.exe` that supports both reports — Client Time Dashboard V5 ("Total Effort") and Client Momentum Dashboard V4 ("Momentum") — selected via checkboxes in the GUI.

Total Effort also downloads an Excel file per client, and a `Litware Billing {Month} {Year}.csv` is generated from those Excel files after each run. Earlier single-report (v1) and single-output-folder (v2) builds are archived under `old/retired versions/` if you need to roll back.

## Prerequisites

- Python 3.11+ on **Windows** (the app is Windows-only — it uses DPAPI for credentials and Tkinter for the UI)
- A working network connection so PyInstaller can grab Chromium

## One-time setup

From PowerShell in the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
```

This installs Python deps and downloads the Chromium build that Playwright will use.

## Build

```powershell
pyinstaller build.spec
```

Output: `dist\ReportDownloader.exe` (single file, bundles Chromium). The exe bundles:

- The Python runtime
- Playwright + the Chromium binaries it downloaded
- Tkinter (Tcl/Tk runtime)
- `tkcalendar` and `pywin32` for the calendar pickers and DPAPI credential storage
- `openpyxl` for reading the Total Effort Excel files when generating the billing CSV

Typical size: ~200 MB (most of which is Chromium).

## Verify the build

From a directory **without** Python on PATH:

1. Copy `dist\ReportDownloader.exe` somewhere clean (e.g. `C:\Temp\ReportDownloader\`)
2. Double-click it. The GUI should appear, default URL pre-filled.
3. Run a one-client smoke test against `http://reports.contoso.example/` to confirm Chromium was bundled correctly.

If the exe immediately closes or shows a Chromium-related error, the Playwright browser binaries weren't packaged. Re-run `python -m playwright install chromium` and rebuild.

## Distributing

Just share `ReportDownloader.exe`. The target machine doesn't need Python, Playwright, or anything else preinstalled — Windows 10/11 only.

Credentials, when remembered, are encrypted via Windows DPAPI and stored per-user under `%LOCALAPPDATA%\ReportDownloader\config.json`. They cannot be decrypted by another Windows user, even on the same machine.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build fails with `ModuleNotFoundError: babel.numbers` | `pip install babel`, rebuild |
| `ModuleNotFoundError: openpyxl` | `pip install openpyxl`, rebuild |
| Built exe crashes on Chromium launch | Re-run `python -m playwright install chromium`, rebuild |
| Built exe shows blank window on Windows N edition | Install the Media Feature Pack from Microsoft |
| Antivirus quarantines the exe | False positive on PyInstaller bundles; allowlist the exe or sign it |
