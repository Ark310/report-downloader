# Report Downloader V2.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Excel export + per-report save-location bars + billing CSV extraction to the Report Downloader inside a new `beta/` folder, leaving V2 production untouched.

**Architecture:** Clone the V2 root into `beta/`; all changes live there. Add `download_excel` to `ReportDefinition`, a new `billing.py` module for extraction/CSV, four output-dir fields on `JobSpec`, a refactored results-dropdown helper in `download.py`, and four labelled folder pickers in the GUI.

**Tech Stack:** Python 3.11+, Playwright (sync), Tkinter, openpyxl 3.1+, pywin32, PyInstaller, pytest

---

## File Map

| File | Action | Responsibility |
|---|---|---|
| `beta/report_downloader/reports.py` | Modify | Add `download_excel: bool` to `ReportDefinition` |
| `beta/report_downloader/naming.py` | Modify | Add `ext` param to `build_filename` |
| `beta/report_downloader/billing.py` | Create | `BillingRow`, `extract_billing_data`, `write_billing_csv` |
| `beta/report_downloader/config.py` | Modify | Replace `last_output_folder` with 4 folder fields |
| `beta/report_downloader/validators.py` | Modify | Conditional 4-folder validation |
| `beta/report_downloader/automation/download.py` | Modify | Refactor dropdown helper; add `download_excel_result` |
| `beta/report_downloader/automation/__init__.py` | Modify | Add `download_excel` to Protocol + `PlaywrightAutomation` |
| `beta/report_downloader/worker.py` | Modify | 4-dir `JobSpec`; Excel step + billing trigger in `run_job` |
| `beta/report_downloader/gui.py` | Modify | 4 location bars; `v2.1` title |
| `beta/tests/test_billing.py` | Create | Extraction + CSV tests |
| `beta/tests/test_naming.py` | Modify | `ext` param tests |
| `beta/tests/test_config.py` | Modify | 4-folder round-trip; old-config migration |
| `beta/tests/test_validators.py` | Modify | Conditional folder validation |
| `beta/tests/test_worker.py` | Modify | Updated `_spec`, `FakeAutomation`; Excel + billing tests |
| `beta/requirements.txt` | Modify | Add `openpyxl>=3.1.0` |
| `beta/build.spec` | Modify | Exe name → `ReportDownloaderBeta`; add openpyxl hidden import |

---

### Task 1: Create beta/ workspace

**Files:**
- Create: `beta/` (full copy of V2 root)
- Create: `beta/pytest.ini`
- Modify: `beta/requirements.txt`

