# build.spec — PyInstaller spec for Report Downloader v2.1 Beta
import os
import pathlib

PLAYWRIGHT_DIR = pathlib.Path(os.environ["USERPROFILE"]) / "AppData/Local/ms-playwright"

block_cipher = None

a = Analysis(
    ["report_downloader/main.py"],
    pathex=[],
    binaries=[],
    datas=[(str(PLAYWRIGHT_DIR), "ms-playwright")],
    hiddenimports=["tkcalendar", "babel.numbers", "openpyxl", "et_xmlfile"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas,
    name="ReportDownloaderBeta",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
