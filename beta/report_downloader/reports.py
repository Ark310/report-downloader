"""Per-report metadata for the multi-report download workflow."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReportDefinition:
    """Static description of one downloadable report.

    Attributes:
        link_text: Exact text of the <a> in the post-login report list.
        filename_suffix: Trailing word(s) before .pdf in saved filenames,
            e.g. "Total Effort" or "Momentum".
        date_filter_indices: Indices of the date filter columns on the
            report's params page. Each index `i` corresponds to inputs
            <i>_Value_1 (start) and <i>_Value_2 (end).
        download_excel: Whether to also download the report as Excel format.
            Defaults to False.
    """

    link_text: str
    filename_suffix: str
    date_filter_indices: tuple[int, ...]
    download_excel: bool = False


TOTAL_EFFORT = ReportDefinition(
    link_text="Client Time Dashboard V5",
    filename_suffix="Total Effort",
    date_filter_indices=(1, 2),
    download_excel=True,
)

MOMENTUM = ReportDefinition(
    link_text="Client Momentum Dashboard V4",
    filename_suffix="Momentum",
    date_filter_indices=(4,),
    download_excel=False,
)


ALL_REPORTS: tuple[ReportDefinition, ...] = (TOTAL_EFFORT, MOMENTUM)
