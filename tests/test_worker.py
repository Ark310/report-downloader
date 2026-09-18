import csv
import queue
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import List

import openpyxl
import pytest

from report_downloader.events import LogEvent, LogLevel, ProgressEvent, SummaryEvent, drain
from report_downloader.worker import Automation, JobSpec, run_job


@dataclass
class FakeAutomation:
    is_login_screen: bool = True
    client_failures: List[str] = field(default_factory=list)
    download_failures: List[str] = field(default_factory=list)
    excel_failures: List[str] = field(default_factory=list)
    open_report_failures: List[str] = field(default_factory=list)
    calls: List[str] = field(default_factory=list)
    fail_download_times: int = 0
    _download_attempts: dict = field(default_factory=dict)

    def launch(self, *, headless: bool, downloads_dir: Path):
        self.calls.append("launch")

        class _Ctx:
            def __enter__(_self):
                return ("browser", "context", "page")

            def __exit__(_self, *a):
                return False

        return _Ctx()

    def goto(self, page, url):
        self.calls.append(f"goto:{url}")

    def is_login(self, page) -> bool:
        return self.is_login_screen

    def login(self, page, *, username, password):
        self.calls.append(f"login:{username}")

    def open_report(self, context, page, link_text: str):
        self.calls.append(f"open_report:{link_text}")
        if link_text in self.open_report_failures:
            raise RuntimeError(f"report not found: {link_text}")
        return f"report_page:{link_text}"

    def wait_for_ready(self, page):
        self.calls.append(f"wait_for_ready:{page}")

    def set_client(self, page, client: str):
        self.calls.append(f"client:{client}@{page}")
        if client in self.client_failures:
            raise RuntimeError(f"client not found: {client}")

    def set_dates(self, page, start, end, indices):
        self.calls.append(f"dates:{start}:{end}:{indices}@{page}")

    def run_and_download(self, page, *, client, start_date, output_dir, filename_suffix):
        if client in self.download_failures:
            # fail_download_times lets a test model a TRANSIENT failure — the
            # shape of the real Nod Publishers incident, where one PDF timed out
            # and everything else about that client worked. Left at 0, the
            # client fails every attempt, as before.
            if self.fail_download_times:
                self._download_attempts[client] = self._download_attempts.get(client, 0) + 1
                if self._download_attempts[client] > self.fail_download_times:
                    self.calls.append(f"download:{client}:{filename_suffix}@{page}")
                    return output_dir / f"{client} {filename_suffix}.pdf"
            raise RuntimeError(f"download failed: {client}")
        self.calls.append(f"download:{client}:{filename_suffix}@{page}")
        return output_dir / f"{client} {filename_suffix}.pdf"

    def download_excel(self, page, *, client, start_date, output_dir, filename_suffix):
        if client in self.excel_failures:
            raise RuntimeError(f"excel download failed: {client}")
        self.calls.append(f"download_excel:{client}:{filename_suffix}@{page}")
        excel_path = output_dir / f"{client} {filename_suffix}.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Billable Distribution"
        ws.append(["Bg category", "Client", "Offshore", "Onshore"])
        ws.append(["Enhancement", client, 100.0, 20.0])
        ws.append(["Total", "", 100.0, 20.0])
        wb.save(excel_path)
        return excel_path

    def disconnect(self, page) -> bool:
        self.calls.append("disconnect")
        return True

    def close_page(self, page) -> None:
        self.calls.append(f"close_page:{page}")


def _spec(clients, tmp_path, reports=None):
    from report_downloader.reports import TOTAL_EFFORT
    if reports is None:
        reports = [TOTAL_EFFORT]
    return JobSpec(
        url="http://x/",
        username="alice",
        password="pw",
        clients=clients,
        reports=reports,
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_dir_effort_pdf=tmp_path,
        output_dir_effort_excel=tmp_path,
        output_dir_momentum=tmp_path,
        output_dir_billing=tmp_path,
        headless=True,
    )


def _collect_events(q):
    return drain(q)


# ---------------------------------------------------------------------------
# Existing V2 tests (unchanged logic, updated _spec / JobSpec fields)
# ---------------------------------------------------------------------------

def test_happy_path_logs_in_when_needed_and_processes_all_clients(tmp_path):
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, stop)

    assert "login:alice" in auto.calls
    assert any(c.startswith("wait_for_ready:") for c in auto.calls)
    assert any(c.startswith("client:Acme@") for c in auto.calls)
    assert any(c.startswith("download:Acme:") for c in auto.calls)
    assert any(c.startswith("client:Beta@") for c in auto.calls)
    assert any(c.startswith("download:Beta:") for c in auto.calls)
    assert "disconnect" in auto.calls

    events = _collect_events(q)
    summary = [e for e in events if isinstance(e, SummaryEvent)][0]
    assert summary.successes == ["Acme", "Beta"]
    assert summary.failures == []


def test_skips_login_when_already_authenticated(tmp_path):
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme"], tmp_path), auto, q, threading.Event())
    assert not any(c.startswith("login:") for c in auto.calls)


