import json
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
        output_folder_effort_pdf=str(tmp_path / "pdf"),
        output_folder_effort_excel=str(tmp_path / "excel"),
        output_folder_momentum=str(tmp_path / "momentum"),
        output_folder_billing=str(tmp_path / "billing"),
        remember=True,
    )
    save(cfg, path)
    loaded = load(path)
    assert loaded.url == "http://example.com/"
    assert loaded.username == "alice"
    assert loaded.password == "dummy-pass!"
    assert loaded.output_folder_effort_pdf == str(tmp_path / "pdf")
    assert loaded.output_folder_effort_excel == str(tmp_path / "excel")
    assert loaded.output_folder_momentum == str(tmp_path / "momentum")
    assert loaded.output_folder_billing == str(tmp_path / "billing")
    assert loaded.remember is True


def test_save_without_remember_clears_credentials(tmp_path: Path):
    path = tmp_path / "config.json"
    save(
        Config(
            url="http://example.com/",
            username="alice",
            password="dummy-pass!",
            output_folder_effort_pdf=str(tmp_path),
            remember=False,
        ),
        path,
    )
    loaded = load(path)
    assert loaded.url == "http://example.com/"
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.output_folder_effort_pdf == str(tmp_path)
    assert loaded.remember is False


def test_load_missing_file_returns_empty_defaults(tmp_path: Path):
    loaded = load(tmp_path / "does_not_exist.json")
    assert loaded.url == ""
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.output_folder_effort_pdf == ""
    assert loaded.output_folder_effort_excel == ""
    assert loaded.output_folder_momentum == ""
    assert loaded.output_folder_billing == ""
    assert loaded.remember is False


def test_load_corrupt_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("not json at all")
    loaded = load(path)
    assert loaded.url == ""
    assert loaded.output_folder_effort_pdf == ""


def test_load_old_config_without_new_fields_returns_empty_strings(tmp_path: Path):
    """V2 config files only have last_output_folder; new fields default to empty."""
    path = tmp_path / "config.json"
    path.write_text(json.dumps({
        "url": "http://x/",
        "username": "",
        "password_encrypted": "",
        "last_output_folder": "/old/path",
        "remember": False,
    }), encoding="utf-8")
    loaded = load(path)
    assert loaded.output_folder_effort_pdf == ""
    assert loaded.output_folder_effort_excel == ""
    assert loaded.output_folder_momentum == ""
    assert loaded.output_folder_billing == ""
