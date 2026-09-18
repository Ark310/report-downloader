"""Extract billing totals from Total Effort Excel files and write the Litware billing CSV."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl

from report_downloader.naming import resolve_unique_path


@dataclass
class BillingRow:
    client: str
    offshore: Decimal = Decimal("0")
    onshore: Decimal = Decimal("0")
    premier_services: Decimal = Decimal("0")
    flags: list[str] = field(default_factory=list)
    extraction_failed: bool = False
    failure_reason: str = ""


# A Total Effort export for a client with no hours in the period has no
# Offshore/Onshore header row at all — there is nothing to put one above.
# That is a fact about the month, not a fault: ten of thirty-one clients hit
# it in a single August run. Reporting it as an extraction FAILURE buried the
# one row that genuinely needed looking at.
_NO_DATA_MARKER = "Could not find 'Offshore'/'Onshore' header row"


def classify_extraction(row: "BillingRow") -> str:
    """'ok', 'no_billable_data', or 'failed'.

    Lets the caller separate "this client billed nothing" from "this file did
    not parse", which look identical in BillingRow but mean very different
    things to whoever reads the summary.
    """
    if not row.extraction_failed:
        return "ok"
    if _NO_DATA_MARKER in row.failure_reason:
        return "no_billable_data"
    return "failed"


def _to_decimal(value) -> Decimal:
    """Convert a cell value to Decimal via str() to avoid float imprecision."""
    if value is None:
        return Decimal("0")
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return Decimal("0")


def extract_billing_data(excel_path: Path, client: str) -> BillingRow:
    """Extract Offshore / Onshore / Premier Services totals from a Total Effort Excel file.

    Reads the 'Billable Distribution' sheet, locates the header row containing
    'Offshore' and 'Onshore', then finds the 'Total' row and reads values.
    Blank-location columns (after 'Client', with no header) that have non-zero
    totals are flagged for manual review.
    """
    wb = None
    try:
        wb = openpyxl.load_workbook(excel_path, data_only=True)

        if "Billable Distribution" not in wb.sheetnames:
            return BillingRow(
                client=client,
                extraction_failed=True,
                failure_reason=(
                    f"'Billable Distribution' sheet not found in {excel_path.name}. "
                    f"Available sheets: {wb.sheetnames}"
                ),
            )

        ws = wb["Billable Distribution"]

        # --- Find header row ---
        header_row_num: int | None = None
        col_map: dict[str, int] = {}          # header_name → 1-based column index
        blank_location_cols: list[int] = []   # column indices with blank header after Client

        for row in ws.iter_rows(min_col=1, max_col=ws.max_column):
            row_values = [str(cell.value or "").strip() for cell in row]
            if "Offshore" not in row_values:
                continue

            header_row_num = row[0].row
            client_col: int | None = None

            for cell in row:
                val = str(cell.value or "").strip()
                if val:
                    col_map[val] = cell.column
                    if val == "Client":
                        client_col = cell.column

            if client_col is not None:
                for cell in row:
                    if cell.column > client_col and not str(cell.value or "").strip():
                        blank_location_cols.append(cell.column)
            break

        if header_row_num is None or "Offshore" not in col_map:
            return BillingRow(
                client=client,
                extraction_failed=True,
                failure_reason=f"Could not find 'Offshore'/'Onshore' header row in {excel_path.name}",
            )

        bg_col = col_map.get("Bg category")
        if bg_col is None:
            return BillingRow(
                client=client,
                extraction_failed=True,
                failure_reason=f"'Bg category' column not found in header row of {excel_path.name}",
            )

        # --- Find Total row ---
        total_row_cells: dict[int, object] | None = None
        for row in ws.iter_rows(min_row=header_row_num + 1, min_col=1, max_col=ws.max_column):
            cell_at_bg_col = row[bg_col - 1]
            if str(cell_at_bg_col.value or "").strip() == "Total":
                total_row_cells = {c.column: c for c in row}
                break

        if total_row_cells is None:
            return BillingRow(
                client=client,
                extraction_failed=True,
                failure_reason=f"Could not find 'Total' row in {excel_path.name}",
            )

        # --- Extract values ---
        def _get(col_name: str) -> Decimal:
            col_idx = col_map.get(col_name)
            if col_idx is None:
                return Decimal("0")
            cell = total_row_cells.get(col_idx)
            return _to_decimal(cell.value if cell else None)

        offshore = _get("Offshore")
        onshore = _get("Onshore")
        premier = _get("Premier Services")

        # --- Flag blank-location columns with non-zero totals ---
        flags: list[str] = []
        for col_idx in blank_location_cols:
            cell = total_row_cells.get(col_idx)
            raw = cell.value if cell else None
            val = _to_decimal(raw)
            if val != Decimal("0"):
                # Represent as float string so "15.0" is preserved (openpyxl may return int)
                display = float(val)
                flags.append(
                    f"Blank location column (col {col_idx}) has value {display} in "
                    f"{excel_path.name} — please review this file and fill in manually"
                )

        return BillingRow(
            client=client,
            offshore=offshore,
            onshore=onshore,
            premier_services=premier,
            flags=flags,
        )

    except Exception as exc:  # noqa: BLE001
        return BillingRow(
            client=client,
            extraction_failed=True,
            failure_reason=str(exc),
        )
    finally:
        if wb is not None:
            try:
                wb.close()
            except Exception:
                pass


def write_billing_csv(rows: list[BillingRow], output_dir: Path, start_date: date) -> Path:
    """Write a Litware billing CSV to output_dir. Returns the saved path."""
    filename = f"Litware Billing {start_date.strftime('%B %Y')}.csv"
    path = resolve_unique_path(output_dir / filename)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["INSTITUTE NAME", "Customer Email", "Item A", "Item B", "Item C"])
        for row in rows:
            if row.extraction_failed:
                writer.writerow([row.client, "", "", "", ""])
            else:
                writer.writerow([
                    row.client,
                    "",
                    f"{row.offshore:.2f}",
                    f"{row.onshore:.2f}",
                    f"{row.premier_services:.2f}",
                ])
    return path
