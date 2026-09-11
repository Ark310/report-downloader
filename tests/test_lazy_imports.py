"""Importing the GUI must not drag in Playwright or openpyxl.

Nothing renders until every module-scope import has finished, so a Playwright
import at the top of gui.py is time the user spends looking at no window.
"""
from __future__ import annotations

import subprocess
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

from report_downloader import config as cfg_mod
from report_downloader import roster
from report_downloader.gui import ReportDownloaderApp
from report_downloader.roster import ClientEntry
from report_downloader.worker import JobSpec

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


def test_on_start_invokes_the_deferred_run_job_with_a_jobspec(root, tmp_path, monkeypatch):
    """_on_start is the Start button -- the app's primary action -- and it is
    where this task's three deferred imports (PlaywrightAutomation, JobSpec,
    run_job) actually get used. Construction alone never touches any of the
    three, so a construction-only test cannot fail when the deferral breaks:
    an import that lands after its first use fails only at runtime, only
    when a user presses Start, and the rest of the suite stays green. This
    test drives _on_start directly instead.

    `from X import Y` inside a function does a fresh attribute lookup on the
    already-imported module each call, so patching the module attribute
    before calling _on_start is picked up by the deferred import.
    """
    roster_path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: roster_path)
    roster.save_roster([ClientEntry("Acme", True)], roster_path)
    monkeypatch.setattr(cfg_mod, "default_config_path", lambda: tmp_path / "config.json")

    app = ReportDownloaderApp(root)
    app.url_var.set("http://example.com/")
    app.username_var.set("a-user")
    app.password_var.set("a-password")
    app.start_picker.set_date(date(2026, 1, 1))
    app.end_picker.set_date(date(2026, 1, 31))
    for var_name in (
        "output_effort_pdf_var", "output_effort_excel_var",
        "output_momentum_var", "output_billing_var",
    ):
        getattr(app, var_name).set(str(tmp_path))

    calls: list[JobSpec] = []

    def fake_run_job(spec, auto, events, stop_flag) -> None:
        calls.append(spec)

    with patch("report_downloader.automation.PlaywrightAutomation"), \
         patch("report_downloader.worker.run_job", fake_run_job):
        app._on_start()
        thread = app.worker_thread
        assert thread is not None, "Start did not spawn a worker thread"
        # Bounded: fake_run_job returns immediately, so this never waits the
        # full timeout on success, and can't hang the suite on failure.
        thread.join(timeout=2)
        assert not thread.is_alive(), "worker thread did not finish within the timeout"

    assert len(calls) == 1
    assert isinstance(calls[0], JobSpec)


def test_on_start_returns_before_the_deferred_imports_when_validation_fails(
        root, tmp_path, monkeypatch):
    """The deferred Playwright/openpyxl imports used to run before
    validate_inputs, on the Tk main thread with no repaint -- so an invalid
    form paid a multi-second import cost, freezing the window, only to be
    rejected anyway. Moving the imports past validation means a bad form
    returns immediately, and never reaches the "Starting browser engine…"
    status line that only makes sense once a run is actually about to
    start."""
    roster_path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: roster_path)
    roster.save_roster([ClientEntry("Acme", True)], roster_path)
    monkeypatch.setattr(cfg_mod, "default_config_path", lambda: tmp_path / "config.json")

    app = ReportDownloaderApp(root)
    app.url_var.set("http://example.com/")
    # username/password left blank -- validate_inputs raises before ever
    # reaching the deferred imports.

    app._on_start()

    assert app.error_label.cget("text") == "Username is required"
    assert app.progress_client_label.cget("text") == "Idle"
    assert app.worker_thread is None


def test_on_start_reports_the_roster_load_error_instead_of_tick_at_least_one(
        root, tmp_path, monkeypatch):
    """With an unreadable roster, selected_names() is always [], which
    validate_clients() cannot tell apart from an ordinary empty selection --
    so without checking the checklist's own load-error state first, Start
    would answer a broken roster file with "Tick at least one client",
    asking the user to do something there is no way to do."""
    roster_path = tmp_path / "clients.json"
    roster_path.write_text('{"clients": "not-a-list"}', encoding="utf-8")
    monkeypatch.setattr(roster, "roster_path", lambda: roster_path)
    monkeypatch.setattr(cfg_mod, "default_config_path", lambda: tmp_path / "config.json")

    app = ReportDownloaderApp(root)

    app._on_start()

    message = app.error_label.cget("text")
    assert "Tick at least one client" not in message
    assert str(roster_path) in message
    assert app.worker_thread is None
