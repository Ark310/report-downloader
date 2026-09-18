"""Background job orchestration. The GUI thread calls run_job() in a worker thread."""
from __future__ import annotations

import tempfile
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Protocol

from report_downloader.events import (
    LogEvent,
    LogLevel,
    ProgressEvent,
    StopRequested,
    SummaryEvent,
)

if TYPE_CHECKING:
    from report_downloader.reports import ReportDefinition


@dataclass
class JobSpec:
    url: str
    username: str
    password: str
    clients: List[str]
    reports: List["ReportDefinition"]
    start_date: date
    end_date: date
    output_dir_effort_pdf: Path
    output_dir_effort_excel: Path
    output_dir_momentum: Path
    output_dir_billing: Path
    headless: bool


class Automation(Protocol):
    def launch(self, *, headless: bool, downloads_dir: Path): ...
    def goto(self, page, url: str) -> None: ...
    def is_login(self, page) -> bool: ...
    def login(self, page, *, username: str, password: str) -> None: ...
    def open_report(self, context, page, link_text: str): ...
    def wait_for_ready(self, page) -> None: ...
    def set_client(self, page, client: str) -> None: ...
    def set_dates(self, page, start: date, end: date, indices: tuple[int, ...]) -> None: ...
    def run_and_download(
        self, page, *, client: str, start_date: date, output_dir: Path, filename_suffix: str,
    ) -> Path: ...
    def download_excel(
        self, page, *, client: str, start_date: date, output_dir: Path, filename_suffix: str,
    ) -> Path: ...
    def disconnect(self, page) -> bool: ...
    def close_page(self, page) -> None: ...


def _check_stop(stop_flag: threading.Event) -> None:
    if stop_flag.is_set():
        raise StopRequested()


def _redact(msg: str, secret: str) -> str:
    if not secret:
        return msg
    return msg.replace(secret, "***")


