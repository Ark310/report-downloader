"""Run resilience and the end-of-run summary.

All three behaviours here come from one real 31-client run:

  12:20:02  [20/31] Nod Publishers (Total Effort) - FAILED:
            PDF download did not start within 180s. No new pages opened.
  12:22:47  Billing extraction FAILED for Coho Winery: Could not find
            'Offshore'/'Onshore' header row in ...        (x10)
  12:22:48  [Nod Publishers] PDF download failed - billing row left blank.

Nod Publishers' PDF failed once, and that cost it the Excel and the billing row
too, because the Excel download was nested inside the PDF success path. The
ten header-row messages were not failures at all — those clients simply had
no billable hours in August. And every one of these appeared mid-run, before
the second report even started, so the operator had to scroll back through
600 lines to find out what had happened.
"""
from __future__ import annotations

import queue
import threading
from datetime import date
from pathlib import Path

import pytest

from report_downloader.billing import BillingRow
from report_downloader.events import LogEvent, SummaryEvent, drain
from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
from report_downloader.worker import JobSpec, run_job

from tests.test_worker import FakeAutomation


def _spec(tmp_path: Path, clients, reports) -> JobSpec:
    for name in ("pdf", "xl", "mom", "bill"):
        (tmp_path / name).mkdir(exist_ok=True)
    return JobSpec(
        url="http://x/", username="u", password="p",
        clients=list(clients), reports=list(reports),
        start_date=date(2026, 8, 1), end_date=date(2026, 8, 31),
        output_dir_effort_pdf=tmp_path / "pdf",
        output_dir_effort_excel=tmp_path / "xl",
        output_dir_momentum=tmp_path / "mom",
        output_dir_billing=tmp_path / "bill",
        headless=True,
    )


def _run(spec, auto) -> list[str]:
    events: queue.Queue = queue.Queue()
    run_job(spec, auto, events, threading.Event())
    return [e.message for e in drain(events) if isinstance(e, LogEvent)]


# --- Nod Publishers: a failed PDF must not cost the Excel ------------------------

def test_the_excel_is_still_attempted_when_the_pdf_fails(tmp_path):
    """Nod Publishers lost its Excel and its billing row to a PDF failure, even
    though the two downloads are independent."""
    auto = FakeAutomation(download_failures=["Nod Publishers"])
    messages = _run(_spec(tmp_path, ["Fabrikam", "Nod Publishers"], [TOTAL_EFFORT]), auto)

    assert any("Nod Publishers" in m and "Excel saved" in m for m in messages), (
        "the Excel was skipped because the PDF failed — they are independent"
    )


def test_a_failed_pdf_is_retried_once_before_giving_up(tmp_path):
    """Asserts on the PDF's own save line, not any line containing 'saved:'.

    The looser version passed even with the retry removed, because the Excel
    now downloads regardless of the PDF and logs 'Excel saved:'. A mutation
    check caught that; without it this test would have guarded nothing.
    """
    auto = FakeAutomation(download_failures=["Nod Publishers"], fail_download_times=1)
    messages = _run(_spec(tmp_path, ["Nod Publishers"], [TOTAL_EFFORT]), auto)

    assert any("retrying once" in m for m in messages), "no retry was attempted"
    assert any("Total Effort) — saved:" in m for m in messages), (
        "the retry did not recover the PDF"
    )
    assert not any("FAILED" in m and "Nod Publishers" in m for m in messages), (
        "a recovered client should not also be reported as failed"
    )


def test_a_pdf_that_fails_twice_is_reported_as_failed(tmp_path):
    """The retry must not mask a genuine, repeatable failure."""
    auto = FakeAutomation(download_failures=["Nod Publishers"])
    messages = _run(_spec(tmp_path, ["Nod Publishers"], [TOTAL_EFFORT]), auto)

    assert any("FAILED" in m and "Nod Publishers" in m for m in messages)


# --- billing: an empty month is not a failure -------------------------------

def test_a_missing_offshore_header_reads_as_no_billable_data(tmp_path):
    """Ten clients hit this in one run. They had no August hours — that is a
    fact about the month, not something to investigate."""
    from report_downloader.billing import classify_extraction

    row = BillingRow(
        client="Coho Winery", extraction_failed=True,
        failure_reason="Could not find 'Offshore'/'Onshore' header row in x.xlsx",
    )
    assert classify_extraction(row) == "no_billable_data"


def test_a_genuine_extraction_problem_still_reads_as_a_failure():
    from report_downloader.billing import classify_extraction

    row = BillingRow(
        client="Acme", extraction_failed=True,
        failure_reason="'Bg category' column not found in header row of x.xlsx",
    )
    assert classify_extraction(row) == "failed"


def test_a_clean_row_is_neither():
    from report_downloader.billing import classify_extraction

    assert classify_extraction(BillingRow(client="Acme")) == "ok"


# --- the end-of-run summary -------------------------------------------------

def test_the_summary_is_emitted_once_at_the_very_end(tmp_path):
    auto = FakeAutomation()
    messages = _run(_spec(tmp_path, ["Fabrikam", "Northwind"], [TOTAL_EFFORT, MOMENTUM]), auto)

    headers = [i for i, m in enumerate(messages) if "RUN SUMMARY" in m]
    assert len(headers) == 1, "expected exactly one summary block"
    # Nothing but the summary's own lines may follow its header.
    tail = messages[headers[0]:]
    assert not any("preparing" in m for m in tail), (
        "per-client work appears after the summary — it is not at the end"
    )


def test_the_summary_counts_each_report(tmp_path):
    """Scoped to the summary block: the per-client lines already contain both
    report names and '[2/2]', so asserting against the whole log would pass
    without a summary existing at all."""
    auto = FakeAutomation()
    messages = _run(_spec(tmp_path, ["Fabrikam", "Northwind"], [TOTAL_EFFORT, MOMENTUM]), auto)
    summary = "\n".join(messages[[i for i, m in enumerate(messages)
                                  if "RUN SUMMARY" in m][0]:])

    assert "Total Effort" in summary and "Momentum" in summary
    assert "2/2" in summary


def test_the_summary_names_only_what_needs_action(tmp_path):
    """Counts plus an action list — not 31 lines of per-client detail."""
    auto = FakeAutomation(download_failures=["Nod Publishers"])
    messages = _run(_spec(tmp_path, ["Fabrikam", "Nod Publishers"], [TOTAL_EFFORT]), auto)

    summary = "\n".join(messages[[i for i, m in enumerate(messages)
                                  if "RUN SUMMARY" in m][0]:])
    assert "Nod Publishers" in summary, "the failing client is not named in the summary"
    assert "Fabrikam" not in summary, "a client that succeeded should not need action"


def test_billing_extraction_results_are_not_logged_mid_run(tmp_path):
    """They used to appear between the two reports, 600 lines from the end."""
    auto = FakeAutomation()
    messages = _run(_spec(tmp_path, ["Fabrikam"], [TOTAL_EFFORT, MOMENTUM]), auto)

    summary_at = [i for i, m in enumerate(messages) if "RUN SUMMARY" in m][0]
    before = messages[:summary_at]
    assert not any("Billing extraction FAILED" in m for m in before), (
        "billing results still appear mid-run instead of in the summary"
    )
