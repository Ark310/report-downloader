"""Entry point for Report Downloader."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _configure_playwright_path() -> None:
    """When running as a PyInstaller bundle, point Playwright at the bundled Chromium.

    PyInstaller extracts bundle data to a temporary directory at runtime,
    accessible via sys._MEIPASS. build.spec copies the developer's local
    ms-playwright folder into that bundle, but Playwright won't look there
    unless PLAYWRIGHT_BROWSERS_PATH is set explicitly.

    Has no effect when running from source — Playwright uses its default
    discovery (~/AppData/Local/ms-playwright on Windows).
    """
    if getattr(sys, "frozen", False):
        bundle_dir = Path(getattr(sys, "_MEIPASS", "."))
        bundled = bundle_dir / "ms-playwright"
        if bundled.exists():
            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(bundled))


_configure_playwright_path()

from report_downloader.gui import launch_gui  # noqa: E402  (after env setup)


if __name__ == "__main__":
    launch_gui()
