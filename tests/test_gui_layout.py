"""Window sizing, scrolling, and the auto-create save-locations section.

The window was hard-coded to 820x780. On a 1289x859 screen, once the title
bar and taskbar are taken out, roughly 779px of height remain — so the form
was permanently one notch too tall and the Start button sat off-screen with
no way to reach it. These tests pin the two fixes: size to the screen, and
scroll when that is still not enough.
"""
from __future__ import annotations

import tkinter as tk

import pytest

from report_downloader import folders, gui
from report_downloader.folders import SUBFOLDER_NAMES


# --- window sizing (pure, no display needed) --------------------------------

def test_a_window_that_fits_is_left_alone():
    assert gui.fit_to_screen(820, 600, screen_w=1289, screen_h=859) == (820, 600)


def test_a_window_taller_than_the_screen_is_shrunk_to_fit():
    """The real regression: 780 tall against 859 of screen leaves nothing for
    the title bar and taskbar, so the bottom of the form is unreachable."""
    _, height = gui.fit_to_screen(820, 780, screen_w=1289, screen_h=859)
    assert height < 780
    assert height <= 859 - gui.SCREEN_CHROME_PX


def test_width_is_shrunk_on_a_narrow_screen_too():
    width, _ = gui.fit_to_screen(820, 600, screen_w=700, screen_h=859)
    assert width <= 700


def test_the_window_never_shrinks_below_a_usable_minimum():
    """A tiny or misreported screen must not produce a window too small to
    show anything — scrolling handles the overflow instead."""
    width, height = gui.fit_to_screen(820, 780, screen_w=200, screen_h=200)
    assert width >= gui.MIN_WINDOW_W
    assert height >= gui.MIN_WINDOW_H


# --- scrolling --------------------------------------------------------------

def test_the_form_sits_in_a_scrollable_canvas(root):
    """Without this the Start button is unreachable on a short screen."""
    app = gui.ReportDownloaderApp(root)
    assert isinstance(app.form_canvas, tk.Canvas)
    assert app.form_canvas.winfo_exists()


def test_the_scrollregion_covers_the_whole_form(root):
    app = gui.ReportDownloaderApp(root)
    root.update_idletasks()
    region = app.form_canvas.cget("scrollregion")
    assert region, "scrollregion never set — the canvas would not scroll"
    _, _, _, bottom = (float(v) for v in str(region).split())
    assert bottom > 0


def test_the_masthead_stays_outside_the_scrolling_area(root):
    """Branding should stay pinned while the form scrolls under it."""
    app = gui.ReportDownloaderApp(root)
    canvas_ancestors = []
    w = app.form_canvas
    while w is not None and w is not root:
        canvas_ancestors.append(str(w))
        w = w.master
    assert str(app.masthead) not in canvas_ancestors


# --- auto-create save locations ---------------------------------------------

def test_choosing_a_parent_creates_and_fills_all_four_locations(root, tmp_path, monkeypatch):
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **kw: str(tmp_path))
    app = gui.ReportDownloaderApp(root)

    app._on_choose_output_parent()

    filled = [
        app.output_effort_pdf_var.get(),
        app.output_effort_excel_var.get(),
        app.output_momentum_var.get(),
        app.output_billing_var.get(),
    ]
    assert [p.rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for p in filled] == list(SUBFOLDER_NAMES)
    assert all((tmp_path / name).is_dir() for name in SUBFOLDER_NAMES)


def test_choosing_a_parent_overwrites_paths_already_set(root, tmp_path, monkeypatch):
    """The user picked a parent — that is the instruction, not a suggestion."""
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **kw: str(tmp_path))
    app = gui.ReportDownloaderApp(root)
    app.output_momentum_var.set(r"C:\somewhere\else")

    app._on_choose_output_parent()

    assert app.output_momentum_var.get() != r"C:\somewhere\else"
    assert app.output_momentum_var.get().endswith("Momentum")


def test_cancelling_the_folder_dialog_changes_nothing(root, tmp_path, monkeypatch):
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **kw: "")
    app = gui.ReportDownloaderApp(root)
    app.output_momentum_var.set(r"C:\untouched")

    app._on_choose_output_parent()

    assert app.output_momentum_var.get() == r"C:\untouched"
    assert list(tmp_path.iterdir()) == []


def test_a_creation_failure_is_reported_and_leaves_the_fields_alone(root, tmp_path, monkeypatch):
    """A OneDrive lock or a read-only folder must say so, not fail silently
    and leave the user pressing Start against empty paths."""
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **kw: str(tmp_path))

    def refuse(parent):
        raise folders.FolderCreationFailed("Could not create X: Permission denied.")

    monkeypatch.setattr(gui.folders, "create_output_folders", refuse)
    app = gui.ReportDownloaderApp(root)
    app.output_momentum_var.set(r"C:\untouched")

    app._on_choose_output_parent()

    assert "Permission denied" in app.folder_status_var.get()
    assert app.output_momentum_var.get() == r"C:\untouched"


def test_a_successful_creation_confirms_what_it_did(root, tmp_path, monkeypatch):
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **kw: str(tmp_path))
    app = gui.ReportDownloaderApp(root)

    app._on_choose_output_parent()

    assert "4" in app.folder_status_var.get()
