# Report Downloader V2.2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Promote the V2.1 beta to the project root, apply the Contoso branding, add an in-app client roster, and cut the exe from 1.6 GB to roughly 250 MB.

**Architecture:** The V2.1 code in `beta/` replaces the root wholesale (Task 1), then four independent feature strands land on it: a `branding/` subpackage supplying assets and a ttk theme (Tasks 2–4), a splash that shows while the app loads (Task 5), a `roster.py` store with a checklist widget and a management dialog replacing the comma-separated clients field (Tasks 6–8), and a build fix that ships only the Chromium revisions Playwright names in its own `browsers.json` (Tasks 9–10).

**Tech Stack:** Python 3.11+, Tkinter/ttk, tkcalendar, Playwright 1.49.0 (sync API, Chromium only), openpyxl, pywin32 (DPAPI), PyInstaller 6.11.1, Pillow (build-time only), pytest + pytest-mock.

**Spec:** `docs/superpowers/specs/2026-09-09-report-downloader-v2.2-design.md`

## Global Constraints

- **Windows-only.** DPAPI for credentials, Tkinter for the UI. No cross-platform accommodation.
- **Version is `2.2.0`**, defined once in `report_downloader/__init__.py` as `__version__`. The window title, masthead and splash all read it from there. No hardcoded version string anywhere else.
- **The Contoso logo is never fabricated or redrawn.** `assets/Contoso-logo.png` is copied from the user's Weekly Time Reports project. An icon is generic, so drawing one is fine; the logo is not.
- **Missing branding assets return `None`, never raise.** A missing logo or icon is cosmetic; refusing to start over one would be absurd.
- **Palette values live only in `report_downloader/branding/palette.py`.** No hex literal is retyped anywhere else in the app.
- **`ttk.Style` is configured on the `clam` base theme.** Windows' native `vista` theme has the OS draw backgrounds and ignores most `configure()` colour options, so a themed app left on `vista` silently stays grey.
- **The splash must never outlive a failed startup.** It closes in a `finally`, or a startup exception leaves a branded rectangle with no window and no error behind it.
- **A missing roster file seeds; a corrupt roster file raises.** Every run saves the roster, so reseeding on corruption means the next save destroys the user's curation permanently.
- **The app drives Chromium only.** `browser.py` calls `sync_playwright().chromium.launch()` and nothing else. Firefox, WebKit and ffmpeg are never bundled.
- **Pillow is a build-time dependency only.** It is imported by `scripts/make_downloader_icon.py` and by nothing the app runs.
- Run tests with `pytest` from the project root. `pytest.ini`'s `norecursedirs` keeps `old/` out of collection.

---

## File Structure

| File | Responsibility |
|---|---|
| `report_downloader/__init__.py` | **modified** — `__version__` only |
| `report_downloader/branding/assets.py` | **new** — resolve the logo and icon from source or bundle |
| `report_downloader/branding/palette.py` | **new** — colours, type scale, spacing, `apply_theme()` |
| `report_downloader/splash.py` | **new** — branded startup splash, closed in a `finally` |
| `report_downloader/roster.py` | **new** — `ClientEntry`, load/save/seed, pure add/rename/remove |
| `report_downloader/client_list.py` | **new** — the main-window checklist widget |
| `report_downloader/roster_dialog.py` | **new** — the Manage clients… dialog |
| `report_downloader/gui.py` | **modified** — masthead, checklist, lazy imports |
| `report_downloader/main.py` | **modified** — theme, icon and splash wiring |
| `report_downloader/validators.py` | **modified** — `validate_clients()` replaces `parse_clients()` |
| `report_downloader/worker.py` | **modified** — lazy `billing` import |
| `scripts/make_downloader_icon.py` | **new** — generate the multi-size `.ico` |
| `build.spec` | **modified** — selective browser bundling, assets, icon |

`client_list.py`, `roster_dialog.py` and `splash.py` sit beside `gui.py` at the package root rather than in a `gui/` subpackage, because `gui.py` already lives there and this codebase has no GUI subpackage to join.

---

## Task 1: Promote `beta/` to the project root

**Files:**
- Move: `report_downloader/`, `tests/`, `build.spec`, `pytest.ini`, `requirements.txt` → `old/retired versions/v2/`
- Move: `beta/report_downloader/`, `beta/tests/`, `beta/build.spec`, `beta/pytest.ini`, `beta/requirements.txt` → project root
- Delete: `beta/`
- Modify: `build.spec`, `README.md`, `BUILD.md`

**Interfaces:**
- Consumes: nothing.
- Produces: the V2.1 codebase at the root — `report_downloader.billing`, `Config`'s four `output_folder_*` fields, `JobSpec`'s four `output_dir_*` fields, and `automation.PlaywrightAutomation.download_excel(...)`. Every later task builds on this.

`beta/` is a strict superset of the root: it adds `billing.py` and `test_billing.py` and modifies seven modules. Nothing at the root is newer. This is a replacement, not a three-way merge.

- [ ] **Step 1: Confirm the beta suite is green before moving anything**

```bash
cd beta && python -m pytest -q; cd ..
```

Expected: all tests pass. If anything fails, **stop** — do not promote a red suite.

- [ ] **Step 2: Archive the current root as v2**

```bash
mkdir -p "old/retired versions/v2"
git mv report_downloader "old/retired versions/v2/report_downloader"
git mv tests "old/retired versions/v2/tests"
git mv build.spec "old/retired versions/v2/build.spec"
git mv pytest.ini "old/retired versions/v2/pytest.ini"
git mv requirements.txt "old/retired versions/v2/requirements.txt"
```

- [ ] **Step 3: Promote beta to the root**

```bash
git mv beta/report_downloader report_downloader
git mv beta/tests tests
git mv beta/build.spec build.spec
git mv beta/pytest.ini pytest.ini
git mv beta/requirements.txt requirements.txt
rm -rf beta
```

`beta/build/`, `beta/dist/` and `beta/test_output.txt` are untracked artifacts; `rm -rf beta` is the right disposal.

- [ ] **Step 4: Drop "Beta" from the build artifact name**

In `build.spec`, change the header comment and the exe name:

```python
# build.spec — PyInstaller spec for Report Downloader
```

```python
    name="ReportDownloader",
```

- [ ] **Step 5: Run the full suite from the root**

Run: `python -m pytest -q`
Expected: PASS, and the count matches Step 1's. This green run is the checkpoint proving the promotion was clean.

- [ ] **Step 6: Update README.md and BUILD.md for V2.1's shipped behaviour**

Both currently describe a single output folder and no billing CSV. Replace those descriptions with:

- Four labelled save locations: Total Effort PDF, Total Effort Excel, Momentum, Billing output.
- Total Effort downloads both a PDF and an Excel file per client; Momentum downloads a PDF only.
- After the client loop, `Litware Billing {Month} {Year}.csv` is written to the billing folder with Offshore / Onshore / Premier Services totals extracted from each Excel file's "Billable Distribution" tab.
- In BUILD.md's troubleshooting table, add: `ModuleNotFoundError: openpyxl` → `pip install openpyxl`, rebuild.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "chore: promote beta/ to project root — V2.1 becomes active

Archives the V2 root under old/retired versions/v2/, following the same
shape as 443b2e3 and e624ee7. beta/ was a strict superset: it adds
billing.py and test_billing.py and modifies seven modules, so this is a
replacement rather than a merge.

README and BUILD now describe the four save locations and the billing
CSV, which they did not mention.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 2: Branding assets and palette

**Files:**
- Create: `report_downloader/branding/__init__.py`, `report_downloader/branding/assets.py`, `report_downloader/branding/palette.py`
- Create: `assets/Contoso-logo.png` (copied)
- Test: `tests/test_branding.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `assets.assets_dir() -> Path`
  - `assets.logo_path() -> Path | None`
  - `assets.icon_path() -> Path | None`
  - `assets.LOGO_CANDIDATES: tuple[str, ...]`, `assets.ICON_NAME: str`
  - `palette.BRAND/BRAND_DEEP/WARM/HEADER_BG/BORDER/SURFACE/MUTED/OK/ERROR: str` (CSS hex)
  - `palette.TITLE_PX/HEADING_PX/BODY_PX/CAPTION_PX/MICRO_PX: int`, `palette.LOGO_HEIGHT: int`
  - `palette.UNIT/TIGHT/SNUG/ROOMY/LOOSE: int`
  - `palette.apply_theme(root: tk.Misc) -> ttk.Style`

- [ ] **Step 1: Copy the logo**

```bash
mkdir -p assets
cp "../Weekly Time Reports/assets/Contoso-logo.png" assets/Contoso-logo.png
```

Run from the project root. If the relative path does not resolve, use the absolute path `C:\Users\AbdulRaqeebKhatri\OneDrive\Documents\Weekly Time Reports\assets\Contoso-logo.png`. **Do not redraw or regenerate this file.**

- [ ] **Step 2: Write the failing tests**

Create `tests/test_branding.py`:

```python
"""Branding: asset resolution must be deterministic, and must degrade to None."""
from __future__ import annotations

import re

import pytest

from report_downloader.branding import assets, palette

HEX = re.compile(r"^#[0-9a-f]{6}$")


def test_logo_path_is_none_when_the_folder_is_empty(tmp_path, monkeypatch):
    """The app must work before anyone has supplied a logo."""
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    assert assets.logo_path() is None


