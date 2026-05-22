"""Background job orchestration. The GUI thread calls run_job() in a worker thread."""
from __future__ import annotations

import tempfile
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import List, Protocol

from report_downloader.events import (
    LogEvent,
    LogLevel,
    ProgressEvent,
    StopRequested,
    SummaryEvent,
)


@dataclass
class JobSpec:
    url: str
    username: str
    password: str
    clients: List[str]
    start_date: date
    end_date: date
    output_dir: Path
    headless: bool


class Automation(Protocol):
    def launch(self, *, headless: bool, downloads_dir: Path): ...
    def goto(self, page, url: str) -> None: ...
    def is_login(self, page) -> bool: ...
    def login(self, page, *, username: str, password: str) -> None: ...
    def open_report(self, context, page): ...
    def wait_for_ready(self, page) -> None: ...
    def snapshot_url(self, page) -> str: ...
    def reset_to(self, page, url: str) -> None: ...
    def set_client(self, page, client: str) -> None: ...
    def set_dates(self, page, start: date, end: date) -> None: ...
    def run_and_download(self, page, *, client: str, start_date: date, output_dir: Path) -> Path: ...
    def disconnect(self, page) -> bool: ...


def _check_stop(stop_flag: threading.Event) -> None:
    if stop_flag.is_set():
        raise StopRequested()


def _redact(msg: str, secret: str) -> str:
    """Replace every occurrence of `secret` in `msg` with ***. Safe when secret is empty."""
    if not secret:
        return msg
    return msg.replace(secret, "***")


def run_job(spec: JobSpec, auto: Automation, events, stop_flag: threading.Event) -> None:
    """Run a full job. Emits LogEvent / ProgressEvent / SummaryEvent into `events`."""
    successes: List[str] = []
    failures: List[tuple[str, str]] = []

    def log(msg: str, level: LogLevel = LogLevel.INFO) -> None:
        events.put(LogEvent(level=level, message=_redact(msg, spec.password)))

    with tempfile.TemporaryDirectory(prefix="rd_dl_") as tmp_dl:
        downloads_dir = Path(tmp_dl)
        log("Launching browser...")
        try:
            with auto.launch(headless=spec.headless, downloads_dir=downloads_dir) as (browser, context, page):
                logged_in = False
                try:
                    _check_stop(stop_flag)
                    log(f"Navigating to {spec.url}")
                    auto.goto(page, spec.url)
                    _check_stop(stop_flag)

                    if auto.is_login(page):
                        log("Login screen detected. Logging in.")
                        auto.login(page, username=spec.username, password=spec.password)
                    else:
                        log("Already authenticated; skipping login.")
                    # We're now in a session — make sure it gets ended cleanly
                    # via the finally block below, regardless of how we exit.
                    logged_in = True
                    _check_stop(stop_flag)

                    log("Opening 'Client Time Dashboard V5'.")
                    report_page = auto.open_report(context, page)

                    log("Waiting for the initial auto-execution to finish before setting filters...")
                    auto.wait_for_ready(report_page)
                    log("Report is ready.")

                    total = len(spec.clients)
                    for i, client in enumerate(spec.clients, 1):
                        _check_stop(stop_flag)
                        events.put(ProgressEvent(current=i, total=total, label=client))
                        log(f"[{i}/{total}] {client} — preparing.")
                        try:
                            auto.set_client(report_page, client)
                            auto.set_dates(report_page, spec.start_date, spec.end_date)

                            log(f"[{i}/{total}] {client} — Execute pressed.")
                            saved = auto.run_and_download(
                                report_page,
                                client=client,
                                start_date=spec.start_date,
                                output_dir=spec.output_dir,
                            )
                            log(f"[{i}/{total}] {client} — saved: {saved.name}")
                            successes.append(client)
                        except StopRequested:
                            raise
                        except Exception as e:  # noqa: BLE001
                            log(f"[{i}/{total}] {client} — FAILED: {e}", LogLevel.ERROR)
                            failures.append((client, _redact(str(e), spec.password)))
                            continue
                except StopRequested:
                    log("Stopped by user. Aborting remaining clients.", LogLevel.ERROR)
                except Exception as e:  # noqa: BLE001
                    log(f"Unexpected error: {e}", LogLevel.ERROR)
                finally:
                    # Always try to end the server-side session cleanly when
                    # we got past login, regardless of success/failure/stop.
                    # Stale sessions are the symptom the user explicitly
                    # called out, so this cleanup is non-optional.
                    if logged_in:
                        try:
                            log("Disconnecting from session...")
                            if auto.disconnect(page):
                                log("Disconnected cleanly.")
                            else:
                                log(
                                    "WARNING: Disconnect button not found. "
                                    "If the browser window is still open, please click "
                                    "'Disconnect' manually before closing.",
                                    LogLevel.ERROR,
                                )
                        except Exception as e:  # noqa: BLE001
                            log(
                                f"WARNING: Disconnect attempt raised: {e}. "
                                "If the browser window is still open, please click "
                                "'Disconnect' manually before closing.",
                                LogLevel.ERROR,
                            )
        except Exception as e:  # noqa: BLE001
            log(f"Outer error: {e}", LogLevel.ERROR)

    events.put(SummaryEvent(successes=successes, failures=failures))
    msg = f"Done. {len(successes)} succeeded, {len(failures)} failed"
    if failures:
        msg += f" ({', '.join(name for name, _ in failures)})"
    log(msg + ".")