- [ ] **Step 1: Copy V2 root into beta/**

Run from the project root:
```powershell
New-Item -ItemType Directory -Path "beta" -Force
Copy-Item -Path "report_downloader" -Destination "beta\report_downloader" -Recurse -Force
Copy-Item -Path "tests" -Destination "beta\tests" -Recurse -Force
Copy-Item -Path "pytest.ini" -Destination "beta\pytest.ini" -Force
Copy-Item -Path "requirements.txt" -Destination "beta\requirements.txt" -Force
Copy-Item -Path "build.spec" -Destination "beta\build.spec" -Force
```

- [ ] **Step 2: Add openpyxl to beta/requirements.txt**

Open `beta/requirements.txt` and append:
```
openpyxl>=3.1.0
```

Install it:
```powershell
pip install "openpyxl>=3.1.0"
```

- [ ] **Step 3: Verify baseline — run existing tests from beta/**

```powershell
cd beta
python -m pytest tests/ -v
```

Expected: all existing V2 tests pass (same tests that pass at root). Fix any import issues before continuing.

- [ ] **Step 4: Commit**

```powershell
cd ..
git add beta/
git commit -m "chore(v2.1): scaffold beta/ workspace from V2 root"
```

---

### Task 2: reports.py — add download_excel field

**Files:**
- Modify: `beta/report_downloader/reports.py`
- Modify: `beta/tests/test_reports.py` (already exists from V2 copy)

- [ ] **Step 1: Write failing tests**

Add to `beta/tests/test_reports.py`:
```python
def test_total_effort_has_download_excel_true():
    assert TOTAL_EFFORT.download_excel is True

def test_momentum_has_download_excel_false():
    assert MOMENTUM.download_excel is False

def test_download_excel_defaults_to_false():
    from report_downloader.reports import ReportDefinition
    rd = ReportDefinition(link_text="X", filename_suffix="X", date_filter_indices=(1,))
    assert rd.download_excel is False
```

- [ ] **Step 2: Run — verify fail**

```powershell
python -m pytest tests/test_reports.py -v
```
Expected: FAIL — `AttributeError: ReportDefinition has no attribute 'download_excel'`

- [ ] **Step 3: Implement**

Replace `beta/report_downloader/reports.py` with:
```python
"""Per-report metadata for the multi-report download workflow."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReportDefinition:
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
```

- [ ] **Step 4: Run — verify pass**

```powershell
python -m pytest tests/test_reports.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add beta/report_downloader/reports.py beta/tests/test_reports.py
git commit -m "feat(v2.1): add download_excel field to ReportDefinition"
```

---

### Task 3: naming.py — add ext parameter

**Files:**
- Modify: `beta/report_downloader/naming.py`
- Modify: `beta/tests/test_naming.py`

- [ ] **Step 1: Write failing tests**

Add to the end of `beta/tests/test_naming.py`:
```python
def test_build_filename_xlsx_extension():
    assert (
        build_filename("Acme Corp", date(2026, 4, 1), ext=".xlsx")
        == "Acme Corp April 2026 Total Effort.xlsx"
    )


def test_build_filename_pdf_is_still_default():
    assert build_filename("Acme Corp", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_xlsx_with_custom_suffix():
    assert (
        build_filename("Beta Inc", date(2026, 4, 1), suffix="Total Effort", ext=".xlsx")
        == "Beta Inc April 2026 Total Effort.xlsx"
    )
```

- [ ] **Step 2: Run — verify fail**

```powershell
python -m pytest tests/test_naming.py -v
```
Expected: FAIL — `TypeError: build_filename() got an unexpected keyword argument 'ext'`

- [ ] **Step 3: Implement**

Replace `beta/report_downloader/naming.py` with:
```python
"""Build the per-report filename and resolve collisions."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def build_filename(
    client: str,
    start_date: date,
    *,
    suffix: str = "Total Effort",
    ext: str = ".pdf",
) -> str:
    cleaned = client.strip()
    if not cleaned:
        raise ValueError("client must not be empty or whitespace")
    cleaned = _ILLEGAL_CHARS.sub("-", cleaned)
    month_name = start_date.strftime("%B")
    return f"{cleaned} {month_name} {start_date.year} {suffix}{ext}"


def resolve_unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    n = 2
    while True:
        candidate = path.with_name(f"{stem} ({n}){suffix}")
        if not candidate.exists():
            return candidate
        n += 1
```

- [ ] **Step 4: Run — verify pass**

```powershell
python -m pytest tests/test_naming.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add beta/report_downloader/naming.py beta/tests/test_naming.py
git commit -m "feat(v2.1): add ext parameter to build_filename for .xlsx support"
```

---

### Task 4: billing.py — BillingRow + extract_billing_data

**Files:**
- Create: `beta/report_downloader/billing.py`
- Create: `beta/tests/test_billing.py`

- [ ] **Step 1: Write failing tests**

Create `beta/tests/test_billing.py`:
```python
"""Tests for billing data extraction from Total Effort Excel files."""
from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from report_downloader.billing import BillingRow, extract_billing_data, write_billing_csv


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_workbook(
    tmp_path: Path,
    offshore: float,
    onshore: float,
    premier: float | None = None,
    blank_col_value: float | None = None,
    filename: str = "test.xlsx",
) -> Path:
    """Create a minimal Billable Distribution workbook for testing."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Billable Distribution"

    headers: list = ["Bg category", "Client", "Offshore", "Onshore"]
    if premier is not None:
        headers.append("Premier Services")
    if blank_col_value is not None:
        headers.append(None)  # blank location column

    ws.append(headers)
    ws.append(["Enhancement", "Acme", offshore, onshore])

    total_row: list = ["Total", "", offshore, onshore]
    if premier is not None:
        total_row.append(premier)
    if blank_col_value is not None:
        total_row.append(blank_col_value)

    ws.append(total_row)

    path = tmp_path / filename
    wb.save(path)
    return path


# ---------------------------------------------------------------------------
# extract_billing_data tests
# ---------------------------------------------------------------------------

def test_extract_happy_path(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=247.33, onshore=48.68)
    row = extract_billing_data(path, "Acme")
    assert not row.extraction_failed
    assert row.offshore == Decimal("247.33")
    assert row.onshore == Decimal("48.68")
    assert row.premier_services == Decimal("0")
    assert row.flags == []


def test_extract_with_premier_services(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0, premier=25.5)
    row = extract_billing_data(path, "Acme")
    assert not row.extraction_failed
    assert row.premier_services == Decimal("25.5")


def test_extract_premier_absent_returns_zero(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0)
    row = extract_billing_data(path, "Acme")
    assert row.premier_services == Decimal("0")


def test_extract_blank_location_flag_when_nonzero(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0, blank_col_value=15.0)
    row = extract_billing_data(path, "Acme")
    assert not row.extraction_failed
    assert len(row.flags) == 1
    assert "blank location" in row.flags[0].lower()
    assert "15.0" in row.flags[0]
    assert "test.xlsx" in row.flags[0]


def test_extract_blank_location_no_flag_when_zero(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=100.0, onshore=50.0, blank_col_value=0.0)
    row = extract_billing_data(path, "Acme")
    assert row.flags == []


def test_extract_missing_sheet_returns_failed(tmp_path: Path):
    wb = openpyxl.Workbook()
    wb.active.title = "Wrong Sheet"
    path = tmp_path / "bad.xlsx"
    wb.save(path)
    row = extract_billing_data(path, "Acme")
    assert row.extraction_failed
    assert "Billable Distribution" in row.failure_reason


def test_extract_missing_total_row_returns_failed(tmp_path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Billable Distribution"
    ws.append(["Bg category", "Client", "Offshore", "Onshore"])
    ws.append(["Enhancement", "Acme", 100.0, 20.0])
    # No "Total" row
    path = tmp_path / "nototal.xlsx"
    wb.save(path)
    row = extract_billing_data(path, "Acme")
    assert row.extraction_failed
    assert "Total" in row.failure_reason


def test_extract_decimal_precision(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=0.1, onshore=0.2)
    row = extract_billing_data(path, "Acme")
    assert row.offshore == Decimal("0.1")
    assert row.onshore == Decimal("0.2")


def test_extract_sets_client_name(tmp_path: Path):
    path = _make_workbook(tmp_path, offshore=10.0, onshore=5.0)
    row = extract_billing_data(path, "Bellows")
    assert row.client == "Bellows"
```

- [ ] **Step 2: Run — verify fail**

```powershell
python -m pytest tests/test_billing.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'report_downloader.billing'`

- [ ] **Step 3: Implement extract_billing_data**

Create `beta/report_downloader/billing.py`:
```python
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
            val = _to_decimal(cell.value if cell else None)
            if val != Decimal("0"):
                flags.append(
                    f"Blank location column (col {col_idx}) has value {val} in "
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
```

- [ ] **Step 4: Run — verify pass**

```powershell
python -m pytest tests/test_billing.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add beta/report_downloader/billing.py beta/tests/test_billing.py
git commit -m "feat(v2.1): add billing.py — BillingRow, extract_billing_data, write_billing_csv"
```

---

### Task 5: billing.py — write_billing_csv tests

**Files:**
- Modify: `beta/tests/test_billing.py`

- [ ] **Step 1: Write failing tests**

Add to `beta/tests/test_billing.py`:
```python
# ---------------------------------------------------------------------------
# write_billing_csv tests
# ---------------------------------------------------------------------------

def test_write_csv_happy_path(tmp_path: Path):
    rows = [
        BillingRow(client="Acme", offshore=Decimal("247.33"), onshore=Decimal("48.68")),
        BillingRow(client="Beta", offshore=Decimal("10.00"), onshore=Decimal("5.00")),
    ]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    assert path.exists()
    records = list(csv.DictReader(path.open(encoding="utf-8")))
    assert records[0]["INSTITUTE NAME"] == "Acme"
    assert records[0]["Item A"] == "247.33"
    assert records[0]["Item B"] == "48.68"
    assert records[0]["Item C"] == "0.00"
    assert records[0]["Customer Email"] == ""
    assert records[1]["INSTITUTE NAME"] == "Beta"


def test_write_csv_failed_client_has_blank_items(tmp_path: Path):
    rows = [
        BillingRow(client="Acme", offshore=Decimal("100.0"), onshore=Decimal("20.0")),
        BillingRow(client="Beta", extraction_failed=True, failure_reason="download failed"),
    ]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    records = list(csv.DictReader(path.open(encoding="utf-8")))
    assert records[1]["INSTITUTE NAME"] == "Beta"
    assert records[1]["Item A"] == ""
    assert records[1]["Item B"] == ""
    assert records[1]["Item C"] == ""


def test_write_csv_collision_appends_number(tmp_path: Path):
    rows = [BillingRow(client="Acme", offshore=Decimal("1.0"), onshore=Decimal("0"))]
    path1 = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    path2 = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    assert path1 != path2
    assert "(2)" in path2.name


def test_write_csv_filename_format(tmp_path: Path):
    rows = [BillingRow(client="X", offshore=Decimal("0"), onshore=Decimal("0"))]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    assert path.name == "Litware Billing April 2026.csv"


def test_write_csv_premier_services_written(tmp_path: Path):
    rows = [BillingRow(client="Acme", offshore=Decimal("100"), onshore=Decimal("50"), premier_services=Decimal("25.50"))]
    path = write_billing_csv(rows, tmp_path, date(2026, 4, 1))
    records = list(csv.DictReader(path.open(encoding="utf-8")))
    assert records[0]["Item C"] == "25.50"
```

- [ ] **Step 2: Run — verify pass** (write_billing_csv is already implemented)

```powershell
python -m pytest tests/test_billing.py -v
```
Expected: all tests PASS.

- [ ] **Step 3: Commit**

```powershell
git add beta/tests/test_billing.py
git commit -m "test(v2.1): add write_billing_csv tests"
```

---

### Task 6: config.py — four output folder fields

**Files:**
- Modify: `beta/report_downloader/config.py`
- Modify: `beta/tests/test_config.py`

- [ ] **Step 1: Write failing tests**

Replace the entire `beta/tests/test_config.py` with:
```python
import json
import sys
from pathlib import Path

import pytest

from report_downloader.config import Config, load, save

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")


def test_save_then_load_roundtrip(tmp_path: Path):
    path = tmp_path / "config.json"
    cfg = Config(
        url="http://example.com/",
        username="alice",
        password="dummy-pass!",
        output_folder_effort_pdf=str(tmp_path / "pdf"),
        output_folder_effort_excel=str(tmp_path / "excel"),
        output_folder_momentum=str(tmp_path / "momentum"),
        output_folder_billing=str(tmp_path / "billing"),
        remember=True,
    )
    save(cfg, path)
    loaded = load(path)
    assert loaded.url == "http://example.com/"
    assert loaded.username == "alice"
    assert loaded.password == "dummy-pass!"
    assert loaded.output_folder_effort_pdf == str(tmp_path / "pdf")
    assert loaded.output_folder_effort_excel == str(tmp_path / "excel")
    assert loaded.output_folder_momentum == str(tmp_path / "momentum")
    assert loaded.output_folder_billing == str(tmp_path / "billing")
    assert loaded.remember is True


def test_save_without_remember_clears_credentials(tmp_path: Path):
    path = tmp_path / "config.json"
    save(
        Config(
            url="http://example.com/",
            username="alice",
            password="dummy-pass!",
            output_folder_effort_pdf=str(tmp_path),
            remember=False,
        ),
        path,
    )
    loaded = load(path)
    assert loaded.url == "http://example.com/"
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.output_folder_effort_pdf == str(tmp_path)
    assert loaded.remember is False


def test_load_missing_file_returns_empty_defaults(tmp_path: Path):
    loaded = load(tmp_path / "does_not_exist.json")
    assert loaded.url == ""
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.output_folder_effort_pdf == ""
    assert loaded.output_folder_effort_excel == ""
    assert loaded.output_folder_momentum == ""
    assert loaded.output_folder_billing == ""
    assert loaded.remember is False


def test_load_corrupt_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("not json at all")
    loaded = load(path)
    assert loaded.url == ""
    assert loaded.output_folder_effort_pdf == ""


def test_load_old_config_without_new_fields_returns_empty_strings(tmp_path: Path):
    """V2 config files only have last_output_folder; new fields default to empty."""
    path = tmp_path / "config.json"
    path.write_text(json.dumps({
        "url": "http://x/",
        "username": "",
        "password_encrypted": "",
        "last_output_folder": "/old/path",
        "remember": False,
    }), encoding="utf-8")
    loaded = load(path)
    assert loaded.output_folder_effort_pdf == ""
    assert loaded.output_folder_effort_excel == ""
    assert loaded.output_folder_momentum == ""
    assert loaded.output_folder_billing == ""
```

- [ ] **Step 2: Run — verify failures**

```powershell
python -m pytest tests/test_config.py -v
```
Expected: FAIL — `TypeError: Config.__init__() got an unexpected keyword argument 'output_folder_effort_pdf'`

- [ ] **Step 3: Implement**

Replace `beta/report_downloader/config.py` with:
```python
"""Persistent config — URL, username, DPAPI-encrypted password, four output folders."""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path

import win32crypt  # type: ignore[import-not-found]


@dataclass
class Config:
    url: str = ""
    username: str = ""
    password: str = ""
    remember: bool = False
    output_folder_effort_pdf: str = ""
    output_folder_effort_excel: str = ""
    output_folder_momentum: str = ""
    output_folder_billing: str = ""


def default_config_path() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    return Path(base) / "ReportDownloader" / "config.json"


def _encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    blob = win32crypt.CryptProtectData(plaintext.encode("utf-8"), None, None, None, None, 0)
    return base64.b64encode(blob).decode("ascii")


def _decrypt(ciphertext_b64: str) -> str:
    if not ciphertext_b64:
        return ""
    blob = base64.b64decode(ciphertext_b64.encode("ascii"))
    _, plaintext = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
    return plaintext.decode("utf-8")


def save(cfg: Config, path: Path | None = None) -> None:
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "url": cfg.url,
        "username": cfg.username if cfg.remember else "",
        "password_encrypted": _encrypt(cfg.password) if cfg.remember else "",
        "remember": cfg.remember,
        "output_folder_effort_pdf": cfg.output_folder_effort_pdf,
        "output_folder_effort_excel": cfg.output_folder_effort_excel,
        "output_folder_momentum": cfg.output_folder_momentum,
        "output_folder_billing": cfg.output_folder_billing,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load(path: Path | None = None) -> Config:
    path = path or default_config_path()
    if not path.exists():
        return Config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return Config()
    try:
        password = _decrypt(raw.get("password_encrypted", ""))
    except Exception:
        password = ""
    return Config(
        url=raw.get("url", ""),
        username=raw.get("username", ""),
        password=password,
        remember=bool(raw.get("remember", False)),
        output_folder_effort_pdf=raw.get("output_folder_effort_pdf", ""),
        output_folder_effort_excel=raw.get("output_folder_effort_excel", ""),
        output_folder_momentum=raw.get("output_folder_momentum", ""),
        output_folder_billing=raw.get("output_folder_billing", ""),
    )
```

- [ ] **Step 4: Run — verify pass**

```powershell
python -m pytest tests/test_config.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add beta/report_downloader/config.py beta/tests/test_config.py
git commit -m "feat(v2.1): replace single output folder with four per-report folder fields in Config"
```

---

### Task 7: validators.py — four-folder conditional validation

**Files:**
- Modify: `beta/report_downloader/validators.py`
- Modify: `beta/tests/test_validators.py`

- [ ] **Step 1: Write failing tests**

Replace the `test_validate_inputs_*` and `validate_output_folder` tests in `beta/tests/test_validators.py`. Keep all existing `test_validate_url_*`, `test_parse_clients_*`, `test_validate_dates_*`, `test_parse_reports_*` tests unchanged. Replace the `validate_output_folder` and `validate_inputs` tests with:

```python
def test_validate_output_folder_accepts_writable(tmp_path: Path):
    from report_downloader.validators import validate_output_folder
    validate_output_folder(str(tmp_path), "Test folder")


def test_validate_output_folder_rejects_missing(tmp_path: Path):
    from report_downloader.validators import validate_output_folder
    with pytest.raises(ValidationError, match="Test folder"):
        validate_output_folder(str(tmp_path / "nope"), "Test folder")


def test_validate_inputs_happy_path_both_reports(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/",
        username="alice",
        password="x",
        clients_raw="Acme, Beta",
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_folder_effort_pdf=str(tmp_path),
        output_folder_effort_excel=str(tmp_path),
        output_folder_momentum=str(tmp_path),
        output_folder_billing=str(tmp_path),
        total_effort=True,
        momentum=True,
    )
    assert clients == ["Acme", "Beta"]


def test_validate_inputs_effort_pdf_required_when_effort_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Total Effort PDF"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf="",
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum=str(tmp_path),
            output_folder_billing=str(tmp_path),
            total_effort=True, momentum=False,
        )


def test_validate_inputs_effort_excel_required_when_effort_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Total Effort Excel"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel="",
            output_folder_momentum=str(tmp_path),
            output_folder_billing=str(tmp_path),
            total_effort=True, momentum=False,
        )


def test_validate_inputs_billing_required_when_effort_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Billing"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum=str(tmp_path),
            output_folder_billing="",
            total_effort=True, momentum=False,
        )


def test_validate_inputs_momentum_required_when_momentum_checked(tmp_path: Path):
    with pytest.raises(ValidationError, match="Momentum"):
        validate_inputs(
            url="http://x/", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum="",
            output_folder_billing=str(tmp_path),
            total_effort=False, momentum=True,
        )


def test_validate_inputs_effort_folders_not_required_when_only_momentum(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/", username="alice", password="x", clients_raw="Acme",
        start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
        output_folder_effort_pdf="",
        output_folder_effort_excel="",
        output_folder_momentum=str(tmp_path),
        output_folder_billing="",
        total_effort=False, momentum=True,
    )
    assert clients == ["Acme"]


def test_validate_inputs_momentum_not_required_when_only_effort(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/", username="alice", password="x", clients_raw="Acme",
        start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
        output_folder_effort_pdf=str(tmp_path),
        output_folder_effort_excel=str(tmp_path),
        output_folder_momentum="",
        output_folder_billing=str(tmp_path),
        total_effort=True, momentum=False,
    )
    assert clients == ["Acme"]


def test_validate_inputs_url_error_raised_first(tmp_path: Path):
    with pytest.raises(ValidationError, match="URL"):
        validate_inputs(
            url="", username="alice", password="x", clients_raw="Acme",
            start_date=date(2026, 4, 1), end_date=date(2026, 4, 30),
            output_folder_effort_pdf=str(tmp_path),
            output_folder_effort_excel=str(tmp_path),
            output_folder_momentum=str(tmp_path),
            output_folder_billing=str(tmp_path),
            total_effort=True, momentum=True,
        )
```

Also update the import line at the top of test_validators.py — remove `validate_output_folder` from the direct imports since we now test it via the module path:
```python
from report_downloader.validators import (
    ValidationError,
    parse_clients,
    parse_reports,
    validate_dates,
    validate_inputs,
    validate_url,
)
```

- [ ] **Step 2: Run — verify failures**

```powershell
python -m pytest tests/test_validators.py -v
```
Expected: FAIL — new tests fail because `validate_inputs` doesn't accept the new params.

- [ ] **Step 3: Implement**

Replace `beta/report_downloader/validators.py` with:
```python
"""Pure-function input validators used by the GUI on Start."""
from __future__ import annotations

import os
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


def parse_clients(raw: str) -> List[str]:
    clients = [c.strip() for c in raw.split(",")]
    clients = [c for c in clients if c]
    if not clients:
        raise ValidationError("clients", "Enter at least one client")
    return clients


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
    clients_raw: str,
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
    clients = parse_clients(clients_raw)
    validate_dates(start_date, end_date)
    if total_effort:
        validate_output_folder(output_folder_effort_pdf, "Total Effort PDF folder")
        validate_output_folder(output_folder_effort_excel, "Total Effort Excel folder")
        validate_output_folder(output_folder_billing, "Billing output folder")
    if momentum:
        validate_output_folder(output_folder_momentum, "Momentum folder")
    return clients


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
```

- [ ] **Step 4: Run — verify pass**

```powershell
python -m pytest tests/test_validators.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add beta/report_downloader/validators.py beta/tests/test_validators.py
git commit -m "feat(v2.1): update validate_inputs for conditional 4-folder validation"
```

---

### Task 8: automation/download.py — refactor dropdown + add download_excel_result

**Files:**
- Modify: `beta/report_downloader/automation/download.py`
- Modify: `beta/tests/test_download.py`

- [ ] **Step 1: Write failing tests**

Add to `beta/tests/test_download.py`:
```python
from report_downloader.automation.download import _pick_xlsx_download


def test_pick_xlsx_prefers_xlsx_extension():
    class FakeDl:
        def __init__(self, name): self.suggested_filename = name
    captured = [FakeDl("report.pdf"), FakeDl("report.xlsx")]
    assert _pick_xlsx_download(captured).suggested_filename == "report.xlsx"


def test_pick_xlsx_falls_back_to_first_when_no_xlsx():
    class FakeDl:
        def __init__(self, name): self.suggested_filename = name
    captured = [FakeDl("report.pdf"), FakeDl("report.csv")]
    assert _pick_xlsx_download(captured).suggested_filename == "report.pdf"


def test_pick_xlsx_accepts_xls_extension():
    class FakeDl:
        def __init__(self, name): self.suggested_filename = name
    captured = [FakeDl("report.pdf"), FakeDl("report.xls")]
    assert _pick_xlsx_download(captured).suggested_filename == "report.xls"
```

- [ ] **Step 2: Run — verify fail**

```powershell
python -m pytest tests/test_download.py -v
```
Expected: FAIL — `ImportError: cannot import name '_pick_xlsx_download'`

- [ ] **Step 3: Implement**

In `beta/report_downloader/automation/download.py`:

**3a.** Add new exception class after `PdfExportFailed`:
```python
class ExcelExportFailed(Exception):
    pass
```

**3b.** Replace `_open_results_dropdown` with a generalised version:
```python
def _open_results_dropdown_for(page: Page, item_text: str, *, timeout_ms: int = 5_000) -> None:
    """Open the Results dropdown and wait for `item_text` to become visible."""
    selector = f"a:has-text('{item_text}')"
    if _first_visible(page, selector) is not None:
        return
    toggle = (
        _first_visible(page, "a.dropdown-toggle:has-text('Results')")
        or _first_visible(page, "button:has-text('Results')")
        or _first_visible(page, "a:has-text('Results')")
    )
    if toggle is None:
        raise PdfExportFailed("Results dropdown toggle not found on the page")
    toggle.click()
    visible_item = _wait_for_any_visible(page, selector, timeout_ms=timeout_ms)
    if visible_item is None:
        raise PdfExportFailed(
            f"Results dropdown did not show '{item_text}' within {timeout_ms // 1000}s"
        )
```

**3c.** Update the existing `_open_results_dropdown` call inside `run_report_and_download` to use the new helper:
```python
# Replace:
_open_results_dropdown(page, timeout_ms=10_000)
# With:
_open_results_dropdown_for(page, "View PDF Result", timeout_ms=10_000)
```

**3d.** Add `_pick_xlsx_download` function (after `_pick_pdf_download`):
```python
def _pick_xlsx_download(captured: list):
    """From captured downloads, prefer .xlsx or .xls; fall back to first."""
    for d in captured:
        try:
            suggested = (d.suggested_filename or "").lower()
        except Exception:
            suggested = ""
        if suggested.endswith(".xlsx") or suggested.endswith(".xls"):
            return d
    return captured[0]
```

**3e.** Add `download_excel_result` function at the end of the file:
```python
def download_excel_result(
    page: Page,
    *,
    client: str,
    start_date: date,
    output_dir: Path,
    filename_suffix: str,
    download_timeout_ms: int = 180_000,
    extra_settle_ms: int = 2_000,
) -> Path:
    """Open the Results dropdown on an already-executed report and download the Excel export.

    The report must already be in a ready state (PDF was just downloaded).
    Does NOT re-execute the report — it only re-opens the dropdown.
    """
    _open_results_dropdown_for(page, "View Excel Result", timeout_ms=10_000)

    excel_item = _first_visible(page, "a:has-text('View Excel Result')")
    if excel_item is None:
        raise ExcelExportFailed("'View Excel Result' option not visible in Results dropdown")

    context = page.context
    captured: list = []
    new_pages: list = []

    def _on_download(dl):
        captured.append(dl)

    def _hook_page(p):
        try:
            p.on("download", _on_download)
        except Exception:
            pass

    def _on_new_page(p):
        new_pages.append(p)
        _hook_page(p)

    for existing in context.pages:
        _hook_page(existing)
    context.on("page", _on_new_page)

    try:
        try:
            excel_item.click()
        except Exception as e:
            raise ExcelExportFailed(f"Click on 'View Excel Result' failed: {e}") from None

        elapsed = 0
        step_ms = 500
        while elapsed < download_timeout_ms and not captured:
            try:
                page.wait_for_timeout(step_ms)
            except Exception:
                break
            elapsed += step_ms

        if not captured:
            raise ExcelExportFailed(
                f"Excel download did not start within {download_timeout_ms // 1000}s."
            )

        try:
            page.wait_for_timeout(extra_settle_ms)
        except Exception:
            pass

        downloaded = _pick_xlsx_download(captured)
        target_name = build_filename(client, start_date, suffix=filename_suffix, ext=".xlsx")
        target_path = resolve_unique_path(output_dir / target_name)

        try:
            downloaded.save_as(target_path)
        except Exception as e:
            raise ExcelExportFailed(f"save_as failed for {target_path.name}: {e}") from None

        try:
            actual = downloaded.path()
            if actual is None or not Path(str(actual)).exists():
                raise ExcelExportFailed(
                    f"Playwright reports download.path() missing for {target_name}"
                )
        except Exception as e:
            if not (target_path.exists() and target_path.stat().st_size > 0):
                raise ExcelExportFailed(
                    f"Download did not complete cleanly for {target_name}: {e}"
                ) from None

        if not target_path.exists():
            raise ExcelExportFailed(f"Saved Excel missing at {target_path}")
        if target_path.stat().st_size == 0:
            try:
                target_path.unlink()
            except Exception:
                pass
            raise ExcelExportFailed(f"Saved Excel is empty (0 bytes) at {target_path.name}")

        for p in new_pages:
            try:
                p.close()
            except Exception:
                pass

        return target_path
    finally:
        try:
            context.remove_listener("page", _on_new_page)
        except Exception:
            pass
        for p in list(context.pages):
            try:
                p.remove_listener("download", _on_download)
            except Exception:
                pass
```

- [ ] **Step 4: Run — verify pass**

```powershell
python -m pytest tests/test_download.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```powershell
git add beta/report_downloader/automation/download.py beta/tests/test_download.py
git commit -m "feat(v2.1): add download_excel_result and refactor results dropdown helper"
```

---

### Task 9: automation/__init__.py — add download_excel

**Files:**
- Modify: `beta/report_downloader/automation/__init__.py`

- [ ] **Step 1: Implement** (no separate unit test needed — covered by worker integration tests in Task 10)

Replace `beta/report_downloader/automation/__init__.py` with:
```python
"""Concrete Automation adapter wiring the four automation modules together."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from report_downloader.automation import browser, download, filters, report


class PlaywrightAutomation:
    """Implements the worker.Automation protocol against Playwright."""

    def launch(self, *, headless: bool, downloads_dir: Path):
        return browser.launch(headless=headless, downloads_dir=downloads_dir)

    def goto(self, page, url: str) -> None:
        page.goto(url, wait_until="load")
        try:
            page.wait_for_load_state("networkidle", timeout=10_000)
        except Exception:
            pass

    def is_login(self, page) -> bool:
        return browser.is_login_screen(page)

    def login(self, page, *, username: str, password: str) -> None:
        browser.login(page, username=username, password=password)

    def open_report(self, context, page, link_text: str):
        return report.open_report(context, page, link_text=link_text)

    def wait_for_ready(self, page) -> None:
        download.wait_for_ready(page)

    def set_client(self, page, client: str) -> None:
        filters.set_client(page, client)

    def set_dates(self, page, start: date, end: date, indices: tuple[int, ...]) -> None:
        filters.set_dates(page, start, end, indices)

    def run_and_download(
        self,
        page,
        *,
        client: str,
        start_date: date,
        output_dir: Path,
        filename_suffix: str,
    ) -> Path:
        return download.run_report_and_download(
            page,
            client=client,
            start_date=start_date,
            output_dir=output_dir,
            filename_suffix=filename_suffix,
        )

    def download_excel(
        self,
        page,
        *,
        client: str,
        start_date: date,
        output_dir: Path,
        filename_suffix: str,
    ) -> Path:
        return download.download_excel_result(
            page,
            client=client,
            start_date=start_date,
            output_dir=output_dir,
            filename_suffix=filename_suffix,
        )

    def disconnect(self, page) -> bool:
        return browser.disconnect(page)

    def close_page(self, page) -> None:
        try:
            page.close()
        except Exception:
            pass
```

- [ ] **Step 2: Commit**

```powershell
git add beta/report_downloader/automation/__init__.py
git commit -m "feat(v2.1): add download_excel to PlaywrightAutomation"
```

---

### Task 10: worker.py — JobSpec + run_job with Excel step + billing

**Files:**
- Modify: `beta/report_downloader/worker.py`
- Modify: `beta/tests/test_worker.py`

- [ ] **Step 1: Write failing tests**

Replace the entire `beta/tests/test_worker.py` with the following. The `_spec` helper and `FakeAutomation` are updated; all existing tests are preserved with the new `output_dir_*` fields; new Excel + billing tests are added at the end.

```python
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


def test_pdf_failed_client_gets_blank_billing_row(tmp_path):
    auto = FakeAutomation(is_login_screen=False, download_failures=["Beta"])
    q: queue.Queue = queue.Queue()
    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, threading.Event())
    billing_files = list(tmp_path.glob("Litware Billing *.csv"))
    assert len(billing_files) == 1
    records = list(csv.DictReader(billing_files[0].open(encoding="utf-8")))
    beta_record = next(r for r in records if r["INSTITUTE NAME"] == "Beta")
    assert beta_record["Item A"] == ""
```

- [ ] **Step 2: Run — verify failures**

```powershell
python -m pytest tests/test_worker.py -v
```
Expected: FAIL — `TypeError: JobSpec.__init__() got an unexpected keyword argument 'output_dir_effort_pdf'` (and other new test failures)

- [ ] **Step 3: Implement worker.py**

Replace `beta/report_downloader/worker.py` with:
```python
"""Background job orchestration. The GUI thread calls run_job() in a worker thread."""
from __future__ import annotations

import tempfile
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Protocol

from report_downloader.billing import BillingRow, extract_billing_data, write_billing_csv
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
                                            log(f"[{client}] {flag}", LogLevel.ERROR)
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
```

- [ ] **Step 4: Run — verify pass**

```powershell
python -m pytest tests/test_worker.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run full suite**

```powershell
python -m pytest tests/ -v
```
Expected: all tests PASS (no regressions across billing, naming, config, validators, worker).

- [ ] **Step 6: Commit**

```powershell
git add beta/report_downloader/worker.py beta/tests/test_worker.py
git commit -m "feat(v2.1): update JobSpec with 4 output dirs; add Excel download + billing CSV generation to run_job"
```

---

### Task 11: gui.py — four location bars + v2.1 title

**Files:**
- Modify: `beta/report_downloader/gui.py`

No unit tests (Tkinter). Verified manually via smoke test at the end.

- [ ] **Step 1: Implement**

Replace `beta/report_downloader/gui.py` with the following. Key changes are: title → `"Report Downloader v2.1"`, single Output folder replaced by `ttk.LabelFrame("Save locations")` with 4 rows, `_load_config`/`_save_config` updated, `_on_start` updated to new `validate_inputs` and `JobSpec` signatures.

```python
"""Tkinter window: inputs, validation, log pane, progress bar."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import filedialog, ttk

from tkcalendar import DateEntry

from report_downloader import config as cfg_mod
from report_downloader.automation import PlaywrightAutomation
from report_downloader.events import (
    LogEvent,
    LogLevel,
    ProgressEvent,
    SummaryEvent,
    drain,
)
from report_downloader.validators import ValidationError, parse_reports, validate_inputs
from report_downloader.worker import JobSpec, run_job


def _previous_month_range(today: date) -> tuple[date, date]:
    first_of_this = today.replace(day=1)
    last_of_prev = first_of_this - timedelta(days=1)
    first_of_prev = last_of_prev.replace(day=1)
    return first_of_prev, last_of_prev


class ReportDownloaderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Report Downloader v2.1")
        root.geometry("820x780")

        self.events: queue.Queue = queue.Queue()
        self.stop_flag = threading.Event()
        self.worker_thread: threading.Thread | None = None

        self._build_ui()
        self._load_config()
        self._poll_events()

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(self.root)
        frm.pack(fill="both", expand=True, padx=10, pady=10)
        frm.columnconfigure(1, weight=1)

        row = 0
        ttk.Label(frm, text="Site URL").grid(row=row, column=0, sticky="e", **pad)
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(frm, textvariable=self.url_var)
        self.url_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        ttk.Label(frm, text="Username").grid(row=row, column=0, sticky="e", **pad)
        self.username_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.username_var).grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        ttk.Label(frm, text="Password").grid(row=row, column=0, sticky="e", **pad)
        self.password_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.password_var, show="•").grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        self.remember_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Remember credentials", variable=self.remember_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        ttk.Label(frm, text="Clients").grid(row=row, column=0, sticky="ne", **pad)
        self.clients_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.clients_var).grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1
        ttk.Label(frm, text="(comma-separated — one PDF per client per selected report)", foreground="#666").grid(
            row=row, column=1, sticky="w", padx=8
        )
        row += 1

        ttk.Label(frm, text="Reports").grid(row=row, column=0, sticky="ne", **pad)
        reports_frame = ttk.Frame(frm)
        reports_frame.grid(row=row, column=1, columnspan=2, sticky="w", **pad)
        self.total_effort_var = tk.BooleanVar(value=True)
        self.momentum_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(reports_frame, text="Total Effort  (Client Time Dashboard V5)", variable=self.total_effort_var).pack(anchor="w")
        ttk.Checkbutton(reports_frame, text="Momentum  (Client Momentum Dashboard V4)", variable=self.momentum_var).pack(anchor="w")
        row += 1

        ttk.Label(frm, text="Start date").grid(row=row, column=0, sticky="e", **pad)
        start_default, end_default = _previous_month_range(date.today())
        self.start_picker = DateEntry(frm, date_pattern="yyyy-mm-dd")
        self.start_picker.set_date(start_default)
        self.start_picker.grid(row=row, column=1, sticky="w", **pad)
        ttk.Label(frm, text="End date").grid(row=row, column=1, sticky="e", padx=200)
        self.end_picker = DateEntry(frm, date_pattern="yyyy-mm-dd")
        self.end_picker.set_date(end_default)
        self.end_picker.grid(row=row, column=2, sticky="w", **pad)
        row += 1

        # --- Save locations ---
        loc_frame = ttk.LabelFrame(frm, text="Save locations")
        loc_frame.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        loc_frame.columnconfigure(1, weight=1)
        row += 1

        folder_rows = [
            ("Total Effort PDF:",   "output_effort_pdf_var"),
            ("Total Effort Excel:", "output_effort_excel_var"),
            ("Momentum:",           "output_momentum_var"),
            ("Billing output:",     "output_billing_var"),
        ]
        for loc_row, (label_text, var_name) in enumerate(folder_rows):
            setattr(self, var_name, tk.StringVar())
            var = getattr(self, var_name)
            ttk.Label(loc_frame, text=label_text).grid(row=loc_row, column=0, sticky="e", **pad)
            ttk.Entry(loc_frame, textvariable=var).grid(row=loc_row, column=1, sticky="we", **pad)
            ttk.Button(
                loc_frame, text="Browse…",
                command=lambda v=var: self._browse_for(v),
            ).grid(row=loc_row, column=2, **pad)

        self.show_browser_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, text="Show browser window", variable=self.show_browser_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        ttk.Separator(frm, orient="horizontal").grid(row=row, column=0, columnspan=3, sticky="we", pady=8)
        row += 1

        self.progress_bar = ttk.Progressbar(frm, mode="determinate", maximum=1)
        self.progress_bar.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        row += 1
        self.progress_report_label = ttk.Label(frm, text="")
        self.progress_report_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)
        row += 1
        self.progress_client_label = ttk.Label(frm, text="Idle")
        self.progress_client_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)
        row += 1

        log_frame = ttk.LabelFrame(frm, text="Progress log")
        log_frame.grid(row=row, column=0, columnspan=3, sticky="nsew", **pad)
        frm.rowconfigure(row, weight=1)
        self.log_text = tk.Text(log_frame, height=12, wrap="word", undo=False)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.tag_config("error", foreground="#a00")
        self._make_log_readonly()
        row += 1

        button_frame = ttk.Frame(frm)
        button_frame.grid(row=row, column=0, columnspan=3, pady=10)
        self.start_btn = ttk.Button(button_frame, text="Start", command=self._on_start)
        self.start_btn.pack(side="left", padx=10)
        self.stop_btn = ttk.Button(button_frame, text="Stop", command=self._on_stop, state="disabled")
        self.stop_btn.pack(side="left", padx=10)
        self.copy_btn = ttk.Button(button_frame, text="Copy log", command=self._copy_log)
        self.copy_btn.pack(side="left", padx=10)
        self.save_log_btn = ttk.Button(button_frame, text="Save log…", command=self._save_log)
        self.save_log_btn.pack(side="left", padx=10)

        self.error_label = ttk.Label(frm, text="", foreground="#a00")
        row += 1
        self.error_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)

    def _load_config(self) -> None:
        try:
            cfg = cfg_mod.load()
        except Exception:
            cfg = cfg_mod.Config()
        self.url_var.set(cfg.url or "http://reports.contoso.example/")
        self.username_var.set(cfg.username)
        self.password_var.set(cfg.password)
        self.remember_var.set(cfg.remember)
        self.output_effort_pdf_var.set(cfg.output_folder_effort_pdf)
        self.output_effort_excel_var.set(cfg.output_folder_effort_excel)
        self.output_momentum_var.set(cfg.output_folder_momentum)
        self.output_billing_var.set(cfg.output_folder_billing)

    def _save_config(self) -> None:
        cfg_mod.save(
            cfg_mod.Config(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                remember=self.remember_var.get(),
                output_folder_effort_pdf=self.output_effort_pdf_var.get(),
                output_folder_effort_excel=self.output_effort_excel_var.get(),
                output_folder_momentum=self.output_momentum_var.get(),
                output_folder_billing=self.output_billing_var.get(),
            )
        )

    def _browse_for(self, var: tk.StringVar) -> None:
        folder = filedialog.askdirectory(initialdir=var.get() or str(Path.home()))
        if folder:
            var.set(folder)

    def _on_start(self) -> None:
        self.error_label.config(text="")
        try:
            clients = validate_inputs(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                clients_raw=self.clients_var.get(),
                start_date=self.start_picker.get_date(),
                end_date=self.end_picker.get_date(),
                output_folder_effort_pdf=self.output_effort_pdf_var.get(),
                output_folder_effort_excel=self.output_effort_excel_var.get(),
                output_folder_momentum=self.output_momentum_var.get(),
                output_folder_billing=self.output_billing_var.get(),
                total_effort=self.total_effort_var.get(),
                momentum=self.momentum_var.get(),
            )
            reports = parse_reports(
                total_effort=self.total_effort_var.get(),
                momentum=self.momentum_var.get(),
            )
        except ValidationError as e:
            self.error_label.config(text=e.message)
            return

        self._save_config()
        self.stop_flag.clear()
        self._clear_log()
        self.progress_bar.config(value=0, maximum=max(len(clients), 1))

        spec = JobSpec(
            url=self.url_var.get(),
            username=self.username_var.get(),
            password=self.password_var.get(),
            clients=clients,
            reports=reports,
            start_date=self.start_picker.get_date(),
            end_date=self.end_picker.get_date(),
            output_dir_effort_pdf=Path(self.output_effort_pdf_var.get()),
            output_dir_effort_excel=Path(self.output_effort_excel_var.get()),
            output_dir_momentum=Path(self.output_momentum_var.get()),
            output_dir_billing=Path(self.output_billing_var.get()),
            headless=not self.show_browser_var.get(),
        )

        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def _target() -> None:
            run_job(spec, PlaywrightAutomation(), self.events, self.stop_flag)

        self.worker_thread = threading.Thread(target=_target, daemon=True)
        self.worker_thread.start()

    def _on_stop(self) -> None:
        self.stop_flag.set()
        self.stop_btn.config(state="disabled")

    def _poll_events(self) -> None:
        for ev in drain(self.events):
            if isinstance(ev, LogEvent):
                self._append_log(ev.message, error=ev.level == LogLevel.ERROR)
            elif isinstance(ev, ProgressEvent):
                self.progress_bar.config(maximum=ev.total, value=ev.current)
                if ev.report_total > 1:
                    self.progress_report_label.config(
                        text=f"Report {ev.report_current} of {ev.report_total} — {ev.report_label}"
                    )
                else:
                    self.progress_report_label.config(text=ev.report_label)
                self.progress_client_label.config(
                    text=f"Org {ev.current} of {ev.total} — {ev.label}"
                )
            elif isinstance(ev, SummaryEvent):
                self._on_done()
        self.root.after(100, self._poll_events)

    def _on_done(self) -> None:
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.progress_report_label.config(text="")
        self.progress_client_label.config(text="Idle")

    def _make_log_readonly(self) -> None:
        def block_edit(event):
            if event.state & 0x4:
                if event.keysym in ("c", "C", "a", "A", "Insert"):
                    return None
                return "break"
            if event.keysym in ("Left", "Right", "Up", "Down", "Home", "End",
                                "Prior", "Next", "Shift_L", "Shift_R",
                                "Control_L", "Control_R"):
                return None
            return "break"

        self.log_text.bind("<Key>", block_edit)
        self.log_text.bind("<<Paste>>", lambda e: "break")
        self.log_text.bind("<<Cut>>", lambda e: "break")

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", "end")

    def _append_log(self, msg: str, *, error: bool = False) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}\n"
        if error:
            self.log_text.insert("end", line, "error")
        else:
            self.log_text.insert("end", line)
        self.log_text.see("end")

    def _copy_log(self) -> None:
        text = self.log_text.get("1.0", "end-1c")
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()

    def _save_log(self) -> None:
        from tkinter import filedialog
        from datetime import datetime as _dt
        default_name = f"report_downloader_{_dt.now():%Y%m%d_%H%M%S}.log"
        path = filedialog.asksaveasfilename(
            defaultextension=".log",
            initialfile=default_name,
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        text = self.log_text.get("1.0", "end-1c")
        Path(path).write_text(text, encoding="utf-8")


def launch_gui() -> None:
    root = tk.Tk()
    ReportDownloaderApp(root)
    root.mainloop()
```

- [ ] **Step 2: Run full suite — verify no regressions**

```powershell
python -m pytest tests/ -v
```
Expected: all tests PASS.

- [ ] **Step 3: Commit**

```powershell
git add beta/report_downloader/gui.py
git commit -m "feat(v2.1): replace single output folder with 4 labelled save-location bars; update title to v2.1"
```

---

### Task 12: build.spec — update exe name + add openpyxl

**Files:**
- Modify: `beta/build.spec`

- [ ] **Step 1: Implement**

Replace `beta/build.spec` with:
```python
# build.spec — PyInstaller spec for Report Downloader v2.1 Beta
import os
import pathlib

PLAYWRIGHT_DIR = pathlib.Path(os.environ["USERPROFILE"]) / "AppData/Local/ms-playwright"

block_cipher = None

a = Analysis(
    ["report_downloader/main.py"],
    pathex=[],
    binaries=[],
    datas=[(str(PLAYWRIGHT_DIR), "ms-playwright")],
    hiddenimports=["tkcalendar", "babel.numbers", "openpyxl", "et_xmlfile"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas,
    name="ReportDownloaderBeta",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
```

- [ ] **Step 2: Run final full test suite**

```powershell
python -m pytest tests/ -v
```
Expected: all tests PASS.

- [ ] **Step 3: Commit**

```powershell
git add beta/build.spec beta/requirements.txt
git commit -m "build(v2.1): update build.spec for ReportDownloaderBeta with openpyxl hidden imports"
```

---

### Manual Smoke Test (after all tasks complete)

- [ ] Launch the app: `python beta/report_downloader/main.py`
- [ ] Verify title bar reads **"Report Downloader v2.1"**
- [ ] Verify four save-location bars appear inside the "Save locations" frame
- [ ] Fill in 2+ clients, check Total Effort only, browse all four folders to real directories
- [ ] Click Start — confirm PDF + Excel saved for each client in their respective folders
- [ ] Confirm `Litware Billing <Month> <Year>.csv` appears in the billing folder with correct Offshore/Onshore values
- [ ] Check any client with blank-location hours produces a WARNING in the log
- [ ] Check Total Effort + Momentum both selected — confirm PDF saved to effort-PDF folder, Momentum PDF to Momentum folder, Excel and billing only for Total Effort

---

## Self-Review Notes

- All types consistent: `output_dir_effort_pdf/excel/momentum/billing` used identically in `JobSpec`, `worker.run_job`, and `gui._on_start`
- `BillingRow.flags` is a list, logged in worker before CSV write — no flag data lost to CSV truncation
- `_open_results_dropdown` removed; `_open_results_dropdown_for` replaces it everywhere — no dead code left
- `validate_output_folder` label param defaults to `"Output folder"` so existing call sites not using a label still work
- Path handling: `Path("")` would not crash validators (rejected as empty string before Path conversion)
- GUI sets `Path(self.output_effort_excel_var.get())` only after `validate_inputs` confirms the string is non-empty and valid — safe