def run_job(spec: JobSpec, auto: Automation, events, stop_flag: threading.Event) -> None:
    """Run a full job. Emits LogEvent / ProgressEvent / SummaryEvent into `events`."""
    from report_downloader.reports import TOTAL_EFFORT

    successes: List[tuple[str, str]] = []
    failures: List[tuple[str, str, str]] = []

    def log(msg: str, level: LogLevel = LogLevel.INFO) -> None:
        events.put(LogEvent(level=level, message=_redact(msg, spec.password)))

    total_reports = len(spec.reports)
    total_clients = len(spec.clients)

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
                    logged_in = True
                    _check_stop(stop_flag)

                    for r_idx, report in enumerate(spec.reports, 1):
                        _check_stop(stop_flag)
                        log(f"▶ Report {r_idx} of {total_reports}: {report.filename_suffix}")

                        excel_paths: Dict[str, Path] = {}
                        excel_failures: Dict[str, str] = {}

                        try:
                            report_page = auto.open_report(context, page, report.link_text)
                        except Exception as e:  # noqa: BLE001
                            log(
                                f"Could not open report {report.link_text!r}: {e}",
                                LogLevel.ERROR,
                            )
                            for client in spec.clients:
                                failures.append((report.filename_suffix, client, f"report not opened: {e}"))
                            continue

                        # Log which tab we actually got. When this went wrong
                        # in the field the app silently drove the *previous*
                        # report's page, and the only symptom was a missing
                        # date-filter id 31 times over. The URL makes that
                        # visible in the log instead of leaving it to be
                        # deduced.
                        opened_url = getattr(report_page, "url", "") or "(unknown)"
                        log(f"Opened {report.link_text!r} at {opened_url}")

                        log(f"Waiting for the initial auto-execution of {report.link_text!r} to finish...")
                        auto.wait_for_ready(report_page)
                        log("Report is ready.")

                        pdf_dir = (
                            spec.output_dir_effort_pdf
                            if report is TOTAL_EFFORT
                            else spec.output_dir_momentum
                        )

                        for c_idx, client in enumerate(spec.clients, 1):
                            _check_stop(stop_flag)
                            events.put(ProgressEvent(
                                current=c_idx,
                                total=total_clients,
                                label=client,
                                report_current=r_idx,
                                report_total=total_reports,
                                report_label=report.filename_suffix,
                            ))
                            log(f"[{c_idx}/{total_clients}] {client} ({report.filename_suffix}) — preparing.")
                            try:
                                auto.set_client(report_page, client)
                                auto.set_dates(
                                    report_page, spec.start_date, spec.end_date,
                                    report.date_filter_indices,
                                )
                                log(f"[{c_idx}/{total_clients}] {client} ({report.filename_suffix}) — Execute pressed.")
                                saved = auto.run_and_download(
                                    report_page,
                                    client=client,
                                    start_date=spec.start_date,
                                    output_dir=pdf_dir,
                                    filename_suffix=report.filename_suffix,
                                )
                                log(f"[{c_idx}/{total_clients}] {client} ({report.filename_suffix}) — saved: {saved.name}")
                                successes.append((report.filename_suffix, client))

                                if report.download_excel:
                                    try:
                                        xl_path = auto.download_excel(
                                            report_page,
                                            client=client,
                                            start_date=spec.start_date,
                                            output_dir=spec.output_dir_effort_excel,
                                            filename_suffix=report.filename_suffix,
                                        )
                                        log(f"[{c_idx}/{total_clients}] {client} — Excel saved: {xl_path.name}")
                                        excel_paths[client] = xl_path
                                    except StopRequested:
                                        raise
                                    except Exception as xl_err:  # noqa: BLE001
                                        msg = _redact(str(xl_err), spec.password)
                                        log(
                                            f"[{c_idx}/{total_clients}] {client} — Excel FAILED: {msg}",
                                            LogLevel.ERROR,
                                        )
                                        excel_failures[client] = msg

                            except StopRequested:
                                raise
                            except Exception as e:  # noqa: BLE001
                                log(
                                    f"[{c_idx}/{total_clients}] {client} ({report.filename_suffix}) — FAILED: {_redact(str(e), spec.password)}",
                                    LogLevel.ERROR,
                                )
                                failures.append((
                                    report.filename_suffix, client,
                                    _redact(str(e), spec.password),
                                ))
                                continue

                        # After the client loop: generate billing CSV for Total Effort
                        if report.download_excel:
                            # Imported here, not at module scope: openpyxl is a
                            # heavy import and only this branch needs it, so the
                            # GUI does not wait on it to start.
                            from report_downloader.billing import (
                                BillingRow,
                                extract_billing_data,
                                write_billing_csv,
                            )

                            log("Extracting billing data from Excel files...")
                            billing_rows: List[BillingRow] = []
                            for client in spec.clients:
                                if client in excel_paths:
                                    row = extract_billing_data(excel_paths[client], client)
                                    if row.extraction_failed:
                                        log(
                                            f"Billing extraction FAILED for {client}: {row.failure_reason}",
                                            LogLevel.ERROR,
                                        )
                                    else:
                                        for flag in row.flags:
                                            log(f"[{client}] {flag}", LogLevel.WARNING)
                                elif client in excel_failures:
                                    row = BillingRow(
                                        client=client,
                                        extraction_failed=True,
                                        failure_reason=f"Excel download failed: {excel_failures[client]}",
                                    )
                                    log(f"[{client}] Excel download failed — billing row left blank.", LogLevel.ERROR)
                                else:
                                    reason = next(
                                        (r for s, c, r in failures if c == client and s == report.filename_suffix),
                                        "PDF download failed — Excel not attempted",
                                    )
                                    row = BillingRow(
                                        client=client,
                                        extraction_failed=True,
                                        failure_reason=reason,
                                    )
                                    log(f"[{client}] PDF download failed — billing row left blank.", LogLevel.ERROR)
                                billing_rows.append(row)

                            try:
                                billing_path = write_billing_csv(
                                    billing_rows, spec.output_dir_billing, spec.start_date
                                )
                                log(f"Billing CSV saved: {billing_path.name}")
                            except Exception as csv_err:  # noqa: BLE001
                                log(
                                    f"Billing CSV write FAILED: {_redact(str(csv_err), spec.password)}",
                                    LogLevel.ERROR,
                                )

                        if r_idx < total_reports:
                            log(f"Report {r_idx} done. Closing tab and moving to next report.")
                        else:
                            log(f"Report {r_idx} done.")
                        auto.close_page(report_page)

                except StopRequested:
                    log("Stopped by user. Aborting remaining reports.", LogLevel.ERROR)
                except Exception as e:  # noqa: BLE001
                    log(f"Unexpected error: {e}", LogLevel.ERROR)
                finally:
                    if logged_in:
                        try:
                            log("Disconnecting from session...")
                            if auto.disconnect(page):
                                log("Disconnected cleanly.")
                            else:
                                log(
                                    "WARNING: Disconnect button not found. Please click 'Disconnect' manually.",
                                    LogLevel.ERROR,
                                )
                        except Exception as e:  # noqa: BLE001
                            log(
                                f"WARNING: Disconnect attempt raised: {e}. Please click 'Disconnect' manually.",
                                LogLevel.ERROR,
                            )
        except Exception as e:  # noqa: BLE001
            log(f"Outer error: {e}", LogLevel.ERROR)

    events.put(SummaryEvent(
        successes=[c for _, c in successes],
        failures=[(c, reason) for _, c, reason in failures],
    ))

    if total_reports == 1:
        msg = f"Done. {len(successes)} succeeded, {len(failures)} failed"
        if failures:
            msg += f" ({', '.join(c for _, c, _ in failures)})"
        log(msg + ".")
    else:
        per_report = {r.filename_suffix: {"ok": [], "fail": []} for r in spec.reports}
        for suffix, client in successes:
            per_report[suffix]["ok"].append(client)
        for suffix, client, _ in failures:
            per_report[suffix]["fail"].append(client)
        chunks = []
        for r in spec.reports:
            entry = per_report[r.filename_suffix]
            chunk = f"{r.filename_suffix}: {len(entry['ok'])} succeeded, {len(entry['fail'])} failed"
            if entry["fail"]:
                chunk += f" ({', '.join(entry['fail'])})"
            chunks.append(chunk)
        log("Done. " + " | ".join(chunks) + ".")
