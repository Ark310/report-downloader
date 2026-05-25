# Report Downloader V2 — Momentum report addition

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend the V1 Report Downloader to also download Client Momentum Dashboard V4 ("Momentum"), with a GUI that lets the user run either report or both sequentially. All work happens under a new `beta/` folder that is a literal copy of V1; V1 stays runnable until the user explicitly approves merge.

**Architecture:** A `ReportDefinition` dataclass captures per-report differences (link text, filename suffix, which `<n>_Value_*` date inputs to fill). The worker gains an outer "for report in reports" loop; the inner per-client loop is unchanged. Login + disconnect happen once for the whole run.

**Tech Stack:** Python 3.11+, Playwright (sync, Chromium), Tkinter + tkcalendar, pywin32 (DPAPI), pytest, PyInstaller — all carried over from V1.

**Spec:** `docs/superpowers/specs/2026-05-25-report-downloader-v2-momentum-design.md`

---

## File map (under `beta/`)

```
beta/
├── report_downloader/
│   ├── main.py                # unchanged from V1
│   ├── gui.py                 # MODIFIED: Reports checkboxes + 2-line progress
│   ├── worker.py              # MODIFIED: outer report loop, updated Protocol
│   ├── reports.py             # NEW: ReportDefinition + TOTAL_EFFORT, MOMENTUM
│   ├── naming.py              # MODIFIED: suffix parameter (default "Total Effort")
│   ├── events.py              # MODIFIED: ProgressEvent gains report_* fields
│   ├── validators.py          # MODIFIED: parse_reports + at-least-one rule
│   ├── config.py              # unchanged from V1
│   └── automation/
│       ├── __init__.py        # MODIFIED: adapter passes link_text, indices, suffix
│       ├── browser.py         # unchanged from V1
│       ├── report.py          # MODIFIED: open_report takes link_text param
│       ├── filters.py         # MODIFIED: set_dates(indices); old helpers removed
│       └── download.py        # MODIFIED: run_report_and_download takes suffix
├── tests/
│   ├── test_reports.py        # NEW
│   ├── test_naming.py         # MODIFIED: tests for suffix kwarg
│   ├── test_events.py         # MODIFIED: tests for new ProgressEvent fields
│   ├── test_validators.py     # MODIFIED: tests for parse_reports
│   ├── test_worker.py         # MODIFIED: FakeAutomation tracks reports; new scenarios
│   ├── test_filters.py        # unchanged (still tests _by_id only)
│   ├── test_download.py       # unchanged
│   └── test_config.py         # unchanged
├── scripts/
│   ├── qa_full_flow.py        # MODIFIED: prompts which reports to test
│   └── probe_login.py         # unchanged
├── build.spec                 # MODIFIED: exe name → ReportDownloaderBeta
├── BUILD.md                   # MODIFIED: beta build notes
├── README.md                  # MODIFIED: documents the dual-report behaviour
├── requirements.txt           # unchanged
└── .gitignore                 # unchanged
```

V1 at the project root is **not** touched.

---

## Task 1: Copy V1 into `beta/`

**Files:** the entire `report_downloader/`, `tests/`, `scripts/`, plus `build.spec`, `BUILD.md`, `README.md`, `requirements.txt`, `.gitignore` — all duplicated.

- [ ] **Step 1: Create the beta directory tree by copying V1**

```powershell
Copy-Item -Recurse -Path report_downloader -Destination beta\report_downloader
Copy-Item -Recurse -Path tests -Destination beta\tests
Copy-Item -Recurse -Path scripts -Destination beta\scripts
Copy-Item -Path build.spec -Destination beta\build.spec
Copy-Item -Path BUILD.md -Destination beta\BUILD.md
Copy-Item -Path README.md -Destination beta\README.md
Copy-Item -Path requirements.txt -Destination beta\requirements.txt
Copy-Item -Path .gitignore -Destination beta\.gitignore
```

- [ ] **Step 2: Verify the copy by running V1's test suite from inside beta/**

The beta copy must pass the same 52 tests V1 passes before we start modifying anything. This proves the copy was clean.

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests -q
```

Expected: `52 passed`.

- [ ] **Step 3: Verify the beta GUI still launches**

```powershell
$env:PYTHONPATH = "beta"; .\.venv\Scripts\python.exe -c "import tkinter as tk; from report_downloader.gui import ReportDownloaderApp; r = tk.Tk(); r.withdraw(); app = ReportDownloaderApp(r); r.update(); r.destroy(); print('ok')"
```

Expected: `ok`.

- [ ] **Step 4: Commit the verbatim copy**

```bash
git add beta/
git commit -m "chore(beta): copy V1 into beta/ as starting point for V2"
```

This is the baseline commit. Every subsequent V2 change is a diff on top of this.

---

## Task 2: `reports.py` — ReportDefinition dataclass

**Files:**
- Create: `beta/report_downloader/reports.py`
- Test: `beta/tests/test_reports.py`

Pure-data module; no Playwright dependency. Defines the two reports.

- [ ] **Step 1: Write the failing test**

Create `beta/tests/test_reports.py`:

```python
from dataclasses import FrozenInstanceError

import pytest

from report_downloader.reports import (
    ALL_REPORTS,
    MOMENTUM,
    TOTAL_EFFORT,
    ReportDefinition,
)


def test_total_effort_fields():
    assert TOTAL_EFFORT.link_text == "Client Time Dashboard V5"
    assert TOTAL_EFFORT.filename_suffix == "Total Effort"
    assert TOTAL_EFFORT.date_filter_indices == (1, 2)


def test_momentum_fields():
    assert MOMENTUM.link_text == "Client Momentum Dashboard V4"
    assert MOMENTUM.filename_suffix == "Momentum"
    assert MOMENTUM.date_filter_indices == (4,)


def test_all_reports_in_display_order():
    assert ALL_REPORTS == (TOTAL_EFFORT, MOMENTUM)


def test_report_definition_is_frozen():
    with pytest.raises(FrozenInstanceError):
        TOTAL_EFFORT.filename_suffix = "Mutated"  # type: ignore[misc]


def test_report_definition_unique_by_value():
    assert TOTAL_EFFORT != MOMENTUM
```

- [ ] **Step 2: Run test, confirm it fails**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_reports.py -v
```

Expected: 5 fail with `ModuleNotFoundError: No module named 'report_downloader.reports'`.

- [ ] **Step 3: Implement `beta/report_downloader/reports.py`**

```python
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
    """

    link_text: str
    filename_suffix: str
    date_filter_indices: tuple[int, ...]


TOTAL_EFFORT = ReportDefinition(
    link_text="Client Time Dashboard V5",
    filename_suffix="Total Effort",
    date_filter_indices=(1, 2),
)

MOMENTUM = ReportDefinition(
    link_text="Client Momentum Dashboard V4",
    filename_suffix="Momentum",
    date_filter_indices=(4,),
)


ALL_REPORTS: tuple[ReportDefinition, ...] = (TOTAL_EFFORT, MOMENTUM)
```

