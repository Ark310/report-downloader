import queue
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import List

import pytest

from report_downloader.events import LogEvent, LogLevel, ProgressEvent, SummaryEvent, drain
from report_downloader.worker import Automation, JobSpec, run_job


@dataclass
class FakeAutomation:
    is_login_screen: bool = True
    client_failures: List[str] = field(default_factory=list)
    download_failures: List[str] = field(default_factory=list)
    calls: List[str] = field(default_factory=list)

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

    def open_report(self, context, page):
        self.calls.append("open_report")
        return "report_page"

    def wait_for_ready(self, page):
        self.calls.append("wait_for_ready")

    def snapshot_url(self, page) -> str:
        return "http://snap"

    def reset_to(self, page, url: str):
        self.calls.append(f"reset:{url}")

    def set_client(self, page, client: str):
        if client in self.client_failures:
            raise RuntimeError(f"client not found: {client}")
        self.calls.append(f"client:{client}")

    def set_dates(self, page, start, end):
        self.calls.append(f"dates:{start}:{end}")

    def run_and_download(self, page, *, client, start_date, output_dir):
        if client in self.download_failures:
            raise RuntimeError(f"download failed: {client}")
        self.calls.append(f"download:{client}")
        return output_dir / f"{client}.pdf"

    def disconnect(self, page) -> bool:
        self.calls.append("disconnect")
        return True


def _spec(clients, tmp_path):
    return JobSpec(
        url="http://x/",
        username="alice",
        password="pw",
        clients=clients,
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_dir=tmp_path,
        headless=True,
    )


def _collect_events(q):
    return drain(q)


def test_happy_path_logs_in_when_needed_and_processes_all_clients(tmp_path):
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, stop)

    assert "login:alice" in auto.calls
    assert "wait_for_ready" in auto.calls
    assert "client:Acme" in auto.calls
    assert "download:Acme" in auto.calls
    assert "client:Beta" in auto.calls
    assert "download:Beta" in auto.calls
    assert "disconnect" in auto.calls
    # wait_for_ready must happen exactly once, before the first client
    assert auto.calls.index("wait_for_ready") < auto.calls.index("client:Acme")
    assert auto.calls.count("wait_for_ready") == 1
    # No reset_to between clients
    assert not any(c.startswith("reset:") for c in auto.calls)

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

    # Trip stop after the first client is processed by hooking set_client
    real_set_client = auto.set_client

    def stop_after_first(page, client):
        real_set_client(page, client)
        if client == "Acme":
            stop.set()

    auto.set_client = stop_after_first  # type: ignore

    run_job(_spec(["Acme", "Beta", "Gamma"], tmp_path), auto, q, stop)

    summary = [e for e in _collect_events(q) if isinstance(e, SummaryEvent)][0]
    assert summary.successes == ["Acme"]
    # Beta should not have been attempted
    assert not any(c == "client:Beta" for c in auto.calls)


def test_progress_events_emitted_per_client(tmp_path):
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    progress = [e for e in _collect_events(q) if isinstance(e, ProgressEvent)]
    assert (progress[0].current, progress[0].total, progress[0].label) == (1, 2, "Acme")
    assert (progress[1].current, progress[1].total, progress[1].label) == (2, 2, "Beta")


def test_password_never_appears_in_log_events(tmp_path):
    """Even if an automation method raises with the password embedded, log redacts it."""
    secret = "dummy-hunter2!"

    class LeakyAutomation(FakeAutomation):
        def login(self, page, *, username, password):
            # Simulate Playwright echoing the password back in an error
            raise RuntimeError(f'Locator.fill: fill("{password}") failed; element not visible')

    auto = LeakyAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    spec = JobSpec(
        url="http://x/",
        username="alice",
        password=secret,
        clients=["Acme"],
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_dir=tmp_path,
        headless=True,
    )

    run_job(spec, auto, q, threading.Event())

    for ev in _collect_events(q):
        if isinstance(ev, LogEvent):
            assert secret not in ev.message, f"password leaked into log: {ev.message!r}"
        elif isinstance(ev, SummaryEvent):
            for _, reason in ev.failures:
                assert secret not in reason


def test_redact_handles_empty_password(tmp_path):
    """If password is empty, log messages pass through unchanged (no substitution)."""
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    spec = JobSpec(
        url="http://x/",
        username="alice",
        password="",
        clients=["Acme"],
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_dir=tmp_path,
        headless=True,
    )
    run_job(spec, auto, q, threading.Event())
    # Just confirm the run completed without raising and emitted a summary.
    assert any(isinstance(e, SummaryEvent) for e in _collect_events(q))


def test_disconnect_still_runs_when_some_clients_fail(tmp_path):
    """Even if a per-client failure occurred, disconnect should still fire."""
    auto = FakeAutomation(is_login_screen=False, client_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    assert "disconnect" in auto.calls


def test_no_disconnect_if_stop_pressed_before_login(tmp_path):
    """If Stop fires before we get into a logged-in state, there's nothing to disconnect."""
    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()
    stop.set()  # pre-set, so we abort on the first stop check (which is before login)
    run_job(_spec(["Acme"], tmp_path), auto, q, stop)
    assert "disconnect" not in auto.calls


def test_disconnect_runs_on_stop_after_login(tmp_path):
    """If Stop is pressed after we've logged in, still disconnect cleanly on the way out."""
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    real_set_client = auto.set_client

    def stop_during_first_client(page, client):
        real_set_client(page, client)
        stop.set()

    auto.set_client = stop_during_first_client  # type: ignore[method-assign]

    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, stop)
    assert "login:alice" in auto.calls
    assert "disconnect" in auto.calls
    # Beta was not attempted because stop was set after Acme's set_client
    assert "client:Beta" not in auto.calls


def test_disconnect_runs_on_unexpected_error_after_login(tmp_path):
    """If a fatal error occurs after login, disconnect must still fire."""
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()

    # Make open_report raise — this happens AFTER login but BEFORE the loop.
    def boom(*a, **kw):
        raise RuntimeError("simulated boom in open_report")

    auto.open_report = boom  # type: ignore[method-assign]
    run_job(_spec(["Acme"], tmp_path), auto, q, threading.Event())
    assert "login:alice" in auto.calls
    assert "disconnect" in auto.calls
