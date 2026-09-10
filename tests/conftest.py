"""Shared fixtures for GUI regression tests.

Windows-only: tk.Tk() intermittently raises TclError on rapid
back-to-back window creation on this machine, even though a display is
present. Six consecutive runs of test_branding.py + test_splash.py with
a bare try/except (skip on any TclError) measured:

    33 passed, 1 skipped
    32 passed, 2 skipped
    34 passed
    34 passed
    33 passed, 1 skipped
    34 passed

Three of six runs silently skipped at least one test. That's dangerous
here specifically: this branch's main test contribution is roughly ten
display-dependent GUI regression tests — the Tk blank-box `.image`
guard, the `clam` theme guard, the splash-must-not-outlive-a-failed-
startup guard — and a fixture that skips on a transient failure means a
run can report green while protecting none of them.

The retry below is short and bounded: a handful of attempts with a
brief sleep between them, giving a transient TclError a chance to clear
before we give up. It must stay small — this is not a way to cope with
a slow environment — and a genuinely headless machine must still skip
promptly rather than hang. Do not "simplify" this back into a bare
try/except; that reintroduces the skip rate measured above.
"""
from __future__ import annotations

import time
import tkinter as tk

import pytest

_TK_CREATE_ATTEMPTS = 3
_TK_CREATE_BACKOFF_SECONDS = 0.1


@pytest.fixture
def root():
    window = None
    last_error = None
    for attempt in range(_TK_CREATE_ATTEMPTS):
        try:
            window = tk.Tk()
            break
        except tk.TclError as exc:
            last_error = exc
            if attempt < _TK_CREATE_ATTEMPTS - 1:
                time.sleep(_TK_CREATE_BACKOFF_SECONDS)
    if window is None:
        pytest.skip(f"no display available: {last_error}")
    window.withdraw()
    yield window
    window.destroy()
