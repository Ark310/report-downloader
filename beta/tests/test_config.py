import sys
from pathlib import Path

import pytest

from report_downloader.config import Config, load, save

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")


def test_save_then_load_roundtrip(tmp_path: Path):
    path = tmp_path / "config.json"
    cfg = Config(
        url="http://example.com/",
        username="alice",
        password="dummy-pass!",
        last_output_folder=str(tmp_path),
        remember=True,
    )
    save(cfg, path)
    loaded = load(path)
    assert loaded.url == cfg.url
    assert loaded.username == cfg.username
    assert loaded.password == cfg.password
    assert loaded.last_output_folder == cfg.last_output_folder
    assert loaded.remember is True


def test_save_without_remember_clears_credentials(tmp_path: Path):
    path = tmp_path / "config.json"
    save(
        Config(
            url="http://example.com/",
            username="alice",
            password="dummy-pass!",
            last_output_folder=str(tmp_path),
            remember=False,
        ),
        path,
    )
    loaded = load(path)
    assert loaded.url == "http://example.com/"
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.last_output_folder == str(tmp_path)
    assert loaded.remember is False


def test_load_missing_file_returns_empty_defaults(tmp_path: Path):
    loaded = load(tmp_path / "does_not_exist.json")
    assert loaded.url == ""
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.last_output_folder == ""
    assert loaded.remember is False


def test_load_corrupt_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("not json at all")
    loaded = load(path)
    assert loaded.url == ""
    assert loaded.username == ""
    assert loaded.password == ""