def test_per_client_failure_does_not_stop_remaining(tmp_path):
    auto = FakeAutomation(is_login_screen=False, client_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta", "Gamma"], tmp_path), auto, q, threading.Event())
    summary = [e for e in _collect_events(q) if isinstance(e, SummaryEvent)][0]
    assert summary.successes == ["Acme", "Gamma"]
    assert [name for name, _ in summary.failures] == ["Beta"]


def test_stop_flag_aborts_before_next_client(tmp_path):
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()
    real_set_client = auto.set_client

    def stop_after_first(page, client):
        real_set_client(page, client)
        if client == "Acme":
            stop.set()

    auto.set_client = stop_after_first  # type: ignore
    run_job(_spec(["Acme", "Beta", "Gamma"], tmp_path), auto, q, stop)
    summary = [e for e in _collect_events(q) if isinstance(e, SummaryEvent)][0]
    assert summary.successes == ["Acme"]
    assert not any(c.startswith("client:Beta@") for c in auto.calls)


def test_progress_events_emitted_per_client(tmp_path):
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    progress = [e for e in _collect_events(q) if isinstance(e, ProgressEvent)]
    assert (progress[0].current, progress[0].total, progress[0].label) == (1, 2, "Acme")
    assert (progress[1].current, progress[1].total, progress[1].label) == (2, 2, "Beta")


def test_password_never_appears_in_log_events(tmp_path):
    from report_downloader.reports import TOTAL_EFFORT
    secret = "dummy-hunter2!"

    class LeakyAutomation(FakeAutomation):
        def login(self, page, *, username, password):
            raise RuntimeError(f'Locator.fill: fill("{password}") failed')

    auto = LeakyAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    spec = JobSpec(
        url="http://x/", username="alice", password=secret, clients=["Acme"],
        reports=[TOTAL_EFFORT], start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
        output_dir_effort_pdf=tmp_path, output_dir_effort_excel=tmp_path,
        output_dir_momentum=tmp_path, output_dir_billing=tmp_path, headless=True,
    )
    run_job(spec, auto, q, threading.Event())
    for ev in _collect_events(q):
        if isinstance(ev, LogEvent):
            assert secret not in ev.message
        elif isinstance(ev, SummaryEvent):
            for _, reason in ev.failures:
                assert secret not in reason


def test_redact_handles_empty_password(tmp_path):
    from report_downloader.reports import TOTAL_EFFORT
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    spec = JobSpec(
        url="http://x/", username="alice", password="", clients=["Acme"],
        reports=[TOTAL_EFFORT], start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
        output_dir_effort_pdf=tmp_path, output_dir_effort_excel=tmp_path,
        output_dir_momentum=tmp_path, output_dir_billing=tmp_path, headless=True,
    )
    run_job(spec, auto, q, threading.Event())
    assert any(isinstance(e, SummaryEvent) for e in _collect_events(q))


def test_disconnect_still_runs_when_some_clients_fail(tmp_path):
    auto = FakeAutomation(is_login_screen=False, client_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    assert "disconnect" in auto.calls


def test_no_disconnect_if_stop_pressed_before_login(tmp_path):
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()
    stop.set()
    run_job(_spec(["Acme"], tmp_path), auto, q, stop)
    assert "disconnect" not in auto.calls


def test_disconnect_runs_on_stop_after_login(tmp_path):
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()
    real_set_client = auto.set_client

    def stop_during_first_client(page, client):
        real_set_client(page, client)
        stop.set()

    auto.set_client = stop_during_first_client  # type: ignore
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, stop)
    assert "login:alice" in auto.calls
    assert "disconnect" in auto.calls
    assert not any(c.startswith("client:Beta@") for c in auto.calls)


def test_disconnect_runs_on_unexpected_error_after_login(tmp_path):
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()

    def boom(*a, **kw):
        raise RuntimeError("simulated boom in open_report")

    auto.open_report = boom  # type: ignore
    run_job(_spec(["Acme"], tmp_path), auto, q, threading.Event())
    assert "login:alice" in auto.calls
    assert "disconnect" in auto.calls


def test_two_reports_run_sequentially_all_clients_per_report(tmp_path):
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]), auto, q, threading.Event())

    open_calls = [c for c in auto.calls if c.startswith("open_report:")]
    assert open_calls == [
        "open_report:Client Time Dashboard V5",
        "open_report:Client Momentum Dashboard V4",
    ]

    download_calls = [c for c in auto.calls if c.startswith("download:")]
    assert download_calls == [
        "download:Acme:Total Effort@report_page:Client Time Dashboard V5",
        "download:Beta:Total Effort@report_page:Client Time Dashboard V5",
        "download:Acme:Momentum@report_page:Client Momentum Dashboard V4",
        "download:Beta:Momentum@report_page:Client Momentum Dashboard V4",
    ]


def test_open_report_failure_on_first_still_attempts_second(tmp_path):
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    auto = FakeAutomation(is_login_screen=True, open_report_failures=["Client Time Dashboard V5"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]), auto, q, threading.Event())
    assert "open_report:Client Momentum Dashboard V4" in auto.calls
    assert not any(c.endswith("Total Effort@report_page:Client Time Dashboard V5") for c in auto.calls)


