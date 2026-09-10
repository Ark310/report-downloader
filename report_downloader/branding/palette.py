"""The application palette and the ttk theme built from it.

Weekly Time Reports derives its GUI colours from the workbook's openpyxl ARGB
constants, so the window and the workbook cannot disagree about Contoso's
colour. This app writes a CSV rather than a workbook, so there is no ARGB
source to derive from — these values are stated here, and this module is the
one definition of them. No hex literal belongs anywhere else in the app.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

BRAND = "#51639e"
BRAND_DEEP = "#3f4f82"
WARM = "#de9b6f"          # accent: the progress bar
HEADER_BG = "#f7f8fb"     # near-white, so the logo's dark navy ink reads
BORDER = "#d4d8e4"
SURFACE = "#eceef5"       # muted fill: progress trough, scrollbar
PAPER = "#ffffff"         # the white ground most widgets sit on
INK = "#1a1a1a"           # default foreground text
MUTED = "#5a6070"
OK = "#1e7a4a"            # confirmation lines
ERROR = "#9c0006"         # matches the workbook's red text in the sibling app

# --- type scale -------------------------------------------------------------
# Five steps, each a clear jump rather than a 1px nudge, so hierarchy reads
# from size before weight. Nothing below CAPTION for real content.
TITLE_PX = 21
HEADING_PX = 16
BODY_PX = 14
CAPTION_PX = 12
MICRO_PX = 11

LOGO_HEIGHT = 40          # masthead logo, in pixels

# --- spacing ----------------------------------------------------------------
# One 4px base unit, so padding has a rhythm instead of a per-widget guess.
UNIT = 4
TIGHT = UNIT              # 4  — inside a control
SNUG = UNIT * 2           # 8  — between related controls
ROOMY = UNIT * 3          # 12 — between groups
LOOSE = UNIT * 4          # 16 — between sections

FONT_FAMILY = "Segoe UI"


def font(size_px: int, weight: str = "normal") -> tuple[str, int, str]:
    """A Tk font spec at a pixel size.

    Tk reads a NEGATIVE size as pixels and a positive one as points, so the
    negation is what makes the px scale above mean what it says.
    """
    return (FONT_FAMILY, -size_px, weight)


def apply_theme(root: tk.Misc) -> ttk.Style:
    """Configure ttk with the palette above.

    The base theme is 'clam', deliberately. On Windows ttk defaults to 'vista',
    where the OS draws control backgrounds and most configure() colour options
    are silently ignored — an app themed on vista simply stays grey.

    Imports nothing heavier than tkinter, so this stays callable while the
    splash is on screen.
    """
    style = ttk.Style(root)
    style.theme_use("clam")

    root.option_add("*Font", font(BODY_PX))

    style.configure(".", background=PAPER, foreground=INK,
                    font=font(BODY_PX))
    style.configure("TFrame", background=PAPER)
    style.configure("TLabel", background=PAPER)
    style.configure("TCheckbutton", background=PAPER)
    style.configure("TRadiobutton", background=PAPER)

    style.configure("TLabelframe", background=PAPER, bordercolor=BORDER)
    style.configure("TLabelframe.Label", background=PAPER,
                    foreground=BRAND_DEEP, font=font(BODY_PX, "bold"))

    style.configure("TButton", background=BRAND_DEEP, foreground=PAPER,
                    bordercolor=BRAND_DEEP, focuscolor=BRAND,
                    padding=(ROOMY, SNUG))
    style.map("TButton",
              background=[("active", BRAND), ("disabled", SURFACE)],
              foreground=[("disabled", MUTED)])

    style.configure("TEntry", fieldbackground=PAPER, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, padding=TIGHT)
    style.map("TEntry", bordercolor=[("focus", BRAND)])

    # WARM on the progress bar is the one place the accent appears.
    style.configure("Horizontal.TProgressbar", background=WARM,
                    troughcolor=SURFACE, bordercolor=BORDER, lightcolor=WARM,
                    darkcolor=WARM)

    style.configure("Vertical.TScrollbar", background=SURFACE,
                    troughcolor=PAPER, bordercolor=BORDER,
                    arrowcolor=MUTED)

    # Named styles for the two confirmation lines, so callers set a style
    # rather than retyping a hex value.
    style.configure("Ok.TLabel", background=PAPER, foreground=OK)
    style.configure("Error.TLabel", background=PAPER, foreground=ERROR)
    style.configure("Muted.TLabel", background=PAPER, foreground=MUTED,
                    font=font(CAPTION_PX))

    return style
