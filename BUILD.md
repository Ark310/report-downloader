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

`build.spec` also hard-requires `assets/report_downloader.ico` to exist — the
build fails immediately if it's missing. It's committed, so a normal build
doesn't need to regenerate it; only run this if it's missing or you've
changed the palette:

```powershell
python scripts/make_downloader_icon.py
```

It draws the icon from `report_downloader.branding.palette` (never hand-edit
hex values into it) and writes `assets/report_downloader.ico`.

## Build

**Build from the activated venv, not a system Python.** `requirements.txt`
pins `pyinstaller==6.11.1` for a reason: PyInstaller ships its own bootloader
executables, and a different version's *windowed* bootloader can produce an
exe that builds cleanly, reports success, and then dies on launch with
`Bootloader did not set sys._pyinstaller_pyz!`. The console bootloader is
unaffected, so a `console=True` build masks the problem entirely. Check before
building:

```powershell
.\.venv\Scripts\Activate.ps1
python -c "import PyInstaller; print(PyInstaller.__version__)"   # expect 6.11.1
pyinstaller build.spec
```

If the venv predates a dependency being added, re-run
`pip install -r requirements.txt` inside it — a venv missing `openpyxl` or
`pillow` will fail the test suite before it ever reaches a build.

Output: `dist\ReportDownloader.exe` (single file, bundles Chromium). The exe bundles:

- The Python runtime
- One Chromium build plus its headless shell (see below) — not every browser Playwright can download
- Tkinter (Tcl/Tk runtime)
- `tkcalendar` and `pywin32` for the calendar pickers and DPAPI credential storage
- `openpyxl` for reading the Total Effort Excel files when generating the billing CSV

`build.spec` resolves the exact Chromium + headless-shell + winldd
directories it needs from Playwright's own `browsers.json` and bundles only
those — not the developer machine's entire `ms-playwright` folder, which can
hold several Chromium builds plus Firefox, WebKit and ffmpeg left over from
past `playwright install` runs.

Measured on 2026-09-11: **291 MB**, against 1.53 GB for the V2.1 build that
bundled the whole `ms-playwright` folder. Expect roughly this, but measure
rather than assume — the figure moves with whatever Chromium revision the
pinned Playwright resolves to. The startup pause before the splash appears
(~14 s here) is PyInstaller onefile extracting that archive on every launch,
and it scales with the bundle size.

## Verify the build

From a directory **without** Python on PATH:

1. Copy `dist\ReportDownloader.exe` somewhere clean (e.g. `C:\Temp\ReportDownloader\`)
2. Double-click it. The GUI should appear, default URL pre-filled.
3. Run a one-client smoke test against `http://reports.contoso.example/` to confirm Chromium was bundled correctly.

If the exe immediately closes or shows a Chromium-related error, the Playwright browser binaries weren't packaged. Re-run `python -m playwright install chromium` and rebuild.

## Distributing

Just share `ReportDownloader.exe`. The target machine doesn't need Python, Playwright, or anything else preinstalled — Windows 10/11 only.

Credentials, when remembered, are encrypted via Windows DPAPI and stored per-user under `%LOCALAPPDATA%\ReportDownloader\config.json`. They cannot be decrypted by another Windows user, even on the same machine.

The client roster (which clients appear in the checklist, and which are ticked) lives beside it at `%LOCALAPPDATA%\ReportDownloader\clients.json`, kept separate so a corrupt roster can never take the saved credentials down with it.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build fails with `ModuleNotFoundError: babel.numbers` | `pip install babel`, rebuild |
| `ModuleNotFoundError: openpyxl` | `pip install openpyxl`, rebuild |
| Built exe dies instantly with `Bootloader did not set sys._pyinstaller_pyz!` | PyInstaller version mismatch — you built with a Python whose PyInstaller isn't the pinned 6.11.1. Activate `.venv`, confirm the version, rebuild. A `console=True` build will *not* reproduce this. |
| Built exe crashes on Chromium launch | Re-run `python -m playwright install chromium`, rebuild |
| Built exe shows blank window on Windows N edition | Install the Media Feature Pack from Microsoft |
| Antivirus quarantines the exe | False positive on PyInstaller bundles; allowlist the exe or sign it |