def test_per_client_failure_in_first_report_does_not_stop_second(tmp_path):
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    auto = FakeAutomation(is_login_screen=True, client_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]), auto, q, threading.Event())
    assert "download:Acme:Total Effort@report_page:Client Time Dashboard V5" in auto.calls
    assert "download:Acme:Momentum@report_page:Client Momentum Dashboard V4" in auto.calls


def test_stop_during_first_report_skips_second(tmp_path):
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()
    real_set_client = auto.set_client

    def stop_after_first(page, client):
        real_set_client(page, client)
        stop.set()

    auto.set_client = stop_after_first  # type: ignore
    run_job(_spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]), auto, q, stop)
    assert "open_report:Client Momentum Dashboard V4" not in auto.calls
    assert "disconnect" in auto.calls


def test_progress_events_include_report_axis(tmp_path):
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]), auto, q, threading.Event())
    progress = [e for e in _collect_events(q) if isinstance(e, ProgressEvent)]
    assert progress[0].report_current == 1 and progress[0].report_total == 2
    assert progress[0].report_label == "Total Effort"
    assert progress[2].report_current == 2 and progress[2].report_label == "Momentum"


# ---------------------------------------------------------------------------
# V2.1 — Excel + billing tests
# ---------------------------------------------------------------------------

def test_excel_downloaded_after_pdf_for_total_effort(tmp_path):
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme"], tmp_path), auto, q, threading.Event())
    assert "download_excel:Acme:Total Effort@report_page:Client Time Dashboard V5" in auto.calls


def test_excel_not_downloaded_for_momentum_only(tmp_path):
    from report_downloader.reports import MOMENTUM
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme"], tmp_path, reports=[MOMENTUM]), auto, q, threading.Event())
    assert not any(c.startswith("download_excel:") for c in auto.calls)


def test_billing_csv_written_after_total_effort_loop(tmp_path):
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    billing_files = list(tmp_path.glob("Litware Billing *.csv"))
    assert len(billing_files) == 1
    records = list(csv.DictReader(billing_files[0].open(encoding="utf-8")))
    assert len(records) == 2
    assert records[0]["INSTITUTE NAME"] == "Acme"
    assert records[0]["Item A"] == "100.00"
    assert records[0]["Item B"] == "20.00"
    assert records[1]["INSTITUTE NAME"] == "Beta"


def test_failed_excel_client_gets_blank_billing_row(tmp_path):
    auto = FakeAutomation(is_login_screen=False, excel_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    billing_files = list(tmp_path.glob("Litware Billing *.csv"))
    assert len(billing_files) == 1
    records = list(csv.DictReader(billing_files[0].open(encoding="utf-8")))
    beta_record = next(r for r in records if r["INSTITUTE NAME"] == "Beta")
    assert beta_record["Item A"] == ""
    assert beta_record["Item B"] == ""
    assert beta_record["Item C"] == ""


def test_excel_failure_does_not_affect_pdf_successes(tmp_path):
    auto = FakeAutomation(is_login_screen=False, excel_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta", "Gamma"], tmp_path), auto, q, threading.Event())
    summary = [e for e in _collect_events(q) if isinstance(e, SummaryEvent)][0]
    assert "Acme" in summary.successes
    assert "Beta" in summary.successes
    assert "Gamma" in summary.successes


def test_billing_not_generated_when_total_effort_not_in_reports(tmp_path):
    from report_downloader.reports import MOMENTUM
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme"], tmp_path, reports=[MOMENTUM]), auto, q, threading.Event())
    billing_files = list(tmp_path.glob("Litware Billing *.csv"))
    assert len(billing_files) == 0


def test_a_failed_pdf_no_longer_costs_the_client_its_billing_row(tmp_path):
    """This asserted the opposite until v2.4.

    The Excel download used to sit inside the PDF's success path, so one
    transient PDF timeout cost a client its Excel AND its billing figures.
    That happened for real: Nod Publishers' Total Effort PDF timed out once in a
    31-client run and its billing row came out blank, even though its Excel
    would have downloaded perfectly well. The two are independent artifacts
    and are now fetched independently.
    """
    auto = FakeAutomation(is_login_screen=False, download_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    records = list(csv.DictReader(
        next(iter(tmp_path.glob("Litware Billing *.csv"))).open(encoding="utf-8")))
    beta = next(r for r in records if r["INSTITUTE NAME"] == "Beta")

    assert beta["Item A"] != "", "the billing row was lost to a PDF failure again"


def test_a_client_whose_excel_failed_still_gets_a_blank_row(tmp_path):
    """The recovery above must not paper over a genuinely missing Excel —
    without the file there is nothing to bill from, and a blank row is the
    honest answer."""
    auto = FakeAutomation(is_login_screen=False, excel_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    records = list(csv.DictReader(
        next(iter(tmp_path.glob("Litware Billing *.csv"))).open(encoding="utf-8")))
    beta = next(r for r in records if r["INSTITUTE NAME"] == "Beta")

    assert beta["Item A"] == ""
