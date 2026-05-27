# Report Downloader V2.1 — Design Spec

**Date:** 2026-05-26  
**Status:** Approved  
**Branch:** beta/ (clone of V2 root, promoted to root only after explicit user confirmation)

---

## Overview

V2.1 extends the existing dual-report downloader (V2) with three new capabilities:

1. **Excel export for Total Effort** — after the PDF is saved for each client, also download the Excel version of the same executed report.
2. **Per-report save-location bars** — the single "Output folder" field is replaced by four labelled folder pickers, one per output type.
3. **Billing CSV extraction** — after all Excel files are downloaded, extract Offshore / Onshore / Premier Services totals from each file's "Billable Distribution" pivot tab and write a `Litware Billing {Month} {Year}.csv` ready for billing workflows.

Everything is developed inside a new `beta/` folder (a full copy of the current V2 production code). The built exe is `ReportDownloaderBeta.exe`. Promotion to the project root happens only when the user explicitly confirms; at that point V2 is archived under `old/retired versions/v2/`.

---

## Workspace Layout

```
Report Downloader/
├── report_downloader/          # V2 production (untouched during V2.1 development)
├── tests/                      # V2 production tests (untouched)
├── beta/                       # V2.1 development workspace  ← all changes here
│   ├── report_downloader/
│   │   ├── automation/
│   │   │   ├── __init__.py     # modified: add download_excel method
│   │   │   ├── browser.py      # unchanged
│   │   │   ├── download.py     # modified: add download_excel_result()
│   │   │   ├── filters.py      # unchanged
│   │   │   └── report.py       # unchanged
│   │   ├── billing.py          # NEW: extraction + CSV generation
│   │   ├── config.py           # modified: 4 output folder fields
│   │   ├── events.py           # unchanged
│   │   ├── gui.py              # modified: 4 location bars, v2.1 title
│   │   ├── main.py             # unchanged
│   │   ├── naming.py           # modified: ext parameter
│   │   ├── reports.py          # modified: download_excel field
│   │   ├── validators.py       # modified: 4-folder validation
│   │   └── worker.py           # modified: Excel step + billing trigger
│   ├── tests/
│   │   ├── test_billing.py     # NEW
│   │   ├── test_config.py      # extended: 4-folder round-trip
│   │   ├── test_naming.py      # extended: xlsx extension
│   │   ├── test_validators.py  # extended: 4-folder rules
│   │   └── test_worker.py      # extended: Excel + billing flow
│   └── build.spec              # ReportDownloaderBeta.exe
├── old/
│   └── retired versions/
│       └── v1/
└── docs/superpowers/specs/
    └── 2026-05-26-report-downloader-v2.1-design.md  ← this file
```

---

## Module-by-Module Design

### `reports.py` — ReportDefinition extended

```python
@dataclass(frozen=True)
class ReportDefinition:
    link_text: str
    filename_suffix: str
    date_filter_indices: tuple[int, ...]
    download_excel: bool = False   # NEW

TOTAL_EFFORT = ReportDefinition(
    link_text="Client Time Dashboard V5",
    filename_suffix="Total Effort",
    date_filter_indices=(1, 2),
    download_excel=True,           # Excel download enabled for this report only
)

MOMENTUM = ReportDefinition(
    link_text="Client Momentum Dashboard V4",
    filename_suffix="Momentum",
    date_filter_indices=(4,),
    download_excel=False,
)
```

---

### `naming.py` — extension parameter

`build_filename` gains an optional `ext` parameter (default `".pdf"`):

```python
def build_filename(client, start_date, *, suffix="Total Effort", ext=".pdf") -> str:
    ...
    return f"{cleaned} {month_name} {start_date.year} {suffix}{ext}"
```

Callers pass `ext=".xlsx"` when building the Excel filename. `resolve_unique_path` is unchanged.

---

### `config.py` — four output folders

Old `last_output_folder` field replaced with four independent fields:

```python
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
```

All four are encrypted/decrypted through the existing DPAPI pipeline. Loading an old config that lacks these keys returns empty strings (graceful migration).

---

### `validators.py` — four-folder validation

`validate_inputs` receives four folder paths plus the two checkbox states. Folder validation is conditional:

- `output_folder_effort_pdf` and `output_folder_effort_excel` and `output_folder_billing` → required only when `total_effort=True`
- `output_folder_momentum` → required only when `momentum=True`

Each path that is required must be non-empty, exist on disk, and be writable.

---

### `gui.py` — four location bars + version title

**Title:** `"Report Downloader v2.1"`

The single Output folder row is replaced by four labelled rows inside a `ttk.LabelFrame("Save locations")`:

