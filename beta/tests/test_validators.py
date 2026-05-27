from datetime import date
from pathlib import Path

import pytest

from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
from report_downloader.validators import (
    ValidationError,
    parse_clients,
    parse_reports,
    validate_dates,
    validate_inputs,
    validate_output_folder,
    validate_url,
)


def test_validate_url_accepts_http():
    validate_url("http://reports.contoso.example/")


def test_validate_url_accepts_https():
    validate_url("https://example.com/")


def test_validate_url_rejects_empty():
    with pytest.raises(ValidationError, match="URL"):
        validate_url("")


def test_validate_url_rejects_garbage():
    with pytest.raises(ValidationError, match="URL"):
        validate_url("not a url")


def test_parse_clients_splits_and_trims():
    assert parse_clients(" Acme Corp , Beta Inc ,Gamma LLC ") == ["Acme Corp", "Beta Inc", "Gamma LLC"]


def test_parse_clients_drops_empty_entries():
    assert parse_clients("Acme,,Beta,") == ["Acme", "Beta"]


def test_parse_clients_rejects_all_empty():
    with pytest.raises(ValidationError, match="client"):
        parse_clients("  ,  ,")


def test_validate_dates_accepts_same_day():
    validate_dates(date(2026, 4, 1), date(2026, 4, 1))


def test_validate_dates_rejects_end_before_start():
    with pytest.raises(ValidationError, match="on or before"):
        validate_dates(date(2026, 4, 30), date(2026, 4, 1))


def test_validate_output_folder_accepts_writable(tmp_path: Path):
    validate_output_folder(str(tmp_path))


def test_validate_output_folder_rejects_missing(tmp_path: Path):
    with pytest.raises(ValidationError, match="folder"):
        validate_output_folder(str(tmp_path / "nope"))


def test_validate_inputs_aggregates_first_error():
    with pytest.raises(ValidationError, match="URL"):
        validate_inputs(
            url="",
            username="alice",
            password="x",
            clients_raw="Acme",
            start_date=date(2026, 4, 1),
            end_date=date(2026, 4, 30),
            output_folder=str(Path.home()),
        )


def test_validate_inputs_happy_path(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/",
        username="alice",
        password="x",
        clients_raw="Acme, Beta",
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_folder=str(tmp_path),
    )
    assert clients == ["Acme", "Beta"]


def test_parse_reports_both_checked():
    assert parse_reports(total_effort=True, momentum=True) == [TOTAL_EFFORT, MOMENTUM]


def test_parse_reports_total_effort_only():
    assert parse_reports(total_effort=True, momentum=False) == [TOTAL_EFFORT]


def test_parse_reports_momentum_only():
    assert parse_reports(total_effort=False, momentum=True) == [MOMENTUM]


def test_parse_reports_neither_raises():
    with pytest.raises(ValidationError, match="report"):
        parse_reports(total_effort=False, momentum=False)


def test_parse_reports_preserves_display_order():
    # Order is fixed: Total Effort first, Momentum second, regardless of how arguments are spelled
    result = parse_reports(momentum=True, total_effort=True)
    assert result[0] is TOTAL_EFFORT
    assert result[1] is MOMENTUM
