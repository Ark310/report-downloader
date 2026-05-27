"""Tests for billing data extraction from Total Effort Excel files."""
from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from report_downloader.billing import BillingRow, extract_billing_data, write_billing_csv


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_workbook(
    tmp_path: Path,
    offshore: float,
    onshore: float,
    premier: float | None = None,
    blank_col_value: float | None = None,
    filename: str = "test.xlsx",
) -> Path:
    """Create a minimal Billable Distribution workbook for testing."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Billable Distribution"

    headers: list = ["Bg category", "Client", "Offshore", "Onshore"]
    if premier is not None:
        headers.append("Premier Services")
    if blank_col_value is not None:
        headers.append(None)  # blank location column

    ws.append(headers)
    ws.append(["Enhancement", "Acme", offshore, onshore])

    total_row: list = ["Total", "", offshore, onshore]
    if premier is not None:
        total_row.append(premier)
    if blank_col_value is not None:
        total_row.append(blank_col_value)

    ws.append(total_row)

    path = tmp_path / filename
    wb.save(path)
    return path


# ---------------------------------------------------------------------------
# extract_billing_data tests
# ---------------------------------------------------------------------------

def test_extract_happy_path(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=247.33, onshore=48.68)
    row = extract_billing_data(path, "Acme")
    assert not row.extraction_failed
    assert row.offshore == Decimal("247.33")
    assert row.onshore == Decimal("48.68")
    assert row.premier_services == Decimal("0")
    assert row.flags == []


def test_extract_with_premier_services(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0, premier=25.5)
    row = extract_billing_data(path, "Acme")
    assert not row.extraction_failed
    assert row.premier_services == Decimal("25.5")


def test_extract_premier_absent_returns_zero(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0)
    row = extract_billing_data(path, "Acme")
    assert row.premier_services == Decimal("0")


def test_extract_blank_location_flag_when_nonzero(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0, blank_col_value=15.0)
    row = extract_billing_data(path, "Acme")
    assert not row.extraction_failed
    assert len(row.flags) == 1
    assert "blank location" in row.flags[0].lower()
    assert "15.0" in row.flags[0]
    assert "test.xlsx" in row.flags[0]


def test_extract_blank_location_no_flag_when_zero(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0, blank_col_value=0.0)
    row = extract_billing_data(path, "Acme")
    assert row.flags == []


def test_extract_missing_sheet_returns_failed(tmp_path: Path):
    wb = openpyxl.Workbook()
    wb.active.title = "Wrong Sheet"
    path = tmp_path / "bad.xlsx"
    wb.save(path)
    row = extract_billing_data(path, "Acme")
    assert row.extraction_failed
    assert "Billable Distribution" in row.failure_reason


def test_extract_missing_total_row_returns_failed(tmp_path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Billable Distribution"
    ws.append(["Bg category", "Client", "Offshore", "Onshore"])
    ws.append(["Enhancement", "Acme", 100.0, 20.0])
    # No "Total" row
    path = tmp_path / "nototal.xlsx"
    wb.save(path)
    row = extract_billing_data(path, "Acme")
    assert row.extraction_failed
    assert "Total" in row.failure_reason


def test_extract_decimal_precision(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=0.1, onshore=0.2)
    row = extract_billing_data(path, "Acme")
    assert row.offshore == Decimal("0.1")
    assert row.onshore == Decimal("0.2")


def test_extract_sets_client_name(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=10.0, onshore=5.0)
    row = extract_billing_data(path, "Bellows")
    assert row.client == "Bellows"


# ---------------------------------------------------------------------------
# write_billing_csv tests
# ---------------------------------------------------------------------------

def test_write_csv_happy_path(tmp_path: Path):
    rows = [
        BillingRow(client="Acme", offshore=Decimal("247.33"), onshore=Decimal("48.68")),
        BillingRow(client="Beta", offshore=Decimal("10.00"), onshore=Decimal("5.00")),
    ]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    assert path.exists()
    records = list(csv.DictReader(path.open(encoding="utf-8")))
    assert records[0]["INSTITUTE NAME"] == "Acme"
    assert records[0]["Item A"] == "247.33"
    assert records[0]["Item B"] == "48.68"
    assert records[0]["Item C"] == "0.00"
    assert records[0]["Customer Email"] == ""
    assert records[1]["INSTITUTE NAME"] == "Beta"


def test_write_csv_failed_client_has_blank_items(tmp_path: Path):
    rows = [
        BillingRow(client="Acme", offshore=Decimal("100.0"), onshore=Decimal("20.0")),
        BillingRow(client="Beta", extraction_failed=True, failure_reason="download failed"),
    ]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    records = list(csv.DictReader(path.open(encoding="utf-8")))
    assert records[1]["INSTITUTE NAME"] == "Beta"
    assert records[1]["Item A"] == ""
    assert records[1]["Item B"] == ""
    assert records[1]["Item C"] == ""


def test_write_csv_collision_appends_number(tmp_path: Path):
    rows = [BillingRow(client="Acme", offshore=Decimal("1.0"), onshore=Decimal("0"))]
    path1 = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    path2 = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    assert path1 != path2
    assert "(2)" in path2.name


def test_write_csv_filename_format(tmp_path: Path):
    rows = [BillingRow(client="X", offshore=Decimal("0"), onshore=Decimal("0"))]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    assert path.name == "Litware Billing April 2026.csv"


def test_write_csv_premier_services_written(tmp_path: Path):
    rows = [BillingRow(client="Acme", offshore=Decimal("100"), onshore=Decimal("50"), premier_services=Decimal("25.50"))]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    records = list(csv.DictReader(path.open(encoding="utf-8")))
    assert records[0]["Item C"] == "25.50"