```
┌─ Save locations ─────────────────────────────────────────────────┐
│ Total Effort PDF:   [_________________________] [Browse…]         │
│ Total Effort Excel: [_________________________] [Browse…]         │
│ Momentum:           [_________________________] [Browse…]         │
│ Billing output:     [_________________________] [Browse…]         │
└──────────────────────────────────────────────────────────────────┘
```

Each entry has its own `tk.StringVar` and Browse handler. `_load_config` / `_save_config` read/write all four fields. `JobSpec` is constructed with `output_dir_effort_pdf`, `output_dir_effort_excel`, `output_dir_momentum`, `output_dir_billing`.

---

### `automation/download.py` — Excel download function

New public function added alongside `run_report_and_download`:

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
```

**Behaviour:**
1. The report has already executed and the PDF was just saved. The page is in ready state.
2. `_open_results_dropdown_for(page, item_text="View Excel Result")` — a generalised version of the existing `_open_results_dropdown` that accepts the target menu item text.
3. Clicks "View Excel Result".
4. Uses the same download-capture infrastructure (`context.on("page", ...)`, `context.on("download", ...)`) as the PDF path.
5. Prefers a captured file whose suggested filename ends with `.xlsx`; falls back to first capture.
6. Saves using `build_filename(client, start_date, suffix=filename_suffix, ext=".xlsx")` + `resolve_unique_path`.
7. Verifies file exists and is non-empty before returning path.

The existing `_open_results_dropdown` is refactored into `_open_results_dropdown_for(page, item_text, *, timeout_ms)` so both PDF and Excel paths use the same logic.

**New exception:** `ExcelExportFailed(Exception)` — parallel to `PdfExportFailed`.

---

### `automation/__init__.py` — Protocol extended

```python
class Automation(Protocol):
    ...
    def download_excel(
        self,
        page,
        *,
        client: str,
        start_date: date,
        output_dir: Path,
        filename_suffix: str,
    ) -> Path: ...
```

`PlaywrightAutomation.download_excel` delegates to `download_excel_result`.

---

### `worker.py` — Excel step + billing trigger

**`JobSpec` gains four output dirs:**

```python
@dataclass
class JobSpec:
    ...
    output_dir_effort_pdf: Path
    output_dir_effort_excel: Path
    output_dir_momentum: Path
    output_dir_billing: Path
```

**Worker loop changes (Total Effort client loop):**

```
for each client:
    run_and_download(PDF)          ← existing
    if report.download_excel:
        download_excel(Excel)      ← new; path stored in excel_paths[client]
        on failure: log ERROR, store failure_reason in excel_failures[client], continue

after client loop, if report.download_excel:
    billing_rows = extract_all(excel_paths, excel_failures)   ← new
    path = write_billing_csv(billing_rows, billing_output_dir, start_date)
    log(f"Billing CSV saved: {path.name}")
    if any flags:
        log each flag as WARNING
```

`run_and_download` signature is unchanged — it still takes `output_dir` (mapped to the PDF dir by the worker).

**Output dir routing in worker:**

```python
pdf_dir = spec.output_dir_effort_pdf if report is TOTAL_EFFORT else spec.output_dir_momentum
```

---

### `billing.py` — NEW module

#### Data types

```python
from dataclasses import dataclass, field
from decimal import Decimal

@dataclass
class BillingRow:
    client: str
    offshore: Decimal = Decimal("0")
    onshore: Decimal = Decimal("0")
    premier_services: Decimal = Decimal("0")
    flags: list[str] = field(default_factory=list)
    extraction_failed: bool = False
    failure_reason: str = ""
