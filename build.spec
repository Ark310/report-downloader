# build.spec — PyInstaller spec for Report Downloader
# Run with: pyinstaller build.spec
#
# The browser bundling here is the whole reason this file is not three lines.
#
# It used to read `datas=[(str(PLAYWRIGHT_DIR), "ms-playwright")]`, which copies
# the developer's ENTIRE ms-playwright folder into the bundle. On the build
# machine that was 3.4 GB — four Chromium builds, four headless shells, two
# Firefox, two WebKit, ffmpeg — producing a 1.6 GB onefile exe that PyInstaller
# unpacked in full on every single launch.
#
# The app calls sync_playwright().chromium.launch() and nothing else, so all of
# that except one Chromium was dead weight. The revisions are resolved from
# Playwright's own browsers.json rather than hardcoded, because a hardcoded
# "1148" survives a Playwright upgrade and silently ships a Chromium the new
# driver refuses to drive.
import importlib.util
import json
import os
import pathlib

PLAYWRIGHT_DIR = pathlib.Path(os.environ["USERPROFILE"]) / "AppData/Local/ms-playwright"

_package = pathlib.Path(importlib.util.find_spec("playwright").origin).parent
_manifest = json.loads(
    (_package / "driver" / "package" / "browsers.json").read_text(encoding="utf-8"))
_revisions = {b["name"]: b["revision"] for b in _manifest["browsers"]}


def _revision(key):
    # .get(), not [], so a Playwright upgrade that renames or drops a key
    # fails with a named, actionable SystemExit instead of a bare KeyError
    # traceback mid-build.
    value = _revisions.get(key)
    if value is None:
        raise SystemExit(
            f"build.spec: Playwright's browsers.json has no '{key}' entry.\n"
            f"The installed playwright package likely changed its manifest "
            f"format. Check the version pinned in requirements.txt and update "
            f"build.spec's lookup keys to match."
        )
    return value


# browsers.json spells it with hyphens; the on-disk directory uses underscores.
_wanted = [
    f"chromium-{_revision('chromium')}",
    f"chromium_headless_shell-{_revision('chromium-headless-shell')}",
]
# winldd is how Playwright reports a missing DLL dependency on Windows. It is
# 260 KB and has no entry in browsers.json, so it is matched by name — and
# because nothing guarantees the glob matches, a zero-result glob is itself a
# missing-directory failure, not silent success.
_winldd_dirs = sorted(p.name for p in PLAYWRIGHT_DIR.glob("winldd-*"))
if not _winldd_dirs:
    raise SystemExit(
        f"build.spec: no winldd-* directory found under {PLAYWRIGHT_DIR}.\n"
        f"Run `python -m playwright install chromium` and rebuild — bundling "
        f"without it produces an exe that cannot launch a browser."
    )
_wanted += _winldd_dirs

browser_datas = []
for _name in _wanted:
    _source = PLAYWRIGHT_DIR / _name
    if not _source.is_dir():
        # Loudly, at build time. A missing browser directory otherwise produces
        # an exe that looks fine and cannot launch a browser, discovered only by
        # the user.
        raise SystemExit(
            f"build.spec: {_source} is missing.\n"
            f"Run `python -m playwright install chromium` and rebuild — bundling "
            f"without it produces an exe that cannot launch a browser."
        )
    browser_datas.append((str(_source), f"ms-playwright/{_name}"))

block_cipher = None

a = Analysis(
    ["report_downloader/main.py"],
    pathex=[],
    binaries=[],
    datas=[("assets", "assets"), *browser_datas],
    # tkcalendar needs babel.numbers at runtime; openpyxl and et_xmlfile are
    # imported lazily by billing.py, so PyInstaller cannot see them statically.
    hiddenimports=["tkcalendar", "babel.numbers", "openpyxl", "et_xmlfile"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas,
    name="ReportDownloader",
    debug=False,
    strip=False,
    upx=False,
    # Windowed: a console flashing behind a desktop app looks broken.
    console=False,
    icon="assets/report_downloader.ico",
)
