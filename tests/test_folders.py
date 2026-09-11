"""Auto-created output folders.

The user picks one folder and the app creates the four save locations inside
it, so a new reporting month is one click rather than four Browse dialogs.
These rules live away from the GUI so they are testable without a display.
"""
from __future__ import annotations

import stat

import pytest

from report_downloader.folders import (
    SUBFOLDER_NAMES,
    FolderCreationFailed,
    create_output_folders,
    planned_paths,
)


def test_the_four_names_match_the_save_location_labels():
    """The folder a file lands in should read like the field that chose it."""
    assert SUBFOLDER_NAMES == (
        "Total Effort PDF",
        "Total Effort Excel",
        "Momentum",
        "Billing output",
    )


def test_planned_paths_names_one_child_per_save_location(tmp_path):
    planned = planned_paths(tmp_path)
    assert [p.name for p in planned] == list(SUBFOLDER_NAMES)
    assert all(p.parent == tmp_path for p in planned)


def test_planned_paths_creates_nothing(tmp_path):
    """Planning is pure — nothing reaches disk until create is called."""
    planned_paths(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_create_makes_all_four_and_returns_them(tmp_path):
    created = create_output_folders(tmp_path)

    assert len(created) == 4
    assert all(p.is_dir() for p in created)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(SUBFOLDER_NAMES)


def test_create_returns_them_in_save_location_order(tmp_path):
    """The GUI zips this against its four fields, so order is load-bearing —
    a sorted or arbitrary order would silently put Momentum PDFs in the
    billing folder."""
    assert [p.name for p in create_output_folders(tmp_path)] == list(SUBFOLDER_NAMES)


def test_create_reuses_existing_folders_without_complaint(tmp_path):
    """Re-picking the same month must not be an error — the user will do it
    every time they reopen the app."""
    (tmp_path / "Momentum").mkdir()
    marker = tmp_path / "Momentum" / "already here.pdf"
    marker.write_text("previous run", encoding="utf-8")

    created = create_output_folders(tmp_path)

    assert all(p.is_dir() for p in created)
    assert marker.read_text(encoding="utf-8") == "previous run"


def test_create_makes_the_parent_too_when_it_does_not_exist(tmp_path):
    """Typing a not-yet-existing month folder should work, not fail."""
    parent = tmp_path / "September Reports"

    created = create_output_folders(parent)

    assert parent.is_dir()
    assert len(created) == 4


def test_create_rejects_a_parent_that_is_a_file(tmp_path):
    not_a_folder = tmp_path / "notafolder.txt"
    not_a_folder.write_text("x", encoding="utf-8")

    with pytest.raises(FolderCreationFailed) as excinfo:
        create_output_folders(not_a_folder)

    assert str(not_a_folder) in str(excinfo.value)


def test_create_surfaces_an_unwritable_parent_as_folder_creation_failed(tmp_path, monkeypatch):
    """A OneDrive lock or a read-only profile must arrive as this module's own
    error naming the path, not a bare OSError the GUI would have to guess at."""
    def refuse(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("pathlib.Path.mkdir", refuse)

    with pytest.raises(FolderCreationFailed) as excinfo:
        create_output_folders(tmp_path / "September Reports")

    assert "September Reports" in str(excinfo.value)
    assert "Permission denied" in str(excinfo.value)


def test_folder_creation_failed_is_an_oserror():
    """So a caller that already handles OSError around filesystem work keeps
    working without knowing about this module."""
    assert issubclass(FolderCreationFailed, OSError)


def test_create_rejects_an_empty_parent_path():
    with pytest.raises(FolderCreationFailed):
        create_output_folders("")