```

#### `extract_billing_data(excel_path, client) -> BillingRow`

Algorithm:
1. Open workbook with `openpyxl.load_workbook(path, data_only=True)`.
2. Locate sheet `"Billable Distribution"` — raise `ValueError` if absent.
3. Scan rows until a row is found that contains both `"Offshore"` and `"Onshore"` cell values — this is the **header row**. Iterate over ALL cells in this row (not just non-blank ones). Build `col_map: dict[str, int]` mapping non-blank header name → 1-based column index. Separately record `blank_location_cols: list[int]` — column indices of cells in the header row whose value is blank AND whose column index is **strictly greater than** `col_map["Client"]` (i.e., cells in the Location group that have no label).
4. The blank-location column indices from step 3 are used in step 7 to check the Total row for unlabelled values.
5. Scan rows below the header row for a row where the **Bg-category column** (`col_map["Bg category"]`) contains the value `"Total"` — this is the **Total row**.
6. Extract values at `col_map["Offshore"]`, `col_map.get("Onshore")`, `col_map.get("Premier Services")`. Convert to `Decimal`, default `Decimal("0")` for absent columns or null cells.
7. For each blank-location column: if the value in the Total row is non-zero, append to `flags`: `f"Blank location column (col {idx}) has value {val} — please review {excel_path.name} and fill in manually"`.
8. Return `BillingRow`.

Error handling: any exception during extraction → return `BillingRow(client=client, extraction_failed=True, failure_reason=str(e))`.

#### `write_billing_csv(rows, output_dir, start_date) -> Path`

1. Derive filename: `f"Litware Billing {start_date.strftime('%B %Y')}.csv"`.
2. Apply `resolve_unique_path` for collision avoidance.
3. Write CSV with headers: `INSTITUTE NAME,Customer Email,Item A,Item B,Item C`.
4. For each row:
   - Normal row: `client,"",offshore,onshore,premier_services` (2 decimal places).
   - Failed/flagged extraction row: `client,"","","",""` — the failure/flag is in the log, not the CSV cell (keeps the file clean for billing import).
5. Return saved path.

**Precision:** All arithmetic uses `Decimal` from string representations of cell values (not float) to avoid IEEE 754 rounding.

---

## Data Flow

```
GUI
 └─► validate (4 folders, checkboxes)
      └─► JobSpec (4 output dirs)
           └─► worker.run_job()
                ├─► [Total Effort loop]
                │    ├─► run_and_download(PDF → effort_pdf_dir)
                │    └─► download_excel(Excel → effort_excel_dir)   [if download_excel=True]
                │         └─► excel_paths[client] = path
                ├─► extract_billing_data(excel_paths)               [after loop]
                │    └─► BillingRow per client
                └─► write_billing_csv(rows → billing_dir)
                     └─► Litware Billing Month Year.csv
```

---

## Error Handling

| Scenario | Behaviour |
|---|---|
| Excel download fails for a client | LOG ERROR, store failure; PDF already saved is kept; continue next client |
| Excel extraction fails (bad sheet, missing Total row, etc.) | LOG ERROR; include client row in billing CSV with blank values |
| Blank-location hours found | LOG WARNING per file; value excluded from totals; note to fill manually |
| Billing CSV output dir not writable | LOG ERROR after all downloads; PDF/Excel files already saved are unaffected |
| Premier Services column absent | Value = 0; no flag |
| Entire Total Effort report loop fails (report not opened) | Billing CSV not generated; logged clearly |

---

## Testing Strategy

### `test_billing.py` (new, ~15 tests)

| Test | Scenario |
|---|---|
| `test_extract_happy_path` | Offshore=247.33, Onshore=48.68, no Premier |
| `test_extract_with_premier_services` | Premier Services column present |
| `test_extract_premier_absent_returns_zero` | Column absent → 0 |
| `test_extract_blank_location_flag` | Blank-header column with non-zero Total value → flag |
| `test_extract_blank_location_zero_no_flag` | Blank-header column with zero value → no flag |
| `test_extract_missing_sheet` | No "Billable Distribution" tab → extraction_failed=True |
| `test_extract_missing_total_row` | No "Total" row → extraction_failed=True |
| `test_extract_decimal_precision` | Values from string → Decimal, no float drift |
| `test_write_csv_happy_path` | Normal rows written correctly |
| `test_write_csv_failed_client` | Failed row has blank Item A/B/C |
| `test_write_csv_collision` | Existing file → appends (2) |
| `test_write_csv_filename_format` | "Litware Billing April 2026.csv" from date |

### Extended tests

| File | New tests |
|---|---|
| `test_naming.py` | `ext=".xlsx"` produces correct filename |
| `test_validators.py` | Effort folders required when effort=True; momentum folder required when momentum=True; billing folder required when effort=True; all folders optional when their report is unchecked |
| `test_worker.py` | Excel step called after PDF for Total Effort; billing called after Total Effort loop; billing skipped when Total Effort not in reports; failed Excel → failure_reason in billing row |
| `test_config.py` | All 4 new fields round-trip through DPAPI; old config missing new fields loads with empty strings |

---

## Build

`beta/build.spec` produces `ReportDownloaderBeta.exe` (same PyInstaller config as V2 Beta, console disabled). `openpyxl` is added to `requirements.txt` and included in hidden imports if needed.

---

## Promotion Checklist (not for V2.1 development phase)

- [ ] All tests pass in `beta/`
- [ ] Manual smoke test: download PDF + Excel for 2+ clients, verify billing CSV values
- [ ] User explicitly confirms promotion
- [ ] Archive V2 root to `old/retired versions/v2/`
- [ ] Copy `beta/report_downloader/` → `report_downloader/` at root
- [ ] Copy `beta/tests/` → `tests/`
- [ ] Update `build.spec` at root: exe name → `ReportDownloader.exe`
- [ ] Delete `beta/`
- [ ] Rebuild and smoke test
