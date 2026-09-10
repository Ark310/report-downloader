"""Branded startup splash.

Shown while the client roster and the form are built, so the first thing the
user sees is the product rather than a blank frame — and, once the heavy
imports move to Start (see worker/gui), so the window appears immediately
instead of after Playwright has finished importing.

The one rule that matters: **the splash must never outlive a failed startup.**
If building the window raises while the splash is up, closing it has to happen
before the error surfaces, or the user is left staring at a branded rectangle
with no window, no error and no way forward. startup_splash() is a context
manager for exactly that reason.
"""
from __future__ import annotations

import tkinter as tk
from contextlib import contextmanager

from report_downloader import __version__
from report_downloader.branding import assets, palette

WIDTH = 460
HEIGHT = 196          # tight to the content; the bottom strip is the status line
LOGO_HEIGHT = 54
RULE_WIDTH = 6


def build_splash(root: tk.Tk) -> tk.Toplevel:
    """A borderless, centred, always-on-top splash.

    The brand appears as a rule down the left edge rather than a filled panel,
    for the same reason the masthead is light: the logo's ink is dark navy and
    needs a light ground to read against.
    """
    window = tk.Toplevel(root)
    window.overrideredirect(True)
    window.attributes("-topmost", True)
    window.configure(bg=palette.PAPER)

    x = (window.winfo_screenwidth() - WIDTH) // 2
    y = (window.winfo_screenheight() - HEIGHT) // 2
    window.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")

    tk.Frame(window, bg=palette.BRAND, width=RULE_WIDTH).pack(side="left", fill="y")

    body = tk.Frame(window, bg=palette.PAPER)
    body.pack(side="left", fill="both", expand=True, padx=palette.LOOSE * 2,
              pady=palette.LOOSE)

    logo_file = assets.logo_path()
    if logo_file is not None:
        try:
            image = tk.PhotoImage(file=str(logo_file))
            factor = max(1, image.height() // LOGO_HEIGHT)
            image = image.subsample(factor, factor)
            label = tk.Label(body, image=image, bg=palette.PAPER, borderwidth=0)
            label.image = image      # Tk drops un-referenced images
            label.pack(anchor="w", pady=(0, palette.ROOMY))
        except tk.TclError:
            pass                     # an unreadable PNG is cosmetic

    tk.Label(body, text="Report Downloader", bg=palette.PAPER, fg=palette.BRAND_DEEP,
             font=palette.font(palette.TITLE_PX, "bold")).pack(anchor="w")
    tk.Label(body, text=f"Version {__version__}", bg=palette.PAPER, fg=palette.MUTED,
             font=palette.font(palette.MICRO_PX)).pack(anchor="w")

    window.status_var = tk.StringVar(value="Starting…")
    tk.Label(body, textvariable=window.status_var, bg=palette.PAPER, fg=palette.MUTED,
             font=palette.font(palette.CAPTION_PX)).pack(anchor="w",
                                                          pady=(palette.ROOMY, 0))
    return window


def show_status(splash: tk.Toplevel | None, message: str) -> None:
    """Update the splash's status line, if there is a splash at all.

    Tolerates None so callers need no branching — the tests construct no
    splash, and a status update must never be the thing that breaks them.
    """
    if splash is None:
        return
    splash.status_var.set(message)
    _repaint(splash)


@contextmanager
def startup_splash(root: tk.Tk, enabled: bool = True):
    """Show a splash for the duration of the block, always closing it.

    Yields the splash, or None when disabled. The finally is the whole point:
    a splash left on screen after the window fails to build leaves a branded
    rectangle with no window behind it and no error visible.
    """
    window = None
    if enabled:
        window = build_splash(root)
        _repaint(window)
    try:
        yield window
    finally:
        if window is not None:
            window.destroy()
            _repaint(root)


def _repaint(widget: tk.Misc) -> None:
    """Paint pending changes. A splash that never repaints is a grey box."""
    try:
        widget.update_idletasks()
    except tk.TclError:
        pass          # the widget is already gone; nothing to paint
