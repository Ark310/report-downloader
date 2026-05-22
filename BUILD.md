# Building Report Downloader

Prerequisites:
- Python 3.11+ on Windows
- `pip install -r requirements.txt`
- `python -m playwright install chromium`

Build:
```
pyinstaller build.spec
```

Output: `dist/ReportDownloader.exe` (single file, bundles Chromium).

To distribute, share that `.exe`. No Python required on the target machine.
