from dataclasses import FrozenInstanceError

import pytest

from report_downloader.reports import (
    ALL_REPORTS,
    MOMENTUM,
    TOTAL_EFFORT,
    ReportDefinition,
)


def test_total_effort_fields():
    assert TOTAL_EFFORT.link_text == "Client Time Dashboard V5"
    assert TOTAL_EFFORT.filename_suffix == "Total Effort"
    assert TOTAL_EFFORT.date_filter_indices == (1, 2)


def test_momentum_fields():
    assert MOMENTUM.link_text == "Client Momentum Dashboard V4"
    assert MOMENTUM.filename_suffix == "Momentum"
    assert MOMENTUM.date_filter_indices == (4,)


def test_all_reports_in_display_order():
    assert ALL_REPORTS == (TOTAL_EFFORT, MOMENTUM)


def test_report_definition_is_frozen():
    with pytest.raises(FrozenInstanceError):
        TOTAL_EFFORT.filename_suffix = "Mutated"  # type: ignore[misc]


def test_report_definition_unique_by_value():
    assert TOTAL_EFFORT != MOMENTUM


def test_total_effort_has_download_excel_true():
    assert TOTAL_EFFORT.download_excel is True


def test_momentum_has_download_excel_false():
    assert MOMENTUM.download_excel is False


def test_download_excel_defaults_to_false():
    rd = ReportDefinition(link_text="X", filename_suffix="X", date_filter_indices=(1,))
    assert rd.download_excel is False