- [ ] **Step 4: Run test, confirm pass**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_reports.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add beta/report_downloader/reports.py beta/tests/test_reports.py
git commit -m "feat(reports): ReportDefinition with TOTAL_EFFORT + MOMENTUM"
```

---

## Task 3: `naming.py` — suffix parameter

**Files:**
- Modify: `beta/report_downloader/naming.py`
- Modify: `beta/tests/test_naming.py`

Adds an optional `suffix` keyword. Default keeps V1's behaviour, so existing tests pass.

- [ ] **Step 1: Add the failing tests**

Edit `beta/tests/test_naming.py`. Append these tests at the end of the file (do NOT touch existing tests):

```python
def test_build_filename_default_suffix_is_total_effort():
    # Sanity check: default behaviour unchanged from V1.
    assert build_filename("Acme Corp", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_accepts_momentum_suffix():
    assert (
        build_filename("Acme Corp", date(2026, 4, 1), suffix="Momentum")
        == "Acme Corp April 2026 Momentum.pdf"
    )


def test_build_filename_accepts_arbitrary_suffix():
    assert (
        build_filename("Acme Corp", date(2026, 4, 1), suffix="Quarterly Roll-Up")
        == "Acme Corp April 2026 Quarterly Roll-Up.pdf"
    )


def test_build_filename_strips_client_with_custom_suffix():
    assert (
        build_filename("  Beta  ", date(2026, 4, 1), suffix="Momentum")
        == "Beta April 2026 Momentum.pdf"
    )
```

- [ ] **Step 2: Run tests, confirm new ones fail**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_naming.py -v
```

Expected: `test_build_filename_accepts_momentum_suffix`, `test_build_filename_accepts_arbitrary_suffix`, and `test_build_filename_strips_client_with_custom_suffix` fail with `TypeError: build_filename() got an unexpected keyword argument 'suffix'`. The default-suffix one passes already (no signature change).

- [ ] **Step 3: Update `beta/report_downloader/naming.py`**

Replace the existing `build_filename` definition (keep the module docstring, imports, regex, and `resolve_unique_path` untouched):

```python
def build_filename(
    client: str,
    start_date: date,
    *,
    suffix: str = "Total Effort",
) -> str:
    cleaned = client.strip()
    if not cleaned:
        raise ValueError("client must not be empty or whitespace")
    cleaned = _ILLEGAL_CHARS.sub("-", cleaned)
    month_name = start_date.strftime("%B")
    return f"{cleaned} {month_name} {start_date.year} {suffix}.pdf"
```

- [ ] **Step 4: Run all naming tests, confirm pass**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_naming.py -v
```

Expected: 13 passed (9 original + 4 new).

- [ ] **Step 5: Commit**

```bash
git add beta/report_downloader/naming.py beta/tests/test_naming.py
git commit -m "feat(naming): suffix parameter on build_filename"
```

---

## Task 4: `events.py` — extended ProgressEvent

**Files:**
- Modify: `beta/report_downloader/events.py`
- Modify: `beta/tests/test_events.py`

`ProgressEvent` gains three optional fields describing which report we're on. Defaults keep V1 tests passing.

- [ ] **Step 1: Add the failing tests**

Append to `beta/tests/test_events.py`:

```python
def test_progress_event_report_fields_default_to_single_report():
    e = ProgressEvent(current=1, total=3, label="Acme")
    assert e.report_current == 1
    assert e.report_total == 1
    assert e.report_label == ""


def test_progress_event_with_explicit_report_fields():
    e = ProgressEvent(
        current=2, total=3, label="Northwind",
        report_current=2, report_total=2, report_label="Momentum",
    )
    assert e.current == 2
    assert e.total == 3
    assert e.label == "Northwind"
    assert e.report_current == 2
    assert e.report_total == 2
    assert e.report_label == "Momentum"
```

- [ ] **Step 2: Run tests, confirm new ones fail**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_events.py -v
```

Expected: the two new tests fail with `AttributeError: 'ProgressEvent' object has no attribute 'report_current'`.

- [ ] **Step 3: Update `beta/report_downloader/events.py`**

Replace the existing `ProgressEvent` dataclass with:

```python
@dataclass
class ProgressEvent:
    current: int
    total: int
    label: str
    report_current: int = 1
    report_total: int = 1
    report_label: str = ""
```

- [ ] **Step 4: Run tests, confirm pass**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_events.py -v
```

Expected: 8 passed (6 original + 2 new).

- [ ] **Step 5: Commit**

```bash
git add beta/report_downloader/events.py beta/tests/test_events.py
git commit -m "feat(events): ProgressEvent grows report_current/total/label fields"
```

---

## Task 5: `validators.py` — `parse_reports` and at-least-one rule

**Files:**
- Modify: `beta/report_downloader/validators.py`
- Modify: `beta/tests/test_validators.py`

Pure function the GUI calls to translate two booleans into a `List[ReportDefinition]`.

- [ ] **Step 1: Add the failing tests**

Append to `beta/tests/test_validators.py`:

```python
from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
from report_downloader.validators import parse_reports


def test_parse_reports_both_checked():
    assert parse_reports(total_effort=True, momentum=True) == [TOTAL_EFFORT, MOMENTUM]


def test_parse_reports_total_effort_only():
    assert parse_reports(total_effort=True, momentum=False) == [TOTAL_EFFORT]


def test_parse_reports_momentum_only():
    assert parse_reports(total_effort=False, momentum=True) == [MOMENTUM]


def test_parse_reports_neither_raises():
    with pytest.raises(ValidationError, match="report"):
        parse_reports(total_effort=False, momentum=False)


def test_parse_reports_preserves_display_order():
    # Order is fixed: Total Effort first, Momentum second, regardless of how arguments are spelled
    result = parse_reports(momentum=True, total_effort=True)
    assert result[0] is TOTAL_EFFORT
    assert result[1] is MOMENTUM
```

- [ ] **Step 2: Run tests, confirm new ones fail**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_validators.py -v
```

Expected: 5 fail with `ImportError: cannot import name 'parse_reports'`.

- [ ] **Step 3: Update `beta/report_downloader/validators.py`**

Append at the end of the file (do NOT touch existing functions):

```python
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
```

The forward-reference quotes around `"ReportDefinition"` avoid a top-level import cycle (`reports.py` itself never imports `validators`, but keeping validators import-light is the existing convention).

- [ ] **Step 4: Run tests, confirm pass**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_validators.py -v
```

Expected: 18 passed (13 original + 5 new).

- [ ] **Step 5: Commit**

```bash
git add beta/report_downloader/validators.py beta/tests/test_validators.py
git commit -m "feat(validators): parse_reports — at-least-one rule, display-order output"
```

---

## Task 6: `automation/filters.py` — `set_dates(indices)`; remove old helpers

**Files:**
- Modify: `beta/report_downloader/automation/filters.py`

Worker no longer calls `set_task_date` / `set_approval_date` — those V1 helpers are removed. The new `set_dates(page, start, end, indices)` iterates the indices and uses the existing `_by_id` and `_fill_date` helpers.

- [ ] **Step 1: Edit `beta/report_downloader/automation/filters.py`**

Delete the existing `set_task_date` and `set_approval_date` functions (the last two functions in the file) and the related private constants `_TASK_DATE_START_ID`, `_TASK_DATE_END_ID`, `_APPROVAL_DATE_START_ID`, `_APPROVAL_DATE_END_ID`.

Add this new public function in their place:

```python
def set_dates(
    page: Page,
    start: date,
    end: date,
    indices: tuple[int, ...],
    *,
    timeout_ms: int = 10_000,
) -> None:
    """Fill the start/end date inputs for each filter index given.

    For each index `i`, fills <i>_Value_1 (start) and <i>_Value_2 (end). The
    site numbers filter columns left-to-right starting at 0; the Client filter
    is at index 0. Date filters live wherever the report puts them, e.g.
    TASK DATE at index 1 and APPROVAL DATE at index 2 in 'Client Time
    Dashboard V5', or Event Date at index 4 in 'Client Momentum Dashboard V4'.
    """
    start_str = _format_date(start)
    end_str = _format_date(end)
    for i in indices:
        _fill_date(page, f"{i}_Value_1", start_str, timeout_ms=timeout_ms)
        _fill_date(page, f"{i}_Value_2", end_str, timeout_ms=timeout_ms)
```

- [ ] **Step 2: Confirm the file imports cleanly and the new function exists**

```powershell
.\.venv\Scripts\python.exe -c "from report_downloader.automation.filters import set_client, set_dates, ClientNotFound; print('ok')"
```

(From the beta directory, with `$env:PYTHONPATH = 'beta'` set, or with the venv's working directory at `beta\`. The maintainer's shell already has PYTHONPATH set when running probe scripts.)

The cleanest in this codebase: run from project root with `$env:PYTHONPATH = "beta"`:

```powershell
$env:PYTHONPATH = "beta"; .\.venv\Scripts\python.exe -c "from report_downloader.automation.filters import set_client, set_dates, ClientNotFound; print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Verify the existing `_by_id` unit tests still pass**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_filters.py -v
```

Expected: 4 passed (unchanged from V1 — those tests cover only `_by_id`, which is unmodified).

- [ ] **Step 4: Commit**

```bash
git add beta/report_downloader/automation/filters.py
git commit -m "refactor(filters): set_dates(indices) replaces set_task_date/set_approval_date"
```

---

## Task 7: `automation/report.py` — `open_report(link_text)`

**Files:**
- Modify: `beta/report_downloader/automation/report.py`

`open_report` no longer hardcodes the report name; the caller passes it. The Reports-sidebar click logic and waits are unchanged.

- [ ] **Step 1: Edit `beta/report_downloader/automation/report.py`**

Replace the entire file body (everything below the module docstring and imports) with:

```python
"""Find and open a named report from the post-login report list.

After login the user lands on a default panel (e.g. Personal items). To
reach the report list we may need to click the left-sidebar 'Reports' nav
item first. We try that lazily — only if the report link isn't already
visible — so re-entering the page on later runs is also handled.
"""
from __future__ import annotations

from playwright.sync_api import BrowserContext, Page


class ReportNotFound(Exception):
    pass


_REPORTS_NAV_SELECTORS = (
    'a:text-is("Reports")',
    'a:has-text("Reports"):not(:has-text("Common")):not(:has-text("My"))',
    'li > a:has-text("Reports")',
    '[data-target]:has-text("Reports")',
    '[role="tab"]:text-is("Reports")',
)


def _try_open_reports_panel(page: Page, *, timeout_ms: int = 5_000) -> bool:
    for sel in _REPORTS_NAV_SELECTORS:
        try:
            loc = page.locator(sel)
            n = loc.count()
            for i in range(n):
                item = loc.nth(i)
                try:
                    if item.is_visible(timeout=500):
                        item.click(timeout=timeout_ms)
                        return True
                except Exception:
                    continue
        except Exception:
            continue
    return False


def _wait_for_report_link_visible(page: Page, link_text: str, *, timeout_ms: int) -> bool:
    elapsed = 0
    step_ms = 500
    selector = f"a:has-text('{link_text}')"
    while elapsed < timeout_ms:
        try:
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible(timeout=500):
                return True
        except Exception:
            pass
        try:
            page.wait_for_timeout(step_ms)
        except Exception:
            break
        elapsed += step_ms
    return False


def open_report(
    context: BrowserContext,
    page: Page,
    link_text: str,
    *,
    timeout_ms: int = 30_000,
) -> Page:
    """Click the named report link; return the new tab's Page once #execute_button is visible."""
    if not _wait_for_report_link_visible(page, link_text, timeout_ms=3_000):
        clicked = _try_open_reports_panel(page)
        if not clicked:
            raise ReportNotFound(
                f"Could not find the 'Reports' nav item to open the report list. "
                f"Check the open browser to confirm you're on the post-login page."
            )
        if not _wait_for_report_link_visible(page, link_text, timeout_ms=timeout_ms):
            raise ReportNotFound(
                f"Report '{link_text}' did not appear in the report list within "
                f"{timeout_ms // 1000}s after clicking 'Reports'. The list may "
                f"have failed to load — check the open browser."
            )

    link = page.locator(f"a:has-text('{link_text}')").first
    with context.expect_page(timeout=timeout_ms) as popup_info:
        link.click()
    new_page = popup_info.value
    new_page.wait_for_load_state("load", timeout=timeout_ms)
    new_page.wait_for_selector("#execute_button", timeout=timeout_ms)
    return new_page
```

(The `REPORT_NAME` constant from V1 is removed — callers now pass the name.)

- [ ] **Step 2: Smoke-import test**

```powershell
$env:PYTHONPATH = "beta"; .\.venv\Scripts\python.exe -c "from report_downloader.automation.report import open_report, ReportNotFound, _try_open_reports_panel; print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add beta/report_downloader/automation/report.py
git commit -m "refactor(report): open_report takes link_text parameter"
```

---

## Task 8: `automation/download.py` — `filename_suffix` parameter

**Files:**
- Modify: `beta/report_downloader/automation/download.py`

Adds a required `filename_suffix` keyword to `run_report_and_download`. Passes it through to `build_filename`.

- [ ] **Step 1: Locate and edit the signature**

In `beta/report_downloader/automation/download.py`, find `def run_report_and_download(...)`. Change the signature so it requires `filename_suffix`:

```python
def run_report_and_download(
    page: Page,
    *,
    client: str,
    start_date: date,
    output_dir: Path,
    filename_suffix: str,
    execute_timeout_ms: int = 300_000,
    download_timeout_ms: int = 180_000,
    extra_settle_ms: int = 2_000,
) -> Path:
```

(`filename_suffix` is inserted between `output_dir` and the existing timing parameters; no default — the caller MUST pass it.)

- [ ] **Step 2: Update the body where the filename is built**

In the same function, find the line that calls `build_filename`. Change:

```python
target_name = build_filename(client, start_date)
```

to:

```python
target_name = build_filename(client, start_date, suffix=filename_suffix)
```

Everything else in the function (wait_for_busy, wait_for_ready, dropdown, download capture, file verification, popup cleanup, listener cleanup) is unchanged.

- [ ] **Step 3: Smoke-import test**

```powershell
$env:PYTHONPATH = "beta"; .\.venv\Scripts\python.exe -c "from report_downloader.automation.download import run_report_and_download, wait_for_ready, PdfExportFailed; print('ok')"
```

Expected: `ok`.

- [ ] **Step 4: Verify existing download tests still pass**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_download.py -v
```

Expected: 5 passed (existing tests only cover `_pick_pdf_download`, which is untouched).

- [ ] **Step 5: Commit**

```bash
git add beta/report_downloader/automation/download.py
git commit -m "refactor(download): run_report_and_download takes filename_suffix"
```

---

## Task 9: `automation/__init__.py` — adapter passes new params

**Files:**
- Modify: `beta/report_downloader/automation/__init__.py`

Update the `PlaywrightAutomation` adapter so its `open_report`, `set_dates`, and `run_and_download` methods take and forward the new parameters.

- [ ] **Step 1: Edit `beta/report_downloader/automation/__init__.py`**

Replace the whole file with:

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

    def disconnect(self, page) -> bool:
        return browser.disconnect(page)

    def close_page(self, page) -> None:
        try:
            page.close()
        except Exception:
            pass
```

(`close_page` is new — used by the worker to close a report tab between reports.)

- [ ] **Step 2: Smoke-import test**

```powershell
$env:PYTHONPATH = "beta"; .\.venv\Scripts\python.exe -c "from report_downloader.automation import PlaywrightAutomation; pa = PlaywrightAutomation(); assert hasattr(pa, 'set_dates') and hasattr(pa, 'close_page'); print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add beta/report_downloader/automation/__init__.py
git commit -m "refactor(automation): adapter forwards link_text/indices/suffix; add close_page"
```

---

## Task 10: `worker.py` — outer report loop, updated Protocol, tests

**Files:**
- Modify: `beta/report_downloader/worker.py`
- Modify: `beta/tests/test_worker.py`

The biggest change. JobSpec grows a `reports` field; the Automation Protocol is updated; `run_job` adds the outer report loop; `FakeAutomation` gets the new methods.

### 10a — Update `FakeAutomation` and add failing tests

- [ ] **Step 1: Edit `beta/tests/test_worker.py` — replace the existing FakeAutomation**

Replace the `FakeAutomation` dataclass at the top of the file with:

```python
@dataclass
class FakeAutomation:
    is_login_screen: bool = True
    client_failures: List[str] = field(default_factory=list)
    download_failures: List[str] = field(default_factory=list)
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
        if client in self.client_failures:
            raise RuntimeError(f"client not found: {client}")
        self.calls.append(f"client:{client}@{page}")

    def set_dates(self, page, start, end, indices):
        self.calls.append(f"dates:{start}:{end}:{indices}@{page}")

    def run_and_download(self, page, *, client, start_date, output_dir, filename_suffix):
        if client in self.download_failures:
            raise RuntimeError(f"download failed: {client}")
        self.calls.append(f"download:{client}:{filename_suffix}@{page}")
        return output_dir / f"{client} {filename_suffix}.pdf"

    def disconnect(self, page) -> bool:
        self.calls.append("disconnect")
        return True

    def close_page(self, page) -> None:
        self.calls.append(f"close_page:{page}")
```

- [ ] **Step 2: Update the `_spec` helper to include reports**

Replace the existing `_spec` function in `beta/tests/test_worker.py` with:

```python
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
        output_dir=tmp_path,
        headless=True,
    )
