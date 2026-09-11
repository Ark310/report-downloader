"""Importing the GUI must not drag in Playwright or openpyxl.

Nothing renders until every module-scope import has finished, so a Playwright
import at the top of gui.py is time the user spends looking at no window.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _modules_after_importing(target: str) -> set[str]:
    """Import `target` in a clean interpreter and report what came with it.

    A subprocess, not importlib.reload: pytest has already imported half the
    package by the time this test runs, so an in-process check would pass
    regardless of what gui.py does.

    cwd is pinned to the repo root: pytest inserts the repo root into
    sys.path itself, but a bare subprocess resolves `import
    report_downloader...` from its own working directory, so without this
    the test passes or fails depending on where pytest was invoked from
    rather than on what gui.py imports.
    """
    code = (
        f"import importlib, sys; importlib.import_module({target!r}); "
        "print('\\n'.join(sorted(sys.modules)))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=_REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, (
        f"importing {target!r} failed in a clean subprocess:\n{out.stderr}"
    )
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
