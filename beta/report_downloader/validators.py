"""Pure-function input validators used by the GUI on Start."""
from __future__ import annotations

import os
from datetime import date
from typing import List
from urllib.parse import urlparse


class ValidationError(Exception):
    """Raised when a GUI input fails validation. .message is shown inline."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def validate_url(url: str) -> None:
    if not url.strip():
        raise ValidationError("url", "URL is required")
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationError("url", "Enter a valid http(s) URL")


def parse_clients(raw: str) -> List[str]:
    clients = [c.strip() for c in raw.split(",")]
    clients = [c for c in clients if c]
    if not clients:
        raise ValidationError("clients", "Enter at least one client")
    return clients


def validate_dates(start: date, end: date) -> None:
    if end < start:
        raise ValidationError("dates", "Start date must be on or before end date")


def validate_output_folder(folder: str) -> None:
    if not folder.strip():
        raise ValidationError("output_folder", "Output folder is required")
    if not os.path.isdir(folder):
        raise ValidationError("output_folder", "Output folder does not exist")
    if not os.access(folder, os.W_OK):
        raise ValidationError("output_folder", "Output folder is not writable")


def validate_inputs(
    *,
    url: str,
    username: str,
    password: str,
    clients_raw: str,
    start_date: date,
    end_date: date,
    output_folder: str,
) -> List[str]:
    validate_url(url)
    if not username.strip():
        raise ValidationError("username", "Username is required")
    if not password:
        raise ValidationError("password", "Password is required")
    clients = parse_clients(clients_raw)
    validate_dates(start_date, end_date)
    validate_output_folder(output_folder)
    return clients


def parse_reports(*, total_effort: bool, momentum: bool) -> List["ReportDefinition"]:
    """Translate the GUI's two checkbox booleans into an ordered list of reports.

    Order is fixed (Total Effort first, Momentum second) regardless of argument
    spelling. Raises ValidationError if neither is checked.
    """
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT

    out: List["ReportDefinition"] = []
    if total_effort:
        out.append(TOTAL_EFFORT)
    if momentum:
        out.append(MOMENTUM)
    if not out:
        raise ValidationError("reports", "Pick at least one report to run")
    return out
