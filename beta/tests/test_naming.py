from datetime import date
from pathlib import Path

import pytest

from report_downloader.naming import build_filename, resolve_unique_path


def test_build_filename_basic():
    assert build_filename("Acme Corp", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_january():
    assert build_filename("Beta Inc", date(2026, 1, 15)) == "Beta Inc January 2026 Total Effort.pdf"


def test_build_filename_strips_client_whitespace():
    assert build_filename("  Acme Corp  ", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_replaces_illegal_chars():
    # Each of < > : " / \ | ? * becomes a dash
    assert build_filename('A/B:C*D', date(2026, 4, 1)) == "A-B-C-D April 2026 Total Effort.pdf"


def test_build_filename_collapses_runs_of_dashes():
    # Replacement should not produce ugly "----" runs from adjacent illegals
    assert build_filename('A///B', date(2026, 4, 1)) == "A-B April 2026 Total Effort.pdf"


def test_resolve_unique_path_no_collision(tmp_path: Path):
    p = tmp_path / "report.pdf"
    assert resolve_unique_path(p) == p


def test_resolve_unique_path_with_collision(tmp_path: Path):
    (tmp_path / "report.pdf").write_text("x")
    assert resolve_unique_path(tmp_path / "report.pdf") == tmp_path / "report (2).pdf"


def test_resolve_unique_path_multiple_collisions(tmp_path: Path):
    (tmp_path / "report.pdf").write_text("x")
    (tmp_path / "report (2).pdf").write_text("x")
    (tmp_path / "report (3).pdf").write_text("x")
    assert resolve_unique_path(tmp_path / "report.pdf") == tmp_path / "report (4).pdf"


def test_build_filename_rejects_empty_client():
    with pytest.raises(ValueError):
        build_filename("   ", date(2026, 4, 1))


def test_build_filename_default_suffix_is_total_effort():
    # Sanity check: default behaviour unchanged from V1.
    assert build_filename("Acme Corp", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_accepts_momentum_suffix():
    assert (
        build_filename("Acme Corp", date(2026, 4, 1), suffix="Momentum")
        == "Acme Corp April 2026 Momentum.pdf"
    )


def test_build_filename_accepts_arbitrary_suffix():
    assert (
        build_filename("Acme Corp", date(2026, 4, 1), suffix="Quarterly Roll-Up")
        == "Acme Corp April 2026 Quarterly Roll-Up.pdf"
    )


def test_build_filename_strips_client_with_custom_suffix():
    assert (
        build_filename("  Beta  ", date(2026, 4, 1), suffix="Momentum")
        == "Beta April 2026 Momentum.pdf"
    )


def test_build_filename_xlsx_extension():
    assert (
        build_filename("Acme Corp", date(2026, 4, 1), ext=".xlsx")
        == "Acme Corp April 2026 Total Effort.xlsx"
    )


def test_build_filename_pdf_is_still_default():
    assert build_filename("Acme Corp", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_xlsx_with_custom_suffix():
    assert (
        build_filename("Beta Inc", date(2026, 4, 1), suffix="Total Effort", ext=".xlsx")
        == "Beta Inc April 2026 Total Effort.xlsx"
    )
