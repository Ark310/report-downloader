"""Importing the GUI must not drag in Playwright or openpyxl.

Nothing renders until every module-scope import has finished, so a Playwright
import at the top of gui.py is time the user spends looking at no window.
"""
from __future__ import annotations

import subprocess
import sys


def _modules_after_importing(target: str) -> set[str]:
    """Import `target` in a clean interpreter and report what came with it.

    A subprocess, not importlib.reload: pytest has already imported half the
    package by the time this test runs, so an in-process check would pass
    regardless of what gui.py does.
    """
    code = (
        f"import importlib, sys; importlib.import_module({target!r}); "
        "print('\\n'.join(sorted(sys.modules)))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, check=True)
    return set(out.stdout.split())


def test_importing_the_gui_does_not_import_playwright():
    assert "playwright" not in _modules_after_importing("report_downloader.gui")


def test_importing_the_gui_does_not_import_openpyxl():
    assert "openpyxl" not in _modules_after_importing("report_downloader.gui")


def test_importing_the_worker_does_not_import_openpyxl():
    """worker imports billing, and billing imports openpyxl at module scope."""
    assert "openpyxl" not in _modules_after_importing("report_downloader.worker")


def test_the_gui_still_constructs_with_the_deferred_imports(root):
    """Deferring the imports out of module scope must not break construction:
    every name gui.py uses at class-definition or __init__ time still has to
    be in scope."""
    from report_downloader.gui import ReportDownloaderApp

    ReportDownloaderApp(root)