```

(Default of `[TOTAL_EFFORT]` keeps existing single-report tests valid.)

- [ ] **Step 3: Add the new multi-report tests**

Append to `beta/tests/test_worker.py`:

```python
def test_two_reports_run_sequentially_all_clients_per_report(tmp_path):
    """Spec: all clients on Report 1, then all clients on Report 2."""
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT

    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()

    run_job(
        _spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]),
        auto, q, threading.Event(),
    )

    # Both reports opened, in order
    open_calls = [c for c in auto.calls if c.startswith("open_report:")]
    assert open_calls == [
        "open_report:Client Time Dashboard V5",
        "open_report:Client Momentum Dashboard V4",
    ]

    # Download sequence: Acme/TE, Beta/TE, Acme/Mom, Beta/Mom
    download_calls = [c for c in auto.calls if c.startswith("download:")]
    assert download_calls == [
        "download:Acme:Total Effort@report_page:Client Time Dashboard V5",
        "download:Beta:Total Effort@report_page:Client Time Dashboard V5",
        "download:Acme:Momentum@report_page:Client Momentum Dashboard V4",
        "download:Beta:Momentum@report_page:Client Momentum Dashboard V4",
    ]

    # Report 1's tab closed before report 2 starts
    close_idx = next(i for i, c in enumerate(auto.calls)
                     if c == "close_page:report_page:Client Time Dashboard V5")
    open2_idx = auto.calls.index("open_report:Client Momentum Dashboard V4")
    assert close_idx < open2_idx

    # Single login, single disconnect
    assert sum(1 for c in auto.calls if c.startswith("login:")) == 1
    assert auto.calls.count("disconnect") == 1


