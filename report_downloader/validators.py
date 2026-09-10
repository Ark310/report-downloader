"""Pure-function input validators used by the GUI on Start."""
from __future__ import annotations

import os
from collections.abc import Sequence
from datetime import date
from typing import List
from urllib.parse import urlparse


class ValidationError(Exception):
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


def validate_clients(names: Sequence[str]) -> List[str]:
    """At least one client must be ticked.

    The GUI supplies a list from the checklist rather than a comma-separated
    string, so there is nothing left to parse — only the at-least-one rule.
    """
    chosen = [n.strip() for n in names if n.strip()]
    if not chosen:
        raise ValidationError("clients", "Tick at least one client")
    return chosen


def validate_dates(start: date, end: date) -> None:
    if end < start:
        raise ValidationError("dates", "Start date must be on or before end date")


def validate_output_folder(folder: str, label: str = "Output folder") -> None:
    if not folder.strip():
        raise ValidationError("output_folder", f"{label} is required")
    if not os.path.isdir(folder):
        raise ValidationError("output_folder", f"{label} does not exist")
    if not os.access(folder, os.W_OK):
        raise ValidationError("output_folder", f"{label} is not writable")


def validate_inputs(
    *,
    url: str,
    username: str,
    password: str,
    clients: Sequence[str],
    start_date: date,
    end_date: date,
    output_folder_effort_pdf: str,
    output_folder_effort_excel: str,
    output_folder_momentum: str,
    output_folder_billing: str,
    total_effort: bool,
    momentum: bool,
) -> List[str]:
    validate_url(url)
    if not username.strip():
        raise ValidationError("username", "Username is required")
    if not password:
        raise ValidationError("password", "Password is required")
    chosen = validate_clients(clients)
    validate_dates(start_date, end_date)
    if total_effort:
        validate_output_folder(output_folder_effort_pdf, "Total Effort PDF folder")
        validate_output_folder(output_folder_effort_excel, "Total Effort Excel folder")
        validate_output_folder(output_folder_billing, "Billing output folder")
    if momentum:
        validate_output_folder(output_folder_momentum, "Momentum folder")
    return chosen


def parse_reports(*, total_effort: bool, momentum: bool) -> List["ReportDefinition"]:
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT

    out: List["ReportDefinition"] = []
    if total_effort:
        out.append(TOTAL_EFFORT)
    if momentum:
        out.append(MOMENTUM)
    if not out:
        raise ValidationError("reports", "Pick at least one report to run")
    return out
