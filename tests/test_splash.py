"""The splash must never outlive a failed startup."""
from __future__ import annotations

import tkinter as tk

import pytest

from report_downloader.splash import show_status, startup_splash


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    window.withdraw()
    yield window
    window.destroy()


def test_the_splash_closes_on_the_happy_path(root):
    with startup_splash(root) as splash:
        assert splash is not None
        assert splash.winfo_exists()
    assert not splash.winfo_exists()


def test_the_splash_closes_even_when_startup_raises(root):
    """A splash left up after the window's __init__ raises leaves a branded
    rectangle with no window behind it and no error visible."""
    captured = {}

    with pytest.raises(RuntimeError, match="startup blew up"):
        with startup_splash(root) as splash:
            captured["splash"] = splash
            raise RuntimeError("startup blew up")

    assert captured["splash"] is not None
    assert not captured["splash"].winfo_exists()


def test_the_splash_can_be_disabled_and_status_tolerates_none(root):
    """The tests construct no splash, so a status update must never be the
    thing that breaks them."""
    with startup_splash(root, enabled=False) as splash:
        assert splash is None
        show_status(splash, "no splash here")      # must not raise


def test_show_status_updates_the_message(root):
    with startup_splash(root) as splash:
        show_status(splash, "Loading client roster…")
        assert splash.status_var.get() == "Loading client roster…"


def test_the_splash_carries_the_product_name_and_version(root):
    from report_downloader import __version__

    with startup_splash(root) as splash:
        rendered = _all_label_text(splash)
    assert "Report Downloader" in rendered
    assert __version__ in rendered


def _all_label_text(widget) -> str:
    out = []
    for child in widget.winfo_children():
        try:
            out.append(str(child.cget("text")))
        except tk.TclError:
            pass
        out.append(_all_label_text(child))
    return " ".join(out)
