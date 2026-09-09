"""Static asset resolution — works from source and from a PyInstaller bundle.

Both rules here are load-bearing:

* The candidate order is fixed and explicit, never filesystem or glob order.
  Iteration order differs by machine, and a header that depends on it renders
  differently depending on where the app happens to run.
* A missing asset returns None rather than raising. A missing logo or icon is
  cosmetic, and refusing to start over one would be absurd — the app must also
  run from source before anyone has run scripts/make_downloader_icon.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

LOGO_CANDIDATES: tuple[str, ...] = (
    "Contoso-logo.png",
    "contoso_logo.png",
    "contoso-logo.png",
    "logo.png",
)

ICON_NAME = "report_downloader.ico"


def assets_dir() -> Path:
    """The assets folder — or sys._MEIPASS/assets when frozen by PyInstaller,
    since a packaged exe unpacks its data files into a temporary bundle
    directory rather than leaving them next to the source tree."""
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "assets"
    return Path(__file__).resolve().parent.parent.parent / "assets"


def logo_path() -> Path | None:
    """The first LOGO_CANDIDATES entry that exists, or None if none do."""
    base = assets_dir()
    for name in LOGO_CANDIDATES:
        candidate = base / name
        if candidate.is_file():
            return candidate
    return None


def icon_path() -> Path | None:
    """The generated icon, or None before it has been generated."""
    candidate = assets_dir() / ICON_NAME
    return candidate if candidate.is_file() else None