def test_logo_path_finds_the_first_candidate_present(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    (tmp_path / assets.LOGO_CANDIDATES[0]).write_bytes(b"\x89PNG\r\n\x1a\n")
    assert assets.logo_path() == tmp_path / assets.LOGO_CANDIDATES[0]


def test_logo_path_prefers_the_earliest_candidate_when_several_are_present(tmp_path, monkeypatch):
    """Written in reverse LOGO_CANDIDATES order, so a pass cannot come from
    filesystem iteration order — which differs by machine and would make the
    header depend on where the app happens to run."""
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    for name in reversed(assets.LOGO_CANDIDATES):
        (tmp_path / name).write_bytes(b"\x89PNG\r\n\x1a\n")
    assert assets.logo_path() == tmp_path / assets.LOGO_CANDIDATES[0]


def test_the_supplied_logo_is_tried_first():
    assert assets.LOGO_CANDIDATES[0] == "Contoso-logo.png"


def test_the_committed_logo_is_found_from_source():
    found = assets.logo_path()
    assert found is not None and found.name == "Contoso-logo.png"


def test_icon_path_is_none_before_the_icon_is_generated(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "assets_dir", lambda: tmp_path)
    assert assets.icon_path() is None


def test_assets_dir_honours_meipass_when_frozen(tmp_path, monkeypatch):
    """A PyInstaller bundle unpacks data files into a temp directory rather
    than leaving them beside the source tree."""
    monkeypatch.setattr(assets.sys, "_MEIPASS", str(tmp_path), raising=False)
    assert assets.assets_dir() == tmp_path / "assets"


@pytest.mark.parametrize("name", [
    "BRAND", "BRAND_DEEP", "WARM", "HEADER_BG", "BORDER", "SURFACE", "MUTED", "OK", "ERROR",
])
def test_every_palette_colour_is_lowercase_css_hex(name):
    assert HEX.match(getattr(palette, name)), name


def test_the_header_is_light_so_the_dark_ink_logo_reads():
    """The logo's ink is dark navy. Painting the medium-blue BRAND behind it
    is dark-on-medium and reads muddy, so the header ground stays near-white
    and the brand colour moves to the rule and the title."""
    assert palette.HEADER_BG != palette.BRAND
    r, g, b = (int(palette.HEADER_BG[i:i + 2], 16) for i in (1, 3, 5))
    assert (r + g + b) / 3 > 200


def test_the_spacing_scale_is_built_from_one_unit():
    assert (palette.TIGHT, palette.SNUG, palette.ROOMY, palette.LOOSE) == (
        palette.UNIT, palette.UNIT * 2, palette.UNIT * 3, palette.UNIT * 4)
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `python -m pytest tests/test_branding.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'report_downloader.branding'`

- [ ] **Step 4: Create the package marker**

Create `report_downloader/branding/__init__.py`:

```python
"""Contoso branding: asset resolution and the application palette."""
```

- [ ] **Step 5: Implement `assets.py`**

Create `report_downloader/branding/assets.py`:

```python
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
```

- [ ] **Step 6: Implement `palette.py`**

Create `report_downloader/branding/palette.py`:

```python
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
SURFACE = "#eceef5"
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

    style.configure(".", background="#ffffff", foreground="#1a1a1a",
                    font=font(BODY_PX))
    style.configure("TFrame", background="#ffffff")
    style.configure("TLabel", background="#ffffff")
    style.configure("TCheckbutton", background="#ffffff")
    style.configure("TRadiobutton", background="#ffffff")

    style.configure("TLabelframe", background="#ffffff", bordercolor=BORDER)
    style.configure("TLabelframe.Label", background="#ffffff",
                    foreground=BRAND_DEEP, font=font(BODY_PX, "bold"))

    style.configure("TButton", background=BRAND_DEEP, foreground="#ffffff",
                    bordercolor=BRAND_DEEP, focuscolor=BRAND,
                    padding=(ROOMY, SNUG))
    style.map("TButton",
              background=[("active", BRAND), ("disabled", SURFACE)],
              foreground=[("disabled", MUTED)])

    style.configure("TEntry", fieldbackground="#ffffff", bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, padding=TIGHT)
    style.map("TEntry", bordercolor=[("focus", BRAND)])

    # WARM on the progress bar is the one place the accent appears.
    style.configure("Horizontal.TProgressbar", background=WARM,
                    troughcolor=SURFACE, bordercolor=BORDER, lightcolor=WARM,
                    darkcolor=WARM)

    style.configure("Vertical.TScrollbar", background=SURFACE,
                    troughcolor="#ffffff", bordercolor=BORDER,
                    arrowcolor=MUTED)

    # Named styles for the two confirmation lines, so callers set a style
    # rather than retyping a hex value.
    style.configure("Ok.TLabel", background="#ffffff", foreground=OK)
    style.configure("Error.TLabel", background="#ffffff", foreground=ERROR)
    style.configure("Muted.TLabel", background="#ffffff", foreground=MUTED,
                    font=font(CAPTION_PX))

    return style
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `python -m pytest tests/test_branding.py -q`
Expected: PASS (11 tests)

- [ ] **Step 8: Commit**

```bash
git add assets/Contoso-logo.png report_downloader/branding tests/test_branding.py
git commit -m "feat(branding): assets and palette modules

Ports the Weekly Time Reports branding convention. assets.py resolves the
logo and icon from source or from sys._MEIPASS when frozen, in a fixed
candidate order and returning None when absent — a missing logo is cosmetic
and must not stop the app.

palette.py holds the only copy of the Contoso colours in this app, plus the
type and spacing scales, and applies them through ttk.Style. The base theme
is clam because Windows' native vista theme has the OS draw backgrounds and
ignores most configure() colour options.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 3: Generated application icon

**Files:**
- Create: `scripts/make_downloader_icon.py`
- Create: `assets/report_downloader.ico` (generated)
- Modify: `requirements.txt`
- Test: `tests/test_branding.py` (extend)

**Interfaces:**
- Consumes: `palette.BRAND`, `palette.BRAND_DEEP` from Task 2.
- Produces: `assets/report_downloader.ico`, found by `assets.icon_path()`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_branding.py`:

```python
def test_the_generated_icon_is_committed_and_found():
    """assets.icon_path() must find the real icon from source, not just
    tolerate its absence."""
    found = assets.icon_path()
    assert found is not None and found.name == assets.ICON_NAME


def test_the_icon_carries_every_size_windows_asks_for():
    """Windows picks a size per context — 16px in the title bar, 32px in the
    taskbar, 256px in Explorer. A single-size icon gets OS-scaled, which looks
    roughest at the small end where it is seen most."""
    from PIL import Image

    with Image.open(assets.icon_path()) as icon:
        sizes = {size for size in icon.info.get("sizes", ())}
    assert {(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)} <= sizes
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_branding.py -q -k icon`
Expected: FAIL — `icon_path()` returns `None`, so the assert fails and `Image.open(None)` never runs.

- [ ] **Step 3: Add Pillow as a build-time dependency**

In `requirements.txt`, append:

```
pillow>=10.0.0
```

Then `pip install -r requirements.txt`.

Pillow is imported by this script and by nothing the app runs, so it must not appear in `build.spec`'s `hiddenimports`.

- [ ] **Step 4: Write the generator**

Create `scripts/make_downloader_icon.py`:

```python
"""Generate assets/report_downloader.ico — the executable's icon.

A document sheet with a download arrow. Drawn rather than sourced: an icon is
generic, so generating one is fine, whereas Contoso's logo is theirs and is
never fabricated.

Multiple sizes in one .ico on purpose. Windows picks a size per context — 16px
in the title bar, 32px in the taskbar, 256px in Explorer's large-icon view —
and a single-size icon gets scaled by the OS, which looks visibly rough at the
small end where it is seen most.

Run: python scripts/make_downloader_icon.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "assets" / "report_downloader.ico"

# Drawn at 1024 and downsampled, so the small sizes come from a supersampled
# source rather than from redrawing thin strokes that would alias badly.
CANVAS = 1024
SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

# Contoso's palette, so the exe icon and the app header agree.
SHEET = (255, 255, 255, 255)
EDGE = (81, 99, 158, 255)          # #51639e  brand
ARROW = (63, 79, 130, 255)         # #3f4f82  brand deep
LINES = (163, 175, 206, 255)       # brand at 50% over white


def draw_icon(size: int = CANVAS) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # The sheet: a portrait page with a folded corner, inset enough that the
    # rounded rectangle's stroke is not clipped at the smallest sizes.
    pad = size * 0.14
    fold = size * 0.20
    edge_width = max(1, int(size * 0.035))
    right = size - pad
    bottom = size - pad * 0.72

    draw.polygon(
        [(pad, pad), (right - fold, pad), (right, pad + fold),
         (right, bottom), (pad, bottom)],
        fill=SHEET, outline=EDGE, width=edge_width,
    )
    # The fold itself, so the shape reads as paper rather than a plain box.
    draw.line([(right - fold, pad), (right - fold, pad + fold), (right, pad + fold)],
              fill=EDGE, width=edge_width)

    # Two text rules, hinting at a report without becoming noise at 16px.
    rule_width = max(1, int(size * 0.028))
    for offset in (0.40, 0.50):
        y = pad + (bottom - pad) * offset
        draw.line([(pad + size * 0.10, y), (right - size * 0.10, y)],
                  fill=LINES, width=rule_width)

    # The download arrow: the one element that must survive downsampling to
    # 16px, so it is heavy and centred low on the sheet.
    centre = size / 2
    shaft_top = pad + (bottom - pad) * 0.56
    shaft_bottom = bottom - (bottom - pad) * 0.22
    shaft_width = max(2, int(size * 0.075))
    draw.line([(centre, shaft_top), (centre, shaft_bottom)],
              fill=ARROW, width=shaft_width)
    head = size * 0.105
    draw.polygon(
        [(centre - head, shaft_bottom - head * 0.35),
         (centre + head, shaft_bottom - head * 0.35),
         (centre, shaft_bottom + head * 0.75)],
        fill=ARROW,
    )
    return image


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    master = draw_icon()
    master.save(TARGET, format="ICO", sizes=SIZES)
    print(f"wrote {TARGET} ({TARGET.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Generate the icon and look at it**

```bash
python scripts/make_downloader_icon.py
```

Open `assets/report_downloader.ico` and check the 16px rendering specifically — that is where a weak design falls apart. The arrow must still read as an arrow.

- [ ] **Step 6: Run the tests to verify they pass**

Run: `python -m pytest tests/test_branding.py -q`
Expected: PASS (13 tests)

- [ ] **Step 7: Commit**

```bash
git add scripts/make_downloader_icon.py assets/report_downloader.ico requirements.txt tests/test_branding.py
git commit -m "feat(branding): generated app icon

A document sheet with a download arrow, drawn at 1024 and downsampled to the
six sizes Windows picks between. Generated rather than sourced: an icon is
generic, so drawing one is fine — the Contoso logo is theirs and is never
fabricated.

Pillow is a build-time dependency of the generator only; the app imports it
nowhere, so it stays out of the bundle.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 4: Branded masthead

**Files:**
- Modify: `report_downloader/__init__.py`
- Modify: `report_downloader/gui.py` (`_build_ui`, `__init__`)
- Test: `tests/test_branding.py` (extend)

**Interfaces:**
- Consumes: `assets.logo_path()`, `palette.*`, `palette.font()` from Task 2.
- Produces: `report_downloader.__version__ = "2.2.0"`; `ReportDownloaderApp._build_masthead()`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_branding.py`:

```python
def test_the_version_is_defined_once_in_the_package():
    from report_downloader import __version__
    assert __version__ == "2.2.0"


def test_the_window_title_and_masthead_read_the_version_rather_than_hardcoding_it():
    """A version typed a second time is a version that drifts."""
    import inspect

    from report_downloader import gui

    source = inspect.getsource(gui)
    assert "__version__" in source
    assert "v2.1" not in source and "v2.2" not in source
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_branding.py -q -k version`
Expected: FAIL — `ImportError: cannot import name '__version__'`

- [ ] **Step 3: Define the version**

Replace the contents of `report_downloader/__init__.py` (currently empty) with:

```python
"""Contoso Report Downloader."""
from __future__ import annotations

__version__ = "2.2.0"
```

- [ ] **Step 4: Add the masthead to the GUI**

In `report_downloader/gui.py`, add to the imports:

```python
from report_downloader import __version__
from report_downloader.branding import assets, palette
```

Change the title in `__init__` from the hardcoded string:

```python
        root.title(f"Report Downloader v{__version__}")
```

Add this method to `ReportDownloaderApp`:

```python
    def _build_masthead(self) -> None:
        """A light header with the logo, product name and version.

        The ground is near-white, not BRAND. The logo's ink is dark navy;
        painting the medium-blue brand behind it is dark-on-medium and reads
        muddy. The brand colour goes to the 3px rule and the title instead,
        which keeps the branding while letting the logo read as designed.
        """
        bar = tk.Frame(self.root, bg=palette.HEADER_BG)
        bar.pack(fill="x", side="top")

        inner = tk.Frame(bar, bg=palette.HEADER_BG)
        inner.pack(fill="x", padx=palette.LOOSE, pady=palette.ROOMY)

        logo_file = assets.logo_path()
        if logo_file is not None:
            try:
                image = tk.PhotoImage(file=str(logo_file))
                factor = max(1, image.height() // palette.LOGO_HEIGHT)
                image = image.subsample(factor, factor)
                label = tk.Label(inner, image=image, bg=palette.HEADER_BG,
                                 borderwidth=0)
                # Tk garbage-collects an image with no live reference and
                # renders a blank box. The widget holds it.
                label.image = image
                label.pack(side="left", padx=(0, palette.ROOMY))
            except tk.TclError:
                pass          # an unreadable PNG is cosmetic, never fatal

        text = tk.Frame(inner, bg=palette.HEADER_BG)
        text.pack(side="left", anchor="w")
        tk.Label(text, text="Report Downloader", bg=palette.HEADER_BG,
                 fg=palette.BRAND_DEEP,
                 font=palette.font(palette.HEADING_PX, "bold")).pack(anchor="w")
        tk.Label(text, text=f"Version {__version__}", bg=palette.HEADER_BG,
                 fg=palette.MUTED,
                 font=palette.font(palette.CAPTION_PX)).pack(anchor="w")

        tk.Frame(self.root, bg=palette.BRAND, height=3).pack(fill="x", side="top")
```

Call it as the first statement of `_build_ui`, before `frm = ttk.Frame(self.root)`:

```python
    def _build_ui(self) -> None:
        self._build_masthead()
        pad = {"padx": palette.SNUG, "pady": palette.TIGHT}
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_branding.py -q`
Expected: PASS (15 tests)

- [ ] **Step 6: Look at the window**

```bash
python -m report_downloader.main
```

Check by eye: the logo is not a white box, the header rule is visible, and the title and subtitle are legible against `#f7f8fb`. Close the window.

- [ ] **Step 7: Commit**

```bash
git add report_downloader/__init__.py report_downloader/gui.py tests/test_branding.py
git commit -m "feat(gui): branded masthead

Logo, product name and version on a near-white ground with a 3px brand rule
beneath. The header is deliberately not brand-coloured: the logo's ink is
dark navy, and the medium-blue brand behind it reads muddy.

Version now lives once in report_downloader/__init__.py and the title reads
it from there.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 5: Branded startup splash

**Files:**
- Create: `report_downloader/splash.py`
- Modify: `report_downloader/gui.py` (`launch_gui`)
- Modify: `report_downloader/main.py`
- Test: `tests/test_splash.py`

**Interfaces:**
- Consumes: `assets.logo_path()`, `palette.*` from Task 2; `__version__` from Task 4.
- Produces:
  - `splash.WIDTH: int`, `splash.HEIGHT: int`, `splash.LOGO_HEIGHT: int`
  - `splash.build_splash(root: tk.Tk) -> tk.Toplevel`
  - `splash.show_status(splash: tk.Toplevel | None, message: str) -> None`
  - `splash.startup_splash(root, enabled: bool = True)` — a context manager

- [ ] **Step 1: Write the failing tests**

Create `tests/test_splash.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_splash.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'report_downloader.splash'`

- [ ] **Step 3: Implement the splash**

Create `report_downloader/splash.py`:

```python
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
    window.configure(bg="#ffffff")

    x = (window.winfo_screenwidth() - WIDTH) // 2
    y = (window.winfo_screenheight() - HEIGHT) // 2
    window.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")

    tk.Frame(window, bg=palette.BRAND, width=RULE_WIDTH).pack(side="left", fill="y")

    body = tk.Frame(window, bg="#ffffff")
    body.pack(side="left", fill="both", expand=True, padx=palette.LOOSE * 2,
              pady=palette.LOOSE)

    logo_file = assets.logo_path()
    if logo_file is not None:
        try:
            image = tk.PhotoImage(file=str(logo_file))
            factor = max(1, image.height() // LOGO_HEIGHT)
            image = image.subsample(factor, factor)
            label = tk.Label(body, image=image, bg="#ffffff", borderwidth=0)
            label.image = image      # Tk drops un-referenced images
            label.pack(anchor="w", pady=(0, palette.ROOMY))
        except tk.TclError:
            pass                     # an unreadable PNG is cosmetic

    tk.Label(body, text="Report Downloader", bg="#ffffff", fg=palette.BRAND_DEEP,
             font=palette.font(palette.TITLE_PX, "bold")).pack(anchor="w")
    tk.Label(body, text=f"Version {__version__}", bg="#ffffff", fg=palette.MUTED,
             font=palette.font(palette.MICRO_PX)).pack(anchor="w")

    window.status_var = tk.StringVar(value="Starting…")
    tk.Label(body, textvariable=window.status_var, bg="#ffffff", fg=palette.MUTED,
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
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_splash.py -q`
Expected: PASS (5 tests)

- [ ] **Step 5: Wire the splash, theme and icon into launch**

In `report_downloader/gui.py`, replace `launch_gui()`:

```python
def launch_gui() -> None:
    from report_downloader.splash import show_status, startup_splash

    root = tk.Tk()
    # Hidden until the window is built, or an empty grey root frame sits
    # behind the splash for as long as startup takes.
    root.withdraw()
    palette.apply_theme(root)

    icon_file = assets.icon_path()
    if icon_file is not None:
        try:
            root.iconbitmap(str(icon_file))
        except tk.TclError:
            pass          # a missing window icon is cosmetic

    # The splash is closed by the context manager on the way out, including
    # when building the window raises — otherwise a startup failure leaves a
    # branded rectangle on screen with no window and no error behind it.
    with startup_splash(root) as splash:
        show_status(splash, "Loading client roster…")
        ReportDownloaderApp(root)
        show_status(splash, "Ready")

    root.deiconify()
    root.mainloop()
```

- [ ] **Step 6: Run the whole suite**

Run: `python -m pytest -q`
Expected: PASS — no regressions.

- [ ] **Step 7: Watch it start**

```bash
python -m report_downloader.main
```

The splash appears centred, the status line reads "Loading client roster…" then "Ready", the splash disappears and the window takes its place with the icon in the title bar. Close the window.

- [ ] **Step 8: Commit**

```bash
git add report_downloader/splash.py report_downloader/gui.py tests/test_splash.py
git commit -m "feat(gui): branded startup splash

A borderless Toplevel with the brand rule down the left edge, logo, product
name, version and a status line, shown while the window is built.

startup_splash() is a context manager because the splash must never outlive a
failed startup: a splash left up after the window's __init__ raises leaves a
branded rectangle with no window behind it and no error visible. Tested both
ways.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 6: The client roster store

**Files:**
- Create: `report_downloader/roster.py`
- Test: `tests/test_roster.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `roster.ClientEntry(name: str, included: bool = True)` — a mutable dataclass
  - `roster.roster_path() -> Path`
  - `roster.seed_roster() -> list[ClientEntry]`
  - `roster.load_roster(path: Path | None = None) -> list[ClientEntry]`
  - `roster.save_roster(entries: Sequence[ClientEntry], path: Path | None = None) -> Path`
  - `roster.add_client(entries, name) -> list[ClientEntry]`
  - `roster.rename_client(entries, old, new) -> list[ClientEntry]`
  - `roster.remove_client(entries, name) -> list[ClientEntry]`
  - `roster.RosterFileUnreadable(Exception)`, `roster.RosterError(ValueError)`

The three edit helpers are pure — they take a list and return a new one — so the dialog in Task 8 has no validation logic of its own and every rule here is testable without a display.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_roster.py`:

```python
"""The client roster: seed, persistence, and the edit rules."""
from __future__ import annotations

import json

import pytest

from report_downloader import roster
from report_downloader.roster import (
    ClientEntry,
    RosterError,
    RosterFileUnreadable,
    add_client,
    load_roster,
    remove_client,
    rename_client,
    save_roster,
    seed_roster,
)


def test_the_seed_holds_the_thirty_two_clients_from_the_previous_runs():
    entries = seed_roster()
    assert len(entries) == 32
    names = [e.name for e in entries]
    # June ran Southridge Financial and not Wingtip Toys; July ran Wingtip Toys and not Southridge.
    # Both are seeded so neither is lost.
    assert "Southridge Financial" in names
    assert "Wingtip Toys" in names


def test_every_seeded_client_starts_included():
    assert all(e.included for e in seed_roster())


def test_the_seed_is_sorted_case_insensitively():
    """So Coho Winery and CPL sit together rather than being split apart by
    ASCII case ordering."""
    names = [e.name for e in seed_roster()]
    assert names == sorted(names, key=str.lower)


def test_save_then_load_round_trips_names_and_flags(tmp_path):
    path = tmp_path / "clients.json"
    entries = [ClientEntry("Acme", True), ClientEntry("Beta", False)]
    save_roster(entries, path)
    assert load_roster(path) == entries


def test_a_missing_file_falls_back_to_the_seed(tmp_path):
    assert load_roster(tmp_path / "absent.json") == seed_roster()


def test_a_corrupt_file_raises_rather_than_reseeding(tmp_path):
    """Load-bearing, not pedantic. Every roster edit saves, so returning the
    seed for a corrupt file means the next save silently overwrites it and the
    user's curation is gone unrecoverably."""
    path = tmp_path / "clients.json"
    path.write_text("{not json,", encoding="utf-8")

    with pytest.raises(RosterFileUnreadable) as excinfo:
        load_roster(path)
    assert str(path) in str(excinfo.value)


def test_save_creates_the_parent_directory(tmp_path):
    path = tmp_path / "nested" / "deeper" / "clients.json"
    save_roster([ClientEntry("Acme")], path)
    assert json.loads(path.read_text(encoding="utf-8"))["clients"][0]["name"] == "Acme"


def test_the_roster_lives_beside_the_config():
    """Separate files, so a corrupt roster cannot take the saved credentials
    down with it."""
    from report_downloader.config import default_config_path

    assert roster.roster_path().parent == default_config_path().parent
    assert roster.roster_path().name == "clients.json"


# --- edit rules -------------------------------------------------------------

def test_add_client_appends_and_keeps_the_sort():
    entries = [ClientEntry("Acme"), ClientEntry("Zulu")]
    assert [e.name for e in add_client(entries, "Meridian")] == ["Acme", "Meridian", "Zulu"]


def test_add_client_leaves_the_original_list_untouched():
    entries = [ClientEntry("Acme")]
    add_client(entries, "Beta")
    assert [e.name for e in entries] == ["Acme"]


def test_a_new_client_starts_included():
    assert add_client([], "Acme")[0].included is True


@pytest.mark.parametrize("bad", ["", "   ", "\t"])
def test_add_client_rejects_an_empty_name(bad):
    with pytest.raises(RosterError, match="name"):
        add_client([], bad)


def test_add_client_rejects_a_case_insensitive_duplicate():
    with pytest.raises(RosterError, match="already"):
        add_client([ClientEntry("Acme")], "ACME")


def test_add_client_trims_surrounding_whitespace():
    assert add_client([], "  Acme  ")[0].name == "Acme"


def test_rename_client_replaces_the_name_and_keeps_the_flag():
    entries = [ClientEntry("WWI", included=False)]
    renamed = rename_client(entries, "WWI", "WWI Canada")
    assert renamed[0].name == "WWI Canada"
    assert renamed[0].included is False


def test_rename_client_rejects_a_duplicate_of_another_entry():
    entries = [ClientEntry("Acme"), ClientEntry("Beta")]
    with pytest.raises(RosterError, match="already"):
        rename_client(entries, "Acme", "beta")


def test_rename_client_allows_a_pure_case_change_of_itself():
    """Renaming Acme to ACME is not a duplicate — it is the same entry."""
    assert rename_client([ClientEntry("Acme")], "Acme", "ACME")[0].name == "ACME"


def test_rename_client_rejects_an_unknown_name():
    with pytest.raises(RosterError, match="not in the roster"):
        rename_client([ClientEntry("Acme")], "Nobody", "Somebody")


def test_remove_client_drops_the_entry():
    entries = [ClientEntry("Acme"), ClientEntry("Beta")]
    assert [e.name for e in remove_client(entries, "Acme")] == ["Beta"]


def test_remove_client_rejects_an_unknown_name():
    with pytest.raises(RosterError, match="not in the roster"):
        remove_client([ClientEntry("Acme")], "Nobody")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_roster.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'report_downloader.roster'`

- [ ] **Step 3: Implement the roster**

Create `report_downloader/roster.py`:

```python
"""The client roster: the list of clients, and which of them a run covers.

Stored beside config.json rather than inside it. The two have different
lifetimes — credentials and folders change rarely, the roster is edited from a
dedicated dialog — and keeping them apart means a corrupt roster cannot take
the saved credentials down with it.

`included` is one concept, not two: the checkbox beside a client in the main
window IS this flag, and ticking it saves. There is no separate "last
selection" field, because two pieces of state that mean the same thing drift
apart, and then what the user sees on reopening is not what they last chose.
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from report_downloader.config import default_config_path


@dataclass
class ClientEntry:
    name: str
    included: bool = True


class RosterFileUnreadable(Exception):
    """The roster file exists but could not be parsed."""


class RosterError(ValueError):
    """An edit the roster refuses — an empty name, or a duplicate."""


# The union of the June 2026 and July 2026 runs, read from the PDF filenames in
# the user's own output folders. June ran Southridge Financial and not Wingtip Toys; July
# ran Wingtip Toys and not Southridge Financial. Both are seeded, so neither is lost and
# whichever is not billing this month is simply unticked.
SEED_CLIENTS: tuple[str, ...] = (
    "Fabrikam", "Northwind", "Adventure Works", "Bellows", "Tailspin Toys", "Proseware",
    "Coho Winery", "Fourth Coffee", "Lucerne Publishing", "CPL", "Trey Research", "Blue Yonder Airlines",
    "Humongous Insurance", "Wingtip Toys", "Consolidated Messenger Ltd", "Relecloud",
    "Southridge Financial", "VanArsdel", "Munson USA", "WWI", "Nod Publishers", "Lamna Healthcare",
    "Fincher Architects", "Tasmanian Traders", "Alpine Ski House", "Cronus", "Northridge", "Adatum Bank", "Margie's Travel",
    "Woodgrove Bank", "Woodgrove Bank USA", "Tailwind First",
)


def roster_path() -> Path:
    return default_config_path().parent / "clients.json"


def seed_roster() -> list[ClientEntry]:
    """The roster used when no file exists yet."""
    return [ClientEntry(name) for name in _sorted_names(SEED_CLIENTS)]


def load_roster(path: Path | None = None) -> list[ClientEntry]:
    """Load the roster. Falls back to the seed only when the file is ABSENT.

    An existing-but-unparseable file **raises**, and that distinction is
    load-bearing rather than pedantic. Every edit in the dialog saves, so
    returning the seed for a corrupt file would mean the next save silently
    overwrote it: every client added since, every one unticked, replaced by the
    32-entry seed, unrecoverably, from a single stray comma.
    """
    target = Path(path) if path else roster_path()
    if not target.exists():
        return seed_roster()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RosterFileUnreadable(
            f"{target} exists but could not be read: {type(exc).__name__}: {exc}. "
            f"Refusing to continue, because the next save would overwrite it and "
            f"the edits in it cannot be recovered. Fix or move the file."
        ) from exc
    return [
        ClientEntry(name=e["name"], included=bool(e.get("included", True)))
        for e in data.get("clients", [])
    ]


def save_roster(entries: Sequence[ClientEntry], path: Path | None = None) -> Path:
    target = Path(path) if path else roster_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"clients": [{"name": e.name, "included": e.included} for e in entries]}
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return target


def add_client(entries: Sequence[ClientEntry], name: str) -> list[ClientEntry]:
    """Return a new list with `name` added, sorted. Raises RosterError."""
    cleaned = _clean(name)
    _reject_duplicate(entries, cleaned)
    return _sorted(list(entries) + [ClientEntry(cleaned)])


def rename_client(entries: Sequence[ClientEntry], old: str,
                  new: str) -> list[ClientEntry]:
    """Return a new list with `old` renamed to `new`, keeping its included
    flag. Raises RosterError."""
    cleaned = _clean(new)
    index = _index_of(entries, old)
    # A pure case change of the entry itself is not a duplicate.
    _reject_duplicate(entries, cleaned, ignoring=index)
    out = [ClientEntry(e.name, e.included) for e in entries]
    out[index] = ClientEntry(cleaned, out[index].included)
    return _sorted(out)


def remove_client(entries: Sequence[ClientEntry], name: str) -> list[ClientEntry]:
    """Return a new list without `name`. Raises RosterError."""
    index = _index_of(entries, name)
    out = [ClientEntry(e.name, e.included) for e in entries]
    del out[index]
    return out


def _clean(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise RosterError("Enter a client name.")
    return cleaned


def _index_of(entries: Sequence[ClientEntry], name: str) -> int:
    for i, entry in enumerate(entries):
        if entry.name == name:
            return i
    raise RosterError(f"{name!r} is not in the roster.")


def _reject_duplicate(entries: Sequence[ClientEntry], name: str,
                      *, ignoring: int | None = None) -> None:
    for i, entry in enumerate(entries):
        if i != ignoring and entry.name.casefold() == name.casefold():
            raise RosterError(f"{entry.name!r} is already in the roster.")


def _sorted(entries: list[ClientEntry]) -> list[ClientEntry]:
    return sorted(entries, key=lambda e: e.name.casefold())


def _sorted_names(names: Sequence[str]) -> list[str]:
    return sorted(names, key=str.casefold)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_roster.py -q`
Expected: PASS (22 tests)

- [ ] **Step 5: Commit**

```bash
git add report_downloader/roster.py tests/test_roster.py
git commit -m "feat(roster): ClientEntry store with seed, load, save and edit rules

Seeded with the 32 clients from the June and July 2026 runs, read off the PDF
filenames in the user's output folders — June ran Southridge Financial and not
Wingtip Toys, July the reverse, so both are seeded and neither is lost.

A missing file seeds; a corrupt one raises. That distinction is load-bearing:
every edit saves, so reseeding on corruption would mean the next save silently
destroyed the user's curation.

add/rename/remove are pure functions returning new lists, so the dialog that
calls them carries no validation of its own and every rule is testable without
a display.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 7: The client checklist replaces the text field

**Files:**
- Create: `report_downloader/client_list.py`
- Modify: `report_downloader/validators.py`
- Modify: `report_downloader/gui.py`
- Test: `tests/test_validators.py` (modify), `tests/test_client_list.py` (create)

**Interfaces:**
- Consumes: `roster.ClientEntry`, `roster.load_roster`, `roster.save_roster` from Task 6; `palette.*` from Task 2.
- Produces:
  - `client_list.ClientChecklist(master, *, on_manage: Callable[[], None], rows: int = 8)`
  - `ClientChecklist.selected_names() -> list[str]`
  - `ClientChecklist.reload() -> None`
  - `ClientChecklist.entries -> list[ClientEntry]`
  - `validators.validate_clients(names: Sequence[str]) -> list[str]`
  - `validators.validate_inputs(..., clients: Sequence[str], ...)` — `clients_raw` is gone

- [ ] **Step 1: Write the failing validator test**

In `tests/test_validators.py`, delete the three `parse_clients` tests (`test_parse_clients_splits_and_trims`, `test_parse_clients_drops_empty_entries`, `test_parse_clients_rejects_all_empty`) and the `parse_clients` import. Add:

```python
def test_validate_clients_returns_the_ticked_names():
    assert validate_clients(["Acme", "Beta"]) == ["Acme", "Beta"]


def test_validate_clients_rejects_an_empty_selection():
    with pytest.raises(ValidationError) as excinfo:
        validate_clients([])
    assert excinfo.value.field == "clients"
```

Import `validate_clients` instead of `parse_clients`. Then replace every `clients_raw=` keyword in the file: `clients_raw="Acme, Beta"` becomes `clients=["Acme", "Beta"]`, and `clients_raw="Acme"` becomes `clients=["Acme"]` (8 call sites).

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_validators.py -q`
Expected: FAIL — `ImportError: cannot import name 'validate_clients'`

- [ ] **Step 3: Update the validators**

In `report_downloader/validators.py`, replace `parse_clients` with:

```python
def validate_clients(names: Sequence[str]) -> List[str]:
    """At least one client must be ticked.

    The GUI supplies a list from the checklist rather than a comma-separated
    string, so there is nothing left to parse — only the at-least-one rule.
    """
    chosen = [n.strip() for n in names if n.strip()]
    if not chosen:
        raise ValidationError("clients", "Tick at least one client")
    return chosen
```

Add `from collections.abc import Sequence` to the imports. In `validate_inputs`, change the parameter `clients_raw: str` to `clients: Sequence[str]` and the call `clients = parse_clients(clients_raw)` to `chosen = validate_clients(clients)`, returning `chosen`.

- [ ] **Step 4: Run the validator tests to verify they pass**

Run: `python -m pytest tests/test_validators.py -q`
Expected: PASS (23 tests)

- [ ] **Step 5: Write the failing checklist test**

Create `tests/test_client_list.py`:

```python
"""The client checklist: selection is the roster's `included` flag, saved."""
from __future__ import annotations

import tkinter as tk

import pytest

from report_downloader import roster
from report_downloader.client_list import ClientChecklist
from report_downloader.roster import ClientEntry, load_roster


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    window.withdraw()
    yield window
    window.destroy()


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Point the roster at a temp file so tests never touch the real one."""
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    return path


def test_the_checklist_lists_every_roster_client(root, store):
    roster.save_roster([ClientEntry("Acme"), ClientEntry("Beta")], store)
    widget = ClientChecklist(root, on_manage=lambda: None)
    assert [e.name for e in widget.entries] == ["Acme", "Beta"]


def test_selected_names_returns_only_the_ticked_clients(root, store):
    roster.save_roster([ClientEntry("Acme", True), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)
    assert widget.selected_names() == ["Acme"]


def test_toggling_a_client_saves_immediately(root, store):
    """What the user last ticked is what they see on reopening — that is the
    whole point of `included` being one concept rather than two."""
    roster.save_roster([ClientEntry("Acme", True)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    widget.set_all(False)

    assert load_roster(store)[0].included is False


def test_select_all_ticks_every_client(root, store):
    roster.save_roster([ClientEntry("Acme", False), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    widget.set_all(True)

    assert widget.selected_names() == ["Acme", "Beta"]


def test_the_count_reports_selected_out_of_total(root, store):
    roster.save_roster([ClientEntry("Acme", True), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)
    assert widget.count_var.get() == "1 of 2 selected"


def test_reload_picks_up_a_roster_changed_underneath_it(root, store):
    roster.save_roster([ClientEntry("Acme")], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    roster.save_roster([ClientEntry("Acme"), ClientEntry("Zulu")], store)
    widget.reload()

    assert [e.name for e in widget.entries] == ["Acme", "Zulu"]


def test_manage_button_invokes_the_callback(root, store):
    roster.save_roster([ClientEntry("Acme")], store)
    calls = []
    widget = ClientChecklist(root, on_manage=lambda: calls.append(1))

    widget.manage_button.invoke()

    assert calls == [1]
```

- [ ] **Step 6: Run the tests to verify they fail**

Run: `python -m pytest tests/test_client_list.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'report_downloader.client_list'`

- [ ] **Step 7: Implement the checklist**

Create `report_downloader/client_list.py`:

```python
"""The main window's client checklist — the roster, rendered as checkboxes.

Replaces the comma-separated text field. Ticking a client writes the roster
immediately, because the tick IS the roster's `included` flag: what the user
last chose is what they see the next time they open the app, with no second
piece of state to drift out of sync.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from report_downloader import roster
from report_downloader.branding import palette

ROW_HEIGHT = 24          # px per checkbox row, for sizing the scroll canvas


class ClientChecklist(ttk.LabelFrame):
    def __init__(self, master: tk.Misc, *, on_manage: Callable[[], None],
                 rows: int = 8) -> None:
        super().__init__(master, text="Clients")
        self._on_manage = on_manage
        self._entries: list[roster.ClientEntry] = []
        self._vars: list[tk.BooleanVar] = []

        self.count_var = tk.StringVar(value="")

        # A Canvas is the only way to scroll a column of Tk widgets: the inner
        # frame is a canvas window whose scrollregion tracks its size.
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=palette.SNUG, pady=palette.TIGHT)

        self._canvas = tk.Canvas(body, height=rows * ROW_HEIGHT,
                                 highlightthickness=0, bg="#ffffff")
        scroll = ttk.Scrollbar(body, orient="vertical",
                               command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=scroll.set)
        self._canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self._rows = ttk.Frame(self._canvas)
        self._window = self._canvas.create_window((0, 0), window=self._rows,
                                                  anchor="nw")
        self._rows.bind("<Configure>", self._on_rows_resized)
        self._canvas.bind("<Configure>", self._on_canvas_resized)

        controls = ttk.Frame(self)
        controls.pack(fill="x", padx=palette.SNUG, pady=(0, palette.SNUG))
        ttk.Button(controls, text="Select all",
                   command=lambda: self.set_all(True)).pack(side="left")
        ttk.Button(controls, text="Select none",
                   command=lambda: self.set_all(False)).pack(side="left",
                                                             padx=(palette.SNUG, 0))
        self.manage_button = ttk.Button(controls, text="Manage clients…",
                                        command=self._on_manage)
        self.manage_button.pack(side="left", padx=(palette.ROOMY, 0))
        ttk.Label(controls, textvariable=self.count_var,
                  style="Muted.TLabel").pack(side="right")

        self.reload()

    # --- public surface ----------------------------------------------------

    @property
    def entries(self) -> list[roster.ClientEntry]:
        return self._entries

    def selected_names(self) -> list[str]:
        return [e.name for e in self._entries if e.included]

    def reload(self) -> None:
        """Re-read the roster from disk and rebuild the rows."""
        self._entries = roster.load_roster()
        self._rebuild()

    def set_all(self, included: bool) -> None:
        for var in self._vars:
            var.set(included)
        self._sync_and_save()

    # --- internals ---------------------------------------------------------

    def _rebuild(self) -> None:
        for child in self._rows.winfo_children():
            child.destroy()
        self._vars = []
        for entry in self._entries:
            var = tk.BooleanVar(value=entry.included)
            var.trace_add("write", lambda *_: self._sync_and_save())
            ttk.Checkbutton(self._rows, text=entry.name, variable=var).pack(
                anchor="w", pady=1)
            self._vars.append(var)
        self._update_count()

    def _sync_and_save(self) -> None:
        for entry, var in zip(self._entries, self._vars):
            entry.included = bool(var.get())
        roster.save_roster(self._entries)
        self._update_count()

    def _update_count(self) -> None:
        self.count_var.set(
            f"{len(self.selected_names())} of {len(self._entries)} selected")

    def _on_rows_resized(self, _event: tk.Event) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_resized(self, event: tk.Event) -> None:
        # Without this the inner frame keeps its requested width and the
        # checkboxes sit in a narrow column on the left of a wide canvas.
        self._canvas.itemconfigure(self._window, width=event.width)