def test_open_report_failure_on_first_still_attempts_second(tmp_path):
    """If Report 1's link is missing, skip it but still run Report 2."""
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT

    auto = FakeAutomation(
        is_login_screen=True,
        open_report_failures=["Client Time Dashboard V5"],
    )
    q: queue.Queue = queue.Queue()

    run_job(
        _spec(["Acme"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]),
        auto, q, threading.Event(),
    )

    assert "open_report:Client Time Dashboard V5" in auto.calls
    assert "open_report:Client Momentum Dashboard V4" in auto.calls
    # Acme/Momentum should have downloaded; Acme/TotalEffort should not
    assert (
        "download:Acme:Momentum@report_page:Client Momentum Dashboard V4"
        in auto.calls
    )
    assert not any(c.endswith("Total Effort@report_page:Client Time Dashboard V5")
                   for c in auto.calls)
    assert auto.calls.count("disconnect") == 1


def test_per_client_failure_in_first_report_does_not_stop_second(tmp_path):
    """A client failing in Report 1 doesn't prevent Report 2 from running."""
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT

    auto = FakeAutomation(is_login_screen=True, client_failures=["Beta"])
    q: queue.Queue = queue.Queue()

    run_job(
        _spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]),
        auto, q, threading.Event(),
    )

    # Beta failed in TE but the other downloads still happened
    assert (
        "download:Acme:Total Effort@report_page:Client Time Dashboard V5"
        in auto.calls
    )
    assert (
        "download:Acme:Momentum@report_page:Client Momentum Dashboard V4"
        in auto.calls
    )
    # Beta failed in BOTH reports (because client_failures applies globally in
    # FakeAutomation), but report 2's attempt was still made:
    assert any(c == "client:Beta@report_page:Client Momentum Dashboard V4"
               for c in auto.calls)


