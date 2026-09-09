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