```

- [ ] **Step 8: Run the tests to verify they pass**

Run: `python -m pytest tests/test_client_list.py -q`
Expected: PASS (7 tests)

- [ ] **Step 9: Swap the text field for the checklist in the GUI**

In `report_downloader/gui.py`:

Add the import:

```python
from report_downloader.client_list import ClientChecklist
```

In `_build_ui`, delete the three blocks that build the `Clients` label, the `self.clients_var` entry, and the "(comma-separated — one PDF per client per selected report)" hint. Replace them with:

```python
        self.client_list = ClientChecklist(frm, on_manage=self._on_manage_clients)
        self.client_list.grid(row=row, column=0, columnspan=3, sticky="nsew", **pad)
        row += 1
```

In `_on_start`, change the validation call to pass the ticked names:

```python
            clients = validate_inputs(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                clients=self.client_list.selected_names(),
                ...
```

Update the `validate_inputs` import line to bring in the renamed helper:

```python
from report_downloader.validators import ValidationError, parse_reports, validate_inputs
```

(unchanged — `validate_clients` is called by `validate_inputs`, not by the GUI.)

Add the placeholder handler, which Task 8 fills in:

```python
    def _on_manage_clients(self) -> None:
        from report_downloader.roster_dialog import RosterDialog

        RosterDialog(self.root)
        self.client_list.reload()
```

- [ ] **Step 10: Run the whole suite**

Run: `python -m pytest -q`
Expected: PASS. `test_client_list.py` and `test_validators.py` are green; nothing else regressed.

- [ ] **Step 11: Commit**

```bash
git add report_downloader/client_list.py report_downloader/gui.py report_downloader/validators.py tests/test_client_list.py tests/test_validators.py
git commit -m "feat(gui): client checklist replaces the clients text field

A scrollable checkbox list over the roster, with Select all / Select none and
a live count, so a 32-client month is ticked rather than typed.

The tick IS the roster's included flag and saves on change — what the user
last chose is what they see on reopening, with no second piece of state to
drift out of sync.

validators.parse_clients() becomes validate_clients(): there is no longer a
comma-separated string to split, only the at-least-one rule.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 8: The Manage clients dialog

**Files:**
- Create: `report_downloader/roster_dialog.py`
- Test: `tests/test_roster_dialog.py`

**Interfaces:**
- Consumes: `roster.add_client/rename_client/remove_client/load_roster/save_roster`, `roster.RosterError` from Task 6; `palette.*` from Task 2.
- Produces: `roster_dialog.RosterDialog(master, *, confirm=..., prompt=...)` with `entries`, `status_var`, `dirty`, and the methods `do_add`, `do_rename`, `do_remove`, `do_save`, `do_close`.

`confirm` and `prompt` are injected callables defaulting to `tkinter.messagebox.askyesno` and `tkinter.simpledialog.askstring`. **This is the seam that makes the dialog testable** — no test may open a real modal, because a modal in a test suite hangs the run with nothing to click.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_roster_dialog.py`:

```python
"""The Manage clients dialog: confirmations, and the destructive-action gate."""
from __future__ import annotations

import tkinter as tk

import pytest

from report_downloader import roster
from report_downloader.roster import ClientEntry, load_roster
from report_downloader.roster_dialog import RosterDialog


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    window.withdraw()
    yield window
    window.destroy()


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    roster.save_roster([ClientEntry("Acme"), ClientEntry("Beta")], path)
    return path


def dialog(root, *, answers=(), confirms=()):
    """A dialog with the modal seams stubbed. Never opens a real modal —
    one in a test suite hangs the run with nothing to click."""
    replies = list(answers)
    yeses = list(confirms)
    return RosterDialog(
        root,
        prompt=lambda *a, **k: replies.pop(0) if replies else None,
        confirm=lambda *a, **k: yeses.pop(0) if yeses else False,
    )


def test_add_appends_the_client_and_confirms(root, store):
    d = dialog(root, answers=["Meridian"])

    d.do_add()

    assert [e.name for e in d.entries] == ["Acme", "Beta", "Meridian"]
    assert d.status_var.get() == '✓ Added "Meridian"'


def test_add_rejects_a_duplicate_with_an_inline_error(root, store):
    d = dialog(root, answers=["ACME"])

    d.do_add()

    assert "already" in d.status_var.get()
    assert d.status_label.cget("style") == "Error.TLabel"
    assert len(d.entries) == 2


def test_add_cancelled_changes_nothing(root, store):
    d = dialog(root, answers=[None])

    d.do_add()

    assert len(d.entries) == 2
    assert d.status_var.get() == ""


def test_rename_reports_both_names(root, store):
    d = dialog(root, answers=["Acme Global"])
    d.select("Acme")

    d.do_rename()

    assert d.status_var.get() == '✓ Renamed "Acme" → "Acme Global"'


def test_remove_asks_first_and_does_nothing_when_declined(root, store):
    """Remove destroys data that exists nowhere else, so it gets a real
    modal rather than the inline confirmation the other actions use."""
    d = dialog(root, confirms=[False])
    d.select("Acme")

    d.do_remove()

    assert [e.name for e in d.entries] == ["Acme", "Beta"]


def test_remove_drops_the_client_once_confirmed(root, store):
    d = dialog(root, confirms=[True])
    d.select("Acme")

    d.do_remove()

    assert [e.name for e in d.entries] == ["Beta"]
    assert d.status_var.get() == '✓ Removed "Acme"'


def test_an_action_with_nothing_selected_says_so(root, store):
    d = dialog(root)

    d.do_rename()

    assert "Select a client" in d.status_var.get()


def test_save_writes_the_roster_and_confirms_the_count(root, store):
    d = dialog(root, answers=["Meridian"])
    d.do_add()

    d.do_save()

    assert [e.name for e in load_roster(store)] == ["Acme", "Beta", "Meridian"]
    assert d.status_var.get() == "✓ Saved — 3 clients"
    assert d.status_label.cget("style") == "Ok.TLabel"


def test_edits_are_not_written_until_save(root, store):
    d = dialog(root, answers=["Meridian"])

    d.do_add()

    assert [e.name for e in load_roster(store)] == ["Acme", "Beta"]


def test_a_stale_confirmation_never_sits_beneath_unsaved_edits(root, store):
    """The ✓ Saved line must not still be showing after a later edit."""
    d = dialog(root, answers=["Meridian"])
    d.do_save()
    assert d.status_var.get().startswith("✓ Saved")

    d.do_add()

    assert not d.status_var.get().startswith("✓ Saved")


def test_closing_with_unsaved_edits_asks_before_discarding(root, store):
    d = dialog(root, answers=["Meridian"], confirms=[False])
    d.do_add()

    d.do_close()

    assert d.winfo_exists()          # declined, so the dialog stays open


def test_closing_with_no_edits_just_closes(root, store):
    d = dialog(root)

    d.do_close()

    assert not d.winfo_exists()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_roster_dialog.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'report_downloader.roster_dialog'`

- [ ] **Step 3: Implement the dialog**

Create `report_downloader/roster_dialog.py`:

```python
"""The Manage clients dialog — add, rename and remove, with confirmations.

Two kinds of confirmation, deliberately:

* Add, rename and save confirm INLINE, in a status line under the list. This
  dialog exists for bulk editing, and a modal popped for every add would be
  tiresome enough that the user stops reading it.
* Remove asks in a REAL modal first, because it destroys a name that exists
  nowhere else, and an inline "are you sure" is not a gate.

`confirm` and `prompt` are injected so the tests can drive the dialog without
opening a modal — a modal in a test suite hangs the run with nothing to click.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, simpledialog, ttk

from report_downloader import roster
from report_downloader.branding import palette


class RosterDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, *,
                 confirm: Callable[..., bool] | None = None,
                 prompt: Callable[..., str | None] | None = None) -> None:
        super().__init__(master)
        self.title("Manage clients")
        self.transient(master)
        self.resizable(False, True)

        self._confirm = confirm or messagebox.askyesno
        self._prompt = prompt or simpledialog.askstring
        self.entries: list[roster.ClientEntry] = roster.load_roster()
        self.dirty = False

        self.status_var = tk.StringVar(value="")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=palette.LOOSE, pady=palette.ROOMY)

        self.listbox = tk.Listbox(body, height=14, width=34, exportselection=False,
                                  activestyle="none", borderwidth=1,
                                  highlightthickness=1,
                                  highlightcolor=palette.BRAND,
                                  selectbackground=palette.SURFACE,
                                  selectforeground="#1a1a1a")
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")

        buttons = ttk.Frame(body)
        buttons.pack(side="left", fill="y", padx=(palette.ROOMY, 0))
        for text, command in (("Add…", self.do_add),
                              ("Rename…", self.do_rename),
                              ("Remove", self.do_remove)):
            ttk.Button(buttons, text=text, command=command, width=12).pack(
                anchor="n", pady=(0, palette.SNUG))
        ttk.Separator(buttons, orient="horizontal").pack(fill="x",
                                                         pady=palette.SNUG)
        ttk.Button(buttons, text="Save", command=self.do_save, width=12).pack(
            anchor="n", pady=(0, palette.SNUG))
        ttk.Button(buttons, text="Close", command=self.do_close, width=12).pack(
            anchor="n")

        self.status_label = ttk.Label(self, textvariable=self.status_var,
                                      style="Ok.TLabel")
        self.status_label.pack(fill="x", padx=palette.LOOSE,
                               pady=(0, palette.ROOMY))

        self.protocol("WM_DELETE_WINDOW", self.do_close)
        self._refresh()

    # --- actions -----------------------------------------------------------

    def do_add(self) -> None:
        name = self._prompt("Add client", "Client name:", parent=self)
        if name is None:
            self._clear_status()
            return
        try:
            self.entries = roster.add_client(self.entries, name)
        except roster.RosterError as exc:
            self._error(str(exc))
            return
        self._changed(f'✓ Added "{name.strip()}"')

    def do_rename(self) -> None:
        current = self.selected_name()
        if current is None:
            self._error("Select a client to rename.")
            return
        new = self._prompt("Rename client", "New name:", initialvalue=current,
                           parent=self)
        if new is None:
            self._clear_status()
            return
        try:
            self.entries = roster.rename_client(self.entries, current, new)
        except roster.RosterError as exc:
            self._error(str(exc))
            return
        self._changed(f'✓ Renamed "{current}" → "{new.strip()}"')

    def do_remove(self) -> None:
        current = self.selected_name()
        if current is None:
            self._error("Select a client to remove.")
            return
        # A real modal, unlike the other actions: this destroys a name that
        # exists nowhere else.
        if not self._confirm("Remove client",
                             f'Remove "{current}" from the roster?', parent=self):
            self._clear_status()
            return
        self.entries = roster.remove_client(self.entries, current)
        self._changed(f'✓ Removed "{current}"')

    def do_save(self) -> None:
        roster.save_roster(self.entries)
        self.dirty = False
        self._ok(f"✓ Saved — {len(self.entries)} clients")

    def do_close(self) -> None:
        if self.dirty and not self._confirm(
                "Discard changes",
                "You have unsaved changes. Discard them?", parent=self):
            return
        self.destroy()

    # --- selection ---------------------------------------------------------

    def selected_name(self) -> str | None:
        selection = self.listbox.curselection()
        return self.entries[selection[0]].name if selection else None

    def select(self, name: str) -> None:
        """Select by name — the handle the tests and keyboard users need."""
        for index, entry in enumerate(self.entries):
            if entry.name == name:
                self.listbox.selection_clear(0, "end")
                self.listbox.selection_set(index)
                return

    # --- internals ---------------------------------------------------------

    def _refresh(self) -> None:
        remembered = self.selected_name()
        self.listbox.delete(0, "end")
        for entry in self.entries:
            self.listbox.insert("end", entry.name)
        if remembered is not None:
            self.select(remembered)

    def _changed(self, message: str) -> None:
        self.dirty = True
        self._refresh()
        self._ok(message)

    def _ok(self, message: str) -> None:
        self.status_label.configure(style="Ok.TLabel")
        self.status_var.set(message)

    def _error(self, message: str) -> None:
        self.status_label.configure(style="Error.TLabel")
        self.status_var.set(message)

    def _clear_status(self) -> None:
        """A stale '✓ Saved' must never sit beneath edits that are not saved."""
        self.status_var.set("")
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_roster_dialog.py -q`
Expected: PASS (12 tests)

- [ ] **Step 5: Make the main window wait for the dialog**

In `report_downloader/gui.py`, update `_on_manage_clients` so the checklist reloads only after the dialog closes:

```python
    def _on_manage_clients(self) -> None:
        from report_downloader.roster_dialog import RosterDialog

        dialog = RosterDialog(self.root)
        dialog.grab_set()
        self.root.wait_window(dialog)
        self.client_list.reload()
```

- [ ] **Step 6: Run the whole suite**

Run: `python -m pytest -q`
Expected: PASS.

- [ ] **Step 7: Exercise the dialog by hand**

```bash
python -m report_downloader.main
```

Click **Manage clients…** and check each confirmation in turn: Add shows `✓ Added "…"`; adding a duplicate shows the error in red and adds nothing; Remove asks first and does nothing on No; Save shows `✓ Saved — N clients`; a further edit clears that line; Close after an unsaved edit asks before discarding. Then close the app, reopen it, and confirm the roster and the ticks are as you left them.

- [ ] **Step 8: Commit**

```bash
git add report_downloader/roster_dialog.py report_downloader/gui.py tests/test_roster_dialog.py
git commit -m "feat(gui): Manage clients dialog with per-action confirmations

Add, rename and save confirm inline; remove asks in a real modal first,
because it destroys a name that exists nowhere else and an inline 'are you
sure' is not a gate. A stale confirmation is cleared by the next edit, so
'Saved' can never sit beneath unsaved changes.

The confirm and prompt callables are injected, which is what lets the dialog
be tested at all — a real modal in a test suite hangs the run with nothing
to click.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 9: Bundle only the Chromium revisions Playwright needs

**Files:**
- Modify: `build.spec`
- Test: `tests/test_build_spec.py` (create)

**Interfaces:**
- Consumes: `assets/report_downloader.ico` from Task 3.
- Produces: a `build.spec` that bundles ~507 MB of browsers instead of 3.4 GB.

`main.py`'s existing `_configure_playwright_path()` points `PLAYWRIGHT_BROWSERS_PATH` at `sys._MEIPASS/ms-playwright`, and this task preserves that layout exactly, so `main.py` needs no change.

- [ ] **Step 1: Write the failing test**

Create `tests/test_build_spec.py`:

```python
"""The build spec must ship one Chromium, not every browser on the machine."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

SPEC = Path(__file__).resolve().parent.parent / "build.spec"


def code_lines() -> str:
    """The spec with comments stripped.

    The spec's header comment explains what it stopped bundling, so it names
    firefox and webkit on purpose. Checking the raw text would fail on the
    explanation of the very thing being asserted.
    """
    return "\n".join(
        line for line in SPEC.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )


def test_the_spec_resolves_revisions_from_playwrights_own_manifest():
    """Hardcoding '1148' means a Playwright upgrade silently ships a Chromium
    its driver refuses to drive."""
    source = code_lines()
    assert "browsers.json" in source
    assert not re.search(r"-1\d{3}\b", source), "a browser revision is hardcoded"


def test_the_spec_never_bundles_firefox_webkit_or_ffmpeg():
    """browser.py calls .chromium.launch() and nothing else."""
    source = code_lines().lower()
    for unwanted in ("firefox", "webkit", "ffmpeg"):
        assert unwanted not in source, unwanted


def test_the_spec_bundles_the_assets_folder_and_sets_the_icon():
    source = SPEC.read_text(encoding="utf-8")
    assert '("assets", "assets")' in source
    assert "report_downloader.ico" in source


def test_playwright_still_names_the_revisions_the_spec_expects():
    """A canary: if a Playwright upgrade renames these keys, the spec's
    lookup would raise at build time. Better to fail here."""
    package = Path(importlib.util.find_spec("playwright").origin).parent
    manifest = json.loads(
        (package / "driver" / "package" / "browsers.json").read_text(encoding="utf-8"))
    names = {b["name"] for b in manifest["browsers"]}
    assert {"chromium", "chromium-headless-shell"} <= names
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_build_spec.py -q`
Expected: FAIL — the current spec has no `browsers.json` reference and does bundle everything.

- [ ] **Step 3: Rewrite `build.spec`**

Replace `build.spec` entirely:

```python
# build.spec — PyInstaller spec for Report Downloader
# Run with: pyinstaller build.spec
#
# The browser bundling here is the whole reason this file is not three lines.
#
# It used to read `datas=[(str(PLAYWRIGHT_DIR), "ms-playwright")]`, which copies
# the developer's ENTIRE ms-playwright folder into the bundle. On the build
# machine that was 3.4 GB — four Chromium builds, four headless shells, two
# Firefox, two WebKit, ffmpeg — producing a 1.6 GB onefile exe that PyInstaller
# unpacked in full on every single launch.
#
# The app calls sync_playwright().chromium.launch() and nothing else, so all of
# that except one Chromium was dead weight. The revisions are resolved from
# Playwright's own browsers.json rather than hardcoded, because a hardcoded
# "1148" survives a Playwright upgrade and silently ships a Chromium the new
# driver refuses to drive.
import importlib.util
import json
import os
import pathlib

PLAYWRIGHT_DIR = pathlib.Path(os.environ["USERPROFILE"]) / "AppData/Local/ms-playwright"

_package = pathlib.Path(importlib.util.find_spec("playwright").origin).parent
_manifest = json.loads(
    (_package / "driver" / "package" / "browsers.json").read_text(encoding="utf-8"))
_revisions = {b["name"]: b["revision"] for b in _manifest["browsers"]}

# browsers.json spells it with hyphens; the on-disk directory uses underscores.
_wanted = [
    f"chromium-{_revisions['chromium']}",
    f"chromium_headless_shell-{_revisions['chromium-headless-shell']}",
]
# winldd is how Playwright reports a missing DLL dependency on Windows. It is
# 260 KB and has no entry in browsers.json, so it is matched by name.
_wanted += sorted(p.name for p in PLAYWRIGHT_DIR.glob("winldd-*"))

browser_datas = []
for _name in _wanted:
    _source = PLAYWRIGHT_DIR / _name
    if not _source.is_dir():
        # Loudly, at build time. A missing browser directory otherwise produces
        # an exe that looks fine and cannot launch a browser, discovered only by
        # the user.
        raise SystemExit(
            f"build.spec: {_source} is missing.\n"
            f"Run `python -m playwright install chromium` and rebuild — bundling "
            f"without it produces an exe that cannot launch a browser."
        )
    browser_datas.append((str(_source), f"ms-playwright/{_name}"))

block_cipher = None

a = Analysis(
    ["report_downloader/main.py"],
    pathex=[],
    binaries=[],
    datas=[("assets", "assets"), *browser_datas],
    # tkcalendar needs babel.numbers at runtime; openpyxl and et_xmlfile are
    # imported lazily by billing.py, so PyInstaller cannot see them statically.
    hiddenimports=["tkcalendar", "babel.numbers", "openpyxl", "et_xmlfile"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas,
    name="ReportDownloader",
    debug=False,
    strip=False,
    upx=False,
    # Windowed: a console flashing behind a desktop app looks broken.
    console=False,
    icon="assets/report_downloader.ico",
)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_build_spec.py -q`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add build.spec tests/test_build_spec.py
git commit -m "perf(build): bundle only the Chromium revisions Playwright needs

The spec copied the developer's entire ms-playwright folder — 3.4 GB across
four Chromium builds, four headless shells, two Firefox and two WebKit —
into a 1.6 GB onefile exe that unpacked in full on every launch.

The app calls chromium.launch() and nothing else. The spec now reads
Playwright's own browsers.json for the revisions it needs and copies only
those, plus winldd. Resolved rather than hardcoded, so a Playwright upgrade
cannot silently ship a Chromium its driver refuses to drive — and it fails
loudly at build time if a wanted directory is absent, rather than producing
an exe that cannot launch a browser.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 10: Defer the heavy imports to Start

**Files:**
- Modify: `report_downloader/gui.py`
- Modify: `report_downloader/worker.py`
- Test: `tests/test_lazy_imports.py` (create)

**Interfaces:**
- Consumes: everything above.
- Produces: no new API. `gui` no longer imports `playwright` or `openpyxl` transitively at module scope.

- [ ] **Step 1: Write the failing test**

Create `tests/test_lazy_imports.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_lazy_imports.py -q`
Expected: FAIL on all three — `gui.py` imports `PlaywrightAutomation` and `worker`, and `worker.py` imports `billing`.

- [ ] **Step 3: Defer `billing` in the worker**

In `report_downloader/worker.py`, delete the module-scope import:

```python
from report_downloader.billing import BillingRow, extract_billing_data, write_billing_csv
```

Add it inside `run_job`, immediately after the `if report.download_excel:` line that begins the billing block:

```python
                        # After the client loop: generate billing CSV for Total Effort
                        if report.download_excel:
                            # Imported here, not at module scope: openpyxl is a
                            # heavy import and only this branch needs it, so the
                            # GUI does not wait on it to start.
                            from report_downloader.billing import (
                                BillingRow,
                                extract_billing_data,
                                write_billing_csv,
                            )

                            log("Extracting billing data from Excel files...")
```

The `billing_rows: List[BillingRow]` annotation a few lines below is a local variable annotation, which Python never evaluates at runtime, so it needs no change.

- [ ] **Step 4: Defer Playwright and the worker in the GUI**

In `report_downloader/gui.py`, delete these two module-scope imports:

```python
from report_downloader.automation import PlaywrightAutomation
from report_downloader.worker import JobSpec, run_job
```

Add them at the top of `_on_start`, which is the only place either is used:

```python
    def _on_start(self) -> None:
        # Imported here, not at module scope: Playwright and openpyxl together
        # are the slowest imports in the app, and nothing renders until every
        # module-scope import has finished. Start is the first moment either is
        # actually needed.
        from report_downloader.automation import PlaywrightAutomation
        from report_downloader.worker import JobSpec, run_job

        self.error_label.config(text="")
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_lazy_imports.py -q`
Expected: PASS (3 tests)

- [ ] **Step 6: Run the whole suite**

Run: `python -m pytest -q`
Expected: PASS. `test_worker.py` in particular must still pass — it exercises the billing path, so the deferred import has to resolve when that branch runs.

- [ ] **Step 7: Confirm a run still works end to end from source**

```bash
python -m report_downloader.main
```

Tick one client, both reports, set the four folders, and Start. The billing CSV must still appear — that is the deferred import actually executing.

- [ ] **Step 8: Commit**

```bash
git add report_downloader/gui.py report_downloader/worker.py tests/test_lazy_imports.py
git commit -m "perf(gui): defer playwright and openpyxl imports to Start

gui.py imported PlaywrightAutomation and worker (which imports billing, which
imports openpyxl) at module scope, so nothing rendered until the slowest
imports in the app had finished. Both move into _on_start, which is the first
moment either is needed, and billing moves into the branch of run_job that
uses it.

The test imports each module in a clean subprocess: pytest has already
imported half the package by the time it runs, so an in-process check would
pass no matter what gui.py did.

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

---

## Task 11: Build, verify, and release 2.2.0

**Files:**
- Modify: `BUILD.md`, `README.md`

**Interfaces:**
- Consumes: everything above.
- Produces: a verified `dist/ReportDownloader.exe`.

Nothing here is optional. The whole point of Tasks 9 and 10 is a claim about the built exe, and only a build proves it.

- [ ] **Step 1: Run the full suite one more time**

Run: `python -m pytest -q`
Expected: PASS, with no skips other than display-dependent ones on a headless machine.

- [ ] **Step 2: Build**

```bash
pyinstaller build.spec --noconfirm
```

Expected: no `SystemExit` from the spec's missing-browser guard. If it fires, run `python -m playwright install chromium` and rebuild.

- [ ] **Step 3: Measure the exe and record the number**

```bash
ls -la dist/ReportDownloader.exe
```

Expected: materially smaller than the 1.6 GB beta build — target roughly 250 MB. **Write the actual figure into BUILD.md** in Step 7; a "typical size" line that still says ~200 MB from V1 is worse than no line.

- [ ] **Step 4: Launch from a clean directory**

```bash
mkdir -p /c/Temp/RDCheck && cp dist/ReportDownloader.exe /c/Temp/RDCheck/
```

Run it from a shell with no Python on PATH. Check, in order: the splash appears quickly, its status line advances, the window replaces it, the masthead logo renders, and the icon shows in both the title bar and the taskbar.

- [ ] **Step 5: Smoke test both browser modes**

Against `http://reports.contoso.example/`, one client, both reports, all four folders set:

1. **"Show browser window" ticked** (headed) — the run completes, PDFs, Excel and the billing CSV land in the right folders.
2. **"Show browser window" unticked** (headless) — the same.

The headless leg is what decides the headless shell's fate. If it works, check whether the bundle needed it: if `chromium_headless_shell` never appears in the process tree, it can be dropped from `_wanted` in `build.spec` for another ~193 MB. **Only drop it if the headless run has actually been observed to work without it** — rebuild without it and re-run this step before committing that change.

- [ ] **Step 6: Verify the roster persists across a restart**

In the exe: open Manage clients…, add a client, Save, untick two clients, close the app, reopen it. The added client is present and the two remain unticked.

- [ ] **Step 7: Update BUILD.md and README.md**

In `BUILD.md`:
- Replace the "Typical size: ~200 MB" line with the figure measured in Step 3, and note that the bundle carries one Chromium plus the headless shell rather than every browser Playwright has downloaded.
- Add a troubleshooting row: `build.spec exits with "… is missing"` → `python -m playwright install chromium`, rebuild.

In `README.md`:
- Document the client roster: where `clients.json` lives (`%LOCALAPPDATA%\ReportDownloader\clients.json`), that ticks persist between sessions, and that a corrupt roster file is reported rather than silently reset.
- Note the startup splash.

- [ ] **Step 8: Commit**

```bash
git add BUILD.md README.md
git commit -m "chore: version 2.2.0 — docs cover the roster and the smaller bundle

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>
"
```

- [ ] **Step 9: Tag**

```bash
git tag v2.2.0
```

---

## Self-Review

**Spec coverage**

| Spec section | Task |
|---|---|
| Task 1 — promote beta, archive V2, update docs | Task 1 |
| Task 2 — `assets.py`, `palette.py`, logo, icon generator, masthead | Tasks 2, 3, 4 |
| Task 3 — `splash.py` and the launch wiring | Task 5 |
| Task 4 — roster store, checklist, dialog, confirmations, `validate_clients` | Tasks 6, 7, 8 |
| Task 5 — selective browser bundling, lazy imports | Tasks 9, 10 |
| Task 6 — new test files, build verification, both browser modes | Tasks 2, 5, 6, 7, 8, 9, 10, 11 |
| Version 2.2.0 read from `__init__` | Task 4 (defined), Task 11 (tagged) |

**Type consistency check**

- `ClientEntry(name, included)` — defined Task 6, used identically in Tasks 7 and 8.
- `roster.load_roster()` / `save_roster()` — same signatures in Tasks 6, 7, 8.
- `palette.font(size_px, weight)` — defined Task 2, used in Tasks 4 and 5.
- `assets.logo_path()` / `icon_path()` — defined Task 2, used in Tasks 4 and 5.
- `ClientChecklist.selected_names()` — defined Task 7, called in Task 7's `_on_start` edit.
- `validate_inputs(..., clients=...)` — renamed in Task 7, and every call site in `test_validators.py` is updated in the same step.
- `RosterDialog(master, *, confirm, prompt)` — defined Task 8, constructed in Task 7's placeholder with defaults and in Task 8's tests with stubs.

**Note on ordering:** Task 7 Step 9 adds an `_on_manage_clients` that imports `roster_dialog`, which Task 8 creates. The import is inside the method, so Task 7's suite passes without it; only clicking the button before Task 8 lands would raise. Task 8 Step 5 replaces that method with the final version. Tasks 7 and 8 must therefore be executed in order.