def test_stop_during_first_report_skips_second(tmp_path):
    """If Stop is pressed during Report 1, Report 2 should not be attempted."""
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT

    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    real_set_client = auto.set_client

    def stop_after_first(page, client):
        real_set_client(page, client)
        stop.set()

    auto.set_client = stop_after_first  # type: ignore[method-assign]

    run_job(
        _spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]),
        auto, q, stop,
    )

    # Report 2 was never opened
    assert "open_report:Client Momentum Dashboard V4" not in auto.calls
    # But disconnect still ran (we were logged in)
    assert "disconnect" in auto.calls


def test_progress_events_include_report_axis(tmp_path):
    """ProgressEvent should carry report_current / report_total / report_label."""
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT

    auto = FakeAutomation(is_login_screen=False)
    q: queue.Queue = queue.Queue()

    run_job(
        _spec(["Acme", "Beta"], tmp_path, reports=[TOTAL_EFFORT, MOMENTUM]),
        auto, q, threading.Event(),
    )

    progress = [e for e in _collect_events(q) if isinstance(e, ProgressEvent)]
    # First TE/Acme: report 1 of 2, client 1 of 2
    assert progress[0].current == 1 and progress[0].total == 2
    assert progress[0].label == "Acme"
    assert progress[0].report_current == 1 and progress[0].report_total == 2
    assert progress[0].report_label == "Total Effort"
    # Third event is first Momentum client
    assert progress[2].label == "Acme"
    assert progress[2].report_current == 2 and progress[2].report_label == "Momentum"
```

- [ ] **Step 4: Run tests, confirm new ones fail**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_worker.py -v
```

