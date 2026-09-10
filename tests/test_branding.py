"""Branding: asset resolution must be deterministic, and must degrade to None."""
from __future__ import annotations

import importlib.util
import re
import tkinter as tk
from pathlib import Path

import pytest

from report_downloader.branding import assets, palette

HEX = re.compile(r"^#[0-9a-f]{6}$")


def _load_icon_generator():
    """scripts/ has no __init__.py, so the generator is loaded by file path
    rather than imported as a package."""
    path = Path(__file__).resolve().parent.parent / "scripts" / "make_downloader_icon.py"
    spec = importlib.util.spec_from_file_location("make_downloader_icon", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    window.withdraw()
    yield window
    window.destroy()


def _walk_widgets(widget):
    """All descendants of widget, depth-first — used to search the masthead
    without depending on its internal frame nesting."""
    for child in widget.winfo_children():
        yield child
        yield from _walk_widgets(child)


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


@pytest.mark.parametrize("size_px", [palette.BODY_PX, palette.TITLE_PX])
def test_font_returns_a_negative_size(size_px):
    """Tk reads a NEGATIVE font size as pixels and a positive one as points.
    If font() ever returned the size unchanged, the whole px type scale
    would silently start meaning points instead of pixels, with no error —
    just a window whose text is rendered at the wrong scale."""
    _family, size, _weight = palette.font(size_px)
    assert size < 0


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


def test_the_icon_generator_colours_track_the_palette():
    """Palette values live only in palette.py — the generator must derive its
    drawing colours from BRAND/BRAND_DEEP rather than duplicating hex
    literals, or the exe icon and the app header can silently drift apart
    the next time someone 'simplifies' the derivation away."""
    generator = _load_icon_generator()
    assert generator.EDGE == generator._rgba(palette.BRAND)
    assert generator.ARROW == generator._rgba(palette.BRAND_DEEP)


def test_apply_theme_selects_clam_and_defines_named_label_styles(root):
    """Tasks 7 and 8 draw their confirmation lines by setting Ok.TLabel /
    Error.TLabel / Muted.TLabel rather than a literal hex colour, which the
    palette constraint forbids. Querying the style back out of ttk.Style
    (not re-reading the palette module) confirms apply_theme actually wired
    the constants into Tk, and that the base theme is clam rather than the
    OS-drawn 'vista' theme that ignores configure() colours on Windows."""
    style = palette.apply_theme(root)
    assert style.theme_use() == "clam"
    assert style.lookup("Ok.TLabel", "foreground") == palette.OK
    assert style.lookup("Error.TLabel", "foreground") == palette.ERROR
    assert style.lookup("Muted.TLabel", "foreground") == palette.MUTED


def test_the_version_is_defined_once_in_the_package():
    from report_downloader import __version__
    assert __version__ == "2.2.0"


def test_the_window_title_and_masthead_read_the_version_rather_than_hardcoding_it(root):
    """A version typed a second time is a version that drifts.

    The grep below only rules out the literal drifting; it would still pass
    an implementation that mentions __version__ incidentally while building
    the title some other way, so the real assertion is behavioural: the
    constructed window's title must actually equal the f-string built from
    __version__.
    """
    import inspect

    from report_downloader import __version__, gui

    source = inspect.getsource(gui)
    assert "__version__" in source
    assert "v2.1" not in source and "v2.2" not in source

    gui.ReportDownloaderApp(root)
    assert root.title() == f"Report Downloader v{__version__}"


def test_the_masthead_ground_is_header_bg_and_the_rule_beneath_it_is_brand(root):
    """The muddy-logo trap this task exists to avoid: HEADER_BG must back the
    masthead itself, and BRAND must appear only on the 3px rule beneath it —
    never as the masthead's own background."""
    from report_downloader.gui import ReportDownloaderApp

    ReportDownloaderApp(root)

    frames = [w for w in root.winfo_children() if isinstance(w, tk.Frame)]
    header_frames = [w for w in frames if w.cget("bg") == palette.HEADER_BG]
    rule_frames = [
        w for w in frames
        if w.cget("bg") == palette.BRAND and str(w.cget("height")) == "3"
    ]

    assert header_frames, "no masthead frame with a HEADER_BG background"
    assert rule_frames, "no 3px rule frame with a BRAND background"


def test_the_logo_label_holds_a_live_image_reference(root):
    """The blank-box guard: Tk garbage-collects a PhotoImage with no live
    Python reference and silently renders an empty box instead of the logo.
    label.image must be set to keep the reference alive."""
    from report_downloader.gui import ReportDownloaderApp

    assert assets.logo_path() is not None, "test requires the committed logo"

    ReportDownloaderApp(root)

    image_labels = [
        w for w in _walk_widgets(root)
        if isinstance(w, tk.Label) and getattr(w, "image", None)
    ]
    assert image_labels, "no image-bearing label with a live .image reference"


def test_the_masthead_title_and_version_labels_carry_the_expected_text(root):
    """The version label's text is asserted exactly against the real widget,
    not just checked for membership among all label texts — a set-membership
    check would still pass a version label mis-typed as e.g. "Version 2" or
    a stray non-v-prefixed literal that the grep-based version test cannot
    see, so long as *some other* label happened to say the right thing."""
    from report_downloader import __version__
    from report_downloader.gui import ReportDownloaderApp

    ReportDownloaderApp(root)

    labels = [w for w in _walk_widgets(root) if isinstance(w, tk.Label)]
    texts = {w.cget("text") for w in labels}
    assert "Report Downloader" in texts

    version_labels = [w for w in labels if w.cget("text").startswith("Version")]
    assert len(version_labels) == 1, "expected exactly one version label in the masthead"
    assert version_labels[0].cget("text") == f"Version {__version__}"
