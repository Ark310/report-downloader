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
    from report_downloader.validators import validate_output_folder
    validate_output_folder(str(tmp_path), "Test folder")


def test_validate_output_folder_rejects_missing(tmp_path: Path):
    from report_downloader.validators import validate_output_folder
    with pytest.raises(ValidationError, match="Test folder"):
        validate_output_folder(str(tmp_path / "nope"), "Test folder")


def test_validate_inputs_happy_path_both_reports(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/",
        username="alice",
        password="x",
        clients_raw="Acme, Beta",
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_folder_effort_pdf=str(tmp_path),
        output_folder_effort_excel=str(tmp_path),
        output_folder_momentum=str(tmp_path),
        output_folder_billing=str(tmp_path),
        total_effort=True,
        momentum=True,
    )
    assert clients == ["Acme", "Beta"]


def test_validate_inputs_effort_pdf_required_when_effort_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Total Effort PDF"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf="",
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum=str(tmp_path),
            output_folder_billing=str(tmp_path),
            total_effort=True, momentum=False,
        )


def test_validate_inputs_effort_excel_required_when_effort_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Total Effort Excel"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel="",
            output_folder_momentum=str(tmp_path),
            output_folder_billing=str(tmp_path),
            total_effort=True, momentum=False,
        )


def test_validate_inputs_billing_required_when_effort_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Billing"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum=str(tmp_path),
            output_folder_billing="",
            total_effort=True, momentum=False,
        )


def test_validate_inputs_momentum_required_when_momentum_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Momentum"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum="",
            output_folder_billing=str(tmp_path),
            total_effort=False, momentum=True,
        )


def test_validate_inputs_effort_folders_not_required_when_only_momentum(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/", username="alice", password="x", clients_raw="Acme",
        start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
        output_folder_effort_pdf="",
        output_folder_effort_excel="",
        output_folder_momentum=str(tmp_path),
        output_folder_billing="",
        total_effort=False, momentum=True,
    )
    assert clients == ["Acme"]


def test_validate_inputs_momentum_not_required_when_only_effort(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/", username="alice", password="x", clients_raw="Acme",
        start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
        output_folder_effort_pdf=str(tmp_path),
        output_folder_effort_excel=str(tmp_path),
        output_folder_momentum="",
        output_folder_billing=str(tmp_path),
        total_effort=True, momentum=False,
    )
    assert clients == ["Acme"]


def test_validate_inputs_url_error_raised_first(tmp_path: Path):
    with pytest.raises(ValidationError, match="URL"):
        validate_inputs(
            url="", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum=str(tmp_path),
            output_folder_billing=str(tmp_path),
            total_effort=True, momentum=True,
        )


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