Expected: existing 11 tests fail (because `JobSpec.reports` doesn't exist yet) plus the 5 new ones fail.

### 10b — Update `worker.py`

- [ ] **Step 5: Edit `beta/report_downloader/worker.py` — update Protocol and JobSpec**

Replace the existing `JobSpec`, `Automation` Protocol, and `run_job` (everything below the imports/helpers) with:

```python
@dataclass
class JobSpec:
    url: str
    username: str
    password: str
    clients: List[str]
    reports: List["ReportDefinition"]
    start_date: date
    end_date: date
    output_dir: Path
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
        self,
        page,
        *,
        client: str,
        start_date: date,
        output_dir: Path,
        filename_suffix: str,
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
    successes: List[tuple[str, str]] = []   # (suffix, client)
    failures: List[tuple[str, str, str]] = []  # (suffix, client, reason)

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

                        try:
                            report_page = auto.open_report(context, page, report.link_text)
                        except Exception as e:  # noqa: BLE001
                            log(
                                f"Could not open report {report.link_text!r}: {e}",
                                LogLevel.ERROR,
                            )
                            for client in spec.clients:
                                failures.append((
                                    report.filename_suffix,
                                    client,
                                    f"report not opened: {e}",
                                ))
                            continue

                        log(
                            f"Waiting for the initial auto-execution of "
                            f"{report.link_text!r} to finish..."
                        )
                        auto.wait_for_ready(report_page)
                        log("Report is ready.")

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
                                    report_page,
                                    spec.start_date,
                                    spec.end_date,
                                    report.date_filter_indices,
                                )

                                log(
                                    f"[{c_idx}/{total_clients}] {client} "
                                    f"({report.filename_suffix}) — Execute pressed."
                                )
                                saved = auto.run_and_download(
                                    report_page,
                                    client=client,
                                    start_date=spec.start_date,
                                    output_dir=spec.output_dir,
                                    filename_suffix=report.filename_suffix,
                                )
                                log(
                                    f"[{c_idx}/{total_clients}] {client} "
                                    f"({report.filename_suffix}) — saved: {saved.name}"
                                )
                                successes.append((report.filename_suffix, client))
                            except StopRequested:
                                raise
                            except Exception as e:  # noqa: BLE001
                                log(
                                    f"[{c_idx}/{total_clients}] {client} "
                                    f"({report.filename_suffix}) — FAILED: {e}",
                                    LogLevel.ERROR,
                                )
                                failures.append((
                                    report.filename_suffix,
                                    client,
                                    _redact(str(e), spec.password),
                                ))
                                continue

                        # Close the report tab before moving on. The main page
                        # stays open so the next report can be reached via the
                        # Reports sidebar exactly like the first one.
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

    events.put(SummaryEvent(
        successes=[c for _, c in successes],
        failures=[(c, reason) for _, c, reason in failures],
    ))

    if total_reports == 1:
        # Preserve V1's compact single-line summary.
        msg = f"Done. {len(successes)} succeeded, {len(failures)} failed"
        if failures:
            msg += f" ({', '.join(c for _, c, _ in failures)})"
        log(msg + ".")
    else:
        # Per-report breakdown when multiple reports were selected.
        per_report = {r.filename_suffix: {"ok": [], "fail": []} for r in spec.reports}
        for suffix, client in successes:
            per_report[suffix]["ok"].append(client)
        for suffix, client, _ in failures:
            per_report[suffix]["fail"].append(client)
        chunks = []
        for r in spec.reports:
            entry = per_report[r.filename_suffix]
            chunk = (
                f"{r.filename_suffix}: {len(entry['ok'])} succeeded, "
                f"{len(entry['fail'])} failed"
            )
            if entry['fail']:
                chunk += f" ({', '.join(entry['fail'])})"
            chunks.append(chunk)
        log("Done. " + " | ".join(chunks) + ".")
```

You also need to add a forward-reference import near the top of the file (under the existing imports), so the `JobSpec.reports` type hint resolves:

```python
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from report_downloader.reports import ReportDefinition
```

- [ ] **Step 6: Run worker tests, confirm pass**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests\test_worker.py -v
```

Expected: 16 passed (11 original + 5 new).

- [ ] **Step 7: Run full beta test suite**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests -q
```

Expected: 65 passed (52 original + 13 new across reports/naming/events/validators/worker).

- [ ] **Step 8: Commit**

```bash
git add beta/report_downloader/worker.py beta/tests/test_worker.py
git commit -m "feat(worker): outer report loop; per-report failure isolation; multi-report summary"
```

---

## Task 11: GUI — Reports checkboxes, two-line progress

**Files:**
- Modify: `beta/report_downloader/gui.py`

### 11a — Add the checkboxes and wire validation

- [ ] **Step 1: Add imports**

In `beta/report_downloader/gui.py`, find the existing `from report_downloader.validators import ...` line and change it to also import `parse_reports`:

```python
from report_downloader.validators import ValidationError, parse_reports, validate_inputs
```

- [ ] **Step 2: Find the Clients section in `_build_ui` and add the Reports checkboxes after it**

In `_build_ui`, locate the block that creates `self.clients_var` / `self.clients_entry` and the hint label `(comma-separated — one report per client)`. Update the hint label text and immediately AFTER its `row += 1`, add the Reports row:

Change the hint to:

```python
ttk.Label(frm, text="(comma-separated — one PDF per client per selected report)", foreground="#666").grid(
    row=row, column=1, sticky="w", padx=8
)
row += 1
```

Then add the Reports checkboxes:

```python
ttk.Label(frm, text="Reports").grid(row=row, column=0, sticky="ne", **pad)
reports_frame = ttk.Frame(frm)
reports_frame.grid(row=row, column=1, columnspan=2, sticky="w", **pad)
self.total_effort_var = tk.BooleanVar(value=True)
self.momentum_var = tk.BooleanVar(value=True)
ttk.Checkbutton(
    reports_frame,
    text="Total Effort  (Client Time Dashboard V5)",
    variable=self.total_effort_var,
).pack(anchor="w")
ttk.Checkbutton(
    reports_frame,
    text="Momentum  (Client Momentum Dashboard V4)",
    variable=self.momentum_var,
).pack(anchor="w")
row += 1
```

- [ ] **Step 3: Update `_on_start` to parse reports and stuff them into the JobSpec**

Find the `_on_start` method. Locate the `try: clients = validate_inputs(...)` block and the subsequent `JobSpec(...)` construction. Replace the body of `_on_start` from the `self.error_label.config(text="")` line to the `self.worker_thread = threading.Thread(...)` line with:

```python
        self.error_label.config(text="")
        try:
            clients = validate_inputs(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                clients_raw=self.clients_var.get(),
                start_date=self.start_picker.get_date(),
                end_date=self.end_picker.get_date(),
                output_folder=self.output_var.get(),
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
            output_dir=Path(self.output_var.get()),
            headless=not self.show_browser_var.get(),
        )

        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def _target() -> None:
            run_job(spec, PlaywrightAutomation(), self.events, self.stop_flag)

        self.worker_thread = threading.Thread(target=_target, daemon=True)
        self.worker_thread.start()
```

### 11b — Two-line progress display

- [ ] **Step 4: Replace the single `progress_label` with two labels**

In `_build_ui`, find:

```python
self.progress_bar = ttk.Progressbar(frm, mode="determinate", maximum=1)
self.progress_bar.grid(row=row, column=0, columnspan=2, sticky="we", **pad)
self.progress_label = ttk.Label(frm, text="Idle")
self.progress_label.grid(row=row, column=2, sticky="w", **pad)
row += 1
```

Replace with:

```python
self.progress_bar = ttk.Progressbar(frm, mode="determinate", maximum=1)
self.progress_bar.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
row += 1
self.progress_report_label = ttk.Label(frm, text="")
self.progress_report_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)
row += 1
self.progress_client_label = ttk.Label(frm, text="Idle")
self.progress_client_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)
row += 1
```

- [ ] **Step 5: Update `_poll_events` to populate both labels**

Find `_poll_events`. Replace its body with:

```python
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
```

- [ ] **Step 6: Update `_on_done` to clear both labels**

Find `_on_done` and replace with:

```python
    def _on_done(self) -> None:
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.progress_report_label.config(text="")
        self.progress_client_label.config(text="Idle")
```

- [ ] **Step 7: GUI render smoke test**

```powershell
$env:PYTHONPATH = "beta"; .\.venv\Scripts\python.exe -c "import tkinter as tk; from report_downloader.gui import ReportDownloaderApp; r = tk.Tk(); r.withdraw(); app = ReportDownloaderApp(r); assert app.total_effort_var.get() == True and app.momentum_var.get() == True; r.update(); r.destroy(); print('ok')"
```

Expected: `ok`.

- [ ] **Step 8: Full test suite**

```powershell
.\.venv\Scripts\python.exe -m pytest beta\tests -q
```

Expected: 65 passed.

- [ ] **Step 9: Commit**

```bash
git add beta/report_downloader/gui.py
git commit -m "feat(gui): Reports checkboxes + two-line progress display"
```

---

## Task 12: QA probe — multi-report flow

**Files:**
- Modify: `beta/scripts/qa_full_flow.py`

The probe lets us validate the end-to-end flow against the live site with one manual login, including the new multi-report path.

- [ ] **Step 1: Edit `beta/scripts/qa_full_flow.py` — replace the inputs-gathering block**

Find the block in `main()` that prompts for the test client and dates (right after the `"=" * 70` banner that says "QA full-flow probe"). Replace from `test_client = input(...)` down to `log(f"Test client: ...")` with:

```python
    test_client = input("Enter a TEST client name (must exist in the site): ").strip()
    if not test_client:
        print("No client provided — aborting.")
        return 2
    start_str = input("Start date YYYY-MM-DD (Enter for 2026-04-01): ").strip() or "2026-04-01"
    end_str = input("End date YYYY-MM-DD (Enter for 2026-04-30): ").strip() or "2026-04-30"
    try:
        start_date = date.fromisoformat(start_str)
        end_date = date.fromisoformat(end_str)
    except ValueError as e:
        print(f"Bad date: {e}")
        return 2

    print()
    print("Which reports to test?")
    print("  [1] Total Effort only")
    print("  [2] Momentum only")
    print("  [3] Both, sequentially (Enter)")
    pick = input("Pick 1, 2, or 3 (Enter for 3): ").strip() or "3"
    from report_downloader.reports import MOMENTUM, TOTAL_EFFORT
    reports_to_test = {
        "1": [TOTAL_EFFORT],
        "2": [MOMENTUM],
        "3": [TOTAL_EFFORT, MOMENTUM],
    }.get(pick)
    if reports_to_test is None:
        print("Bad selection; aborting.")
        return 2

    log(
        f"Test client: {test_client!r}, dates: {start_date} → {end_date}, "
        f"reports: {[r.filename_suffix for r in reports_to_test]}"
    )
```

- [ ] **Step 2: Replace the report-flow block**

Find the block that calls `report.open_report(ctx, page)`, then `wait_for_ready`, `set_client`, `set_task_date`, `set_approval_date`, and the optional `run_report_and_download`. Replace from `log("--- Step 1: Open report list and click target report ---")` down to (but not including) `log("--- Step 7: Catalogue Disconnect button candidates ---")` with:

```python
            for r_idx, rdef in enumerate(reports_to_test, 1):
                log(f"\n▶ Report {r_idx} of {len(reports_to_test)}: {rdef.filename_suffix} ({rdef.link_text!r})")
                try:
                    new_page = report.open_report(ctx, page, link_text=rdef.link_text)
                    log(f"PASS: opened report tab at {new_page.url}")
                except Exception as e:
                    log(f"FAIL at open_report({rdef.link_text!r}): {type(e).__name__}: {e}")
                    dump_dom(page, f"02_open_report_failed_{rdef.filename_suffix}")
                    continue

                log("--- Wait for the initial auto-execution to complete ---")
                try:
                    wait_for_ready(new_page, timeout_ms=180_000)
                    log("PASS: report is ready.")
                except Exception as e:
                    log(f"FAIL waiting for ready: {type(e).__name__}: {e}")
                    dump_dom(new_page, f"04_wait_for_ready_failed_{rdef.filename_suffix}")
                dump_dom(new_page, f"04_after_ready_{rdef.filename_suffix}")

                log(f"--- Try set_client('{test_client}') ---")
                try:
                    filters.set_client(new_page, test_client)
                    log("PASS: set_client returned")
                except Exception as e:
                    log(f"FAIL at set_client: {type(e).__name__}: {e}")
                    dump_dom(new_page, f"05_set_client_failed_{rdef.filename_suffix}")

                log(f"--- Try set_dates(indices={rdef.date_filter_indices}) ---")
                try:
                    filters.set_dates(
                        new_page, start_date, end_date, rdef.date_filter_indices,
                    )
                    log("PASS: set_dates returned")
                except Exception as e:
                    log(f"FAIL at set_dates: {type(e).__name__}: {e}")
                    dump_dom(new_page, f"06_set_dates_failed_{rdef.filename_suffix}")

                dump_dom(new_page, f"06_after_filters_set_{rdef.filename_suffix}")

                log("--- Click Execute, wait, download ---")
                try:
                    proceed = input(
                        f"Proceed with Execute + PDF download for {rdef.filename_suffix}? [y/N]: "
                    ).strip().lower()
                except (EOFError, KeyboardInterrupt):
                    proceed = "n"
                if proceed != "y":
                    log("User declined; skipping download for this report.")
                else:
                    try:
                        saved = download_mod.run_report_and_download(
                            new_page,
                            client=test_client,
                            start_date=start_date,
                            output_dir=downloads_dir,
                            filename_suffix=rdef.filename_suffix,
                        )
                        log(f"PASS: PDF saved to {saved}")
                    except Exception as e:
                        log(f"FAIL at run_report_and_download: {type(e).__name__}: {e}")
                        dump_dom(new_page, f"07_download_failed_{rdef.filename_suffix}")

                # Close the tab before opening the next report
                try:
                    new_page.close()
                except Exception:
                    pass
```

- [ ] **Step 3: Syntax check and run**

```powershell
.\.venv\Scripts\python.exe -c "import ast; ast.parse(open('beta/scripts/qa_full_flow.py').read()); print('syntax ok')"
```

Expected: `syntax ok`.

- [ ] **Step 4: Commit**

```bash
git add beta/scripts/qa_full_flow.py
git commit -m "test(qa): probe iterates over selected reports with set_dates(indices)"
```

---

## Task 13: Build spec rename + BUILD.md update

**Files:**
- Modify: `beta/build.spec`
- Modify: `beta/BUILD.md`

Beta produces `ReportDownloaderBeta.exe` so the user can have both versions installed side by side during testing.

- [ ] **Step 1: Edit `beta/build.spec`**

Find the line `name="ReportDownloader",` inside `EXE(...)` and change it to:

```python
    name="ReportDownloaderBeta",
```

- [ ] **Step 2: Edit `beta/BUILD.md` — add a top section explaining beta**

Add this paragraph immediately after the top H1:

```markdown
**This is the beta build** that adds the Client Momentum Dashboard V4 ("Momentum") report alongside V1's Client Time Dashboard V5 ("Total Effort"). It produces `ReportDownloaderBeta.exe` — distinct from V1's `ReportDownloader.exe` — so both versions can coexist during testing. After approval, the merge replaces V1's executable; until then V1 stays the production .exe.

```

Also change the "Output" line to:

```markdown
Output: `beta\dist\ReportDownloaderBeta.exe` (single file, bundles Chromium).
```

- [ ] **Step 3: Verify the spec is syntactically valid Python**

```powershell
.\.venv\Scripts\python.exe -c "import ast; ast.parse(open('beta/build.spec').read()); print('ok')"
```

Expected: `ok`.

- [ ] **Step 4: Commit**

```bash
git add beta/build.spec beta/BUILD.md
git commit -m "build(beta): rename exe to ReportDownloaderBeta; document side-by-side install"
```

---

## Task 14: README — document the dual-report flow

**Files:**
- Modify: `beta/README.md`

- [ ] **Step 1: Edit `beta/README.md` — update the title and "Using the app" section**

Change the H1 from `# Report Downloader` to:

```markdown
# Report Downloader (Beta — V2 with Momentum report)
```

Find the "Using the app" section and replace step 3 ("Clients — comma-separated, ...") with the following two consecutive steps:

```markdown
3. **Clients** — comma-separated, e.g. `Fabrikam, Northwind, Tailspin Toys`. One PDF is produced per client **per selected report**.
4. **Reports** — tick which reports to run:
   - **Total Effort** (Client Time Dashboard V5) — the V1 report
   - **Momentum** (Client Momentum Dashboard V4) — the V2 addition

   Both are ticked by default. When both are ticked, the script runs the Total Effort report for every client first, then the Momentum report for every client.
```

Renumber the subsequent steps (Start date / End date becomes 5, Output folder becomes 6, etc.).

Also update the "What the script does behind the scenes" section. Change the existing step list (starting with "Launches Chromium…") so the for-each-client loop is wrapped in a for-each-report loop:

```markdown
For each run:

1. Launches Chromium in incognito mode
2. Navigates to the site → detects login modal → submits your credentials (once for the whole run)
3. For each report you ticked:
   1. Clicks the "Reports" left-nav item to reveal the report list
   2. Clicks the report's link — opens in a new tab
   3. Waits for the initial auto-execution to finish (the site auto-runs the report on landing)
   4. For each client in your list:
      - Sets the Client filter (skipped if already correct)
      - Sets the report's date filter(s) to your range
      - Clicks Execute → waits for the report to actually start, then to finish
      - Opens the Results dropdown → clicks "View PDF Result" → captures the download
      - Saves the PDF with the proper filename; verifies the file is non-empty
      - Per-client failures don't stop subsequent clients
   5. Closes the report tab and goes back to the main page
4. Clicks **Disconnect** to cleanly end the server-side session
5. Closes the browser
```

Update the "Filename format" section to mention the suffix changes per report:

```markdown
Each PDF is saved as `<Client> <Month> <Year> <Suffix>.pdf`. The suffix depends on which report produced it:
- Total Effort: `<Client> <Month> <Year> Total Effort.pdf`
- Momentum: `<Client> <Month> <Year> Momentum.pdf`

Example for April 2026 / client "Fabrikam" with both reports selected:
- `Fabrikam April 2026 Total Effort.pdf`
- `Fabrikam April 2026 Momentum.pdf`
```

- [ ] **Step 2: Commit**

```bash
git add beta/README.md
git commit -m "docs(beta): README documents Reports checkboxes + dual-report flow"
```

---

## Task 15: Live smoke test (manual)

**Files:** none. This is a manual verification step.

- [ ] **Step 1: Launch the beta GUI from source**

```powershell
$env:PYTHONPATH = "beta"; .\.venv\Scripts\python.exe -m report_downloader.main
```

The window opens with the new Reports section visible and both checkboxes ticked.

- [ ] **Step 2: Smoke test 1 — single client, Total Effort only**

In the GUI:
- Clients: `Fabrikam`
- Reports: tick only Total Effort, untick Momentum
- Dates: previous month default
- Output folder: pick a clean test folder

Click Start. Expected log:
- Login confirmed
- `▶ Report 1 of 1: Total Effort`
- `[1/1] Fabrikam (Total Effort) — saved: Fabrikam April 2026 Total Effort.pdf`
- `Done. 1 succeeded, 0 failed.`

Verify the PDF lands in your test folder.

- [ ] **Step 3: Smoke test 2 — single client, Momentum only**

In the GUI:
- Clients: `Fabrikam`
- Reports: untick Total Effort, tick only Momentum

Click Start. Expected log:
- Login confirmed
- `▶ Report 1 of 1: Momentum`
- `[1/1] Fabrikam (Momentum) — saved: Fabrikam April 2026 Momentum.pdf`
- `Done. 1 succeeded, 0 failed.`

This is the first time V2 selectors get exercised against the live site. If `set_dates` fails because index 4 is wrong, the log message will name it; consult the saved DOM in the qa_full_flow probe output to find the correct index.

- [ ] **Step 4: Smoke test 3 — two clients, both reports**

- Clients: `Fabrikam, Northwind`
- Reports: both ticked

Expected log sequence:
- `▶ Report 1 of 2: Total Effort`
- `[1/2] Fabrikam (Total Effort) — saved: ...`
- `[2/2] Northwind (Total Effort) — saved: ...`
- `Report 1 done. Closing tab and moving to next report.`
- `▶ Report 2 of 2: Momentum`
- `[1/2] Fabrikam (Momentum) — saved: ...`
- `[2/2] Northwind (Momentum) — saved: ...`
- `Report 2 done.`
- `Disconnected cleanly.`
- `Done. Total Effort: 2 succeeded, 0 failed. | Momentum: 2 succeeded, 0 failed.`

Four PDFs in the output folder.

- [ ] **Step 5: Build the beta .exe**

```powershell
.\.venv\Scripts\Activate.ps1
cd beta
pyinstaller build.spec
cd ..
```

Output: `beta\dist\ReportDownloaderBeta.exe`. Smoke-test the exe with the same three scenarios from a clean directory (no Python on PATH).

- [ ] **Step 6: Final commit if any selector tweaks were needed during smoke test**

If the smoke test revealed a wrong selector (most likely candidate: V2's Event Date filter index isn't 4), fix it in `beta/report_downloader/reports.py` (the `date_filter_indices` tuple) and commit:

```bash
git add beta/report_downloader/reports.py
git commit -m "fix(reports): correct V2 date filter indices from live smoke test"
```

---

## Self-review notes

**Spec coverage**

| Spec section | Plan tasks |
|---|---|
| Workspace layout & merge plan | Task 1 (copy); merge is post-approval, not covered in this plan |
| ReportDefinition | Task 2 |
| JobSpec gains `reports` | Task 10 |
| `open_report(link_text)` | Task 7, 9 |
| `set_dates(indices)` replaces set_task_date/set_approval_date | Task 6, 9 |
| `run_report_and_download(filename_suffix=...)` | Task 8, 9 |
| Worker outer report loop | Task 10 |
| Progress display (two lines, per-report) | Task 4 (events), Task 11 (gui) |
| Stop semantics same as V1 | Task 10 (test_stop_during_first_report_skips_second) |
| Disconnect in finally | Task 10 (preserved from V1) |
| GUI checkboxes + at-least-one validation | Task 5, 11 |
| Per-report summary | Task 10 |
| Naming suffix parameter | Task 3 |
| Build spec rename, side-by-side install | Task 13 |
| README + BUILD.md updates | Task 13, 14 |
| QA probe extended | Task 12 |
| Live smoke test | Task 15 |
| Open implementation questions (V2 selectors) | Task 15 step 3-4 verify, Task 15 step 6 fixes |

**Placeholder scan**

No "TBD", "TODO", or unfilled steps. Each code step shows the complete code. Each command step shows the exact command and expected output.

**Type consistency**

- `ReportDefinition.date_filter_indices` is `tuple[int, ...]` everywhere (Task 2 definition, Task 6 `set_dates` signature, Task 9 adapter, Task 10 Protocol).
- `filename_suffix: str` is used identically in `naming.build_filename` (Task 3), `download.run_report_and_download` (Task 8), `automation.run_and_download` (Task 9), and `worker.Automation.run_and_download` (Task 10).
- `link_text: str` is the parameter name in `report.open_report` (Task 7), `automation.open_report` (Task 9), and `worker.Automation.open_report` (Task 10).
- `ProgressEvent` fields (Task 4) match what the worker emits (Task 10) and what the GUI reads (Task 11).
- `JobSpec.reports: List[ReportDefinition]` (Task 10) matches `parse_reports` return type (Task 5).
