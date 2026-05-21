# Report Downloader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows desktop app that automates downloading the *Client Time Dashboard V5* PDF report from `http://reports.contoso.example/` for one or more client organizations per month, driven by a Tkinter GUI with live progress.

**Architecture:** Single Python process. Tkinter GUI on the main thread; a background worker thread drives Playwright (Chromium) through login → report selection → per-client filter → execute → PDF export. GUI and worker communicate via a thread-safe event queue. Credentials optionally persisted via Windows DPAPI.

**Tech Stack:** Python 3.11+, Playwright (sync API, Chromium), Tkinter + ttk + tkcalendar, pywin32 (DPAPI), pytest, PyInstaller.

**Spec:** `docs/superpowers/specs/2026-05-21-report-downloader-design.md`

---

## File Map

```
report_downloader/
├── main.py                  # Entry point — launches GUI
├── gui.py                   # Tkinter window, validators, event-queue polling
├── worker.py                # Background thread; orchestrates automation; stop flag
├── automation/
│   ├── __init__.py
│   ├── browser.py           # Playwright lifecycle + login screen detection + login
│   ├── report.py            # Open "Client Time Dashboard V5" link
│   ├── filters.py           # Client autocomplete + date pickers
│   └── download.py          # Execute, wait_for_results_loaded, PDF capture & save
├── config.py                # DPAPI-encrypted credentials file
├── naming.py                # Filename builder (illegal chars, collision suffix)
├── events.py                # Event dataclasses + queue helpers + StopRequested
├── requirements.txt
├── build.spec               # PyInstaller spec
└── tests/
    ├── __init__.py
    ├── test_naming.py
    ├── test_config.py
    ├── test_events.py
    ├── test_validators.py
    ├── test_worker.py
    └── fixtures/
        └── (HTML fixtures for selector tests)
```

Tasks are ordered from leaf modules (pure logic) upward to glue and GUI, so each task can be tested in isolation before its consumer is built.

---

## Task 1: Project scaffold

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `report_downloader/__init__.py`
- Create: `report_downloader/automation/__init__.py`
- Create: `tests/__init__.py`

- [ ] **Step 1: Initialize git repo (if not already)**

```bash
git init
git config user.email "user@contoso.example"
```

- [ ] **Step 2: Create `requirements.txt`**

```
playwright==1.49.0
tkcalendar==1.6.1
pywin32==308
pytest==8.3.4
pytest-mock==3.14.0
pyinstaller==6.11.1
```

- [ ] **Step 3: Create `.gitignore`**

```
__pycache__/
*.py[cod]
*.egg-info/
.venv/
venv/
.pytest_cache/
build/
dist/
*.spec.bak
%LOCALAPPDATA%/
config.json
run_*.log
```

- [ ] **Step 4: Create empty `__init__.py` files**

Write empty `report_downloader/__init__.py`, `report_downloader/automation/__init__.py`, `tests/__init__.py`.

- [ ] **Step 5: Create and activate venv, install deps, install Playwright browsers**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
```

Expected: chromium installed under `%USERPROFILE%\AppData\Local\ms-playwright\`.

- [ ] **Step 6: Verify pytest discovers the empty tests directory**

```bash
pytest -q
```

Expected: `no tests ran in ...` (exit 5 is fine for "no tests collected").

- [ ] **Step 7: Commit**

```bash
git add requirements.txt .gitignore report_downloader/ tests/
git commit -m "chore: scaffold project structure and dependencies"
```

---

## Task 2: `naming.py` — filename builder

**Files:**
- Create: `report_downloader/naming.py`
- Test: `tests/test_naming.py`

Filename format: `<Client> <FullMonthName> <Year> Total Effort.pdf`. Illegal Windows filename chars (`<>:"/\|?*`) and control chars replaced with `-`. If the target path exists, append ` (2)`, ` (3)`, … never overwrite.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_naming.py
from datetime import date
from pathlib import Path

import pytest

from report_downloader.naming import build_filename, resolve_unique_path


def test_build_filename_basic():
    assert build_filename("Acme Corp", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_january():
    assert build_filename("Beta Inc", date(2026, 1, 15)) == "Beta Inc January 2026 Total Effort.pdf"


def test_build_filename_strips_client_whitespace():
    assert build_filename("  Acme Corp  ", date(2026, 4, 1)) == "Acme Corp April 2026 Total Effort.pdf"


def test_build_filename_replaces_illegal_chars():
    # Each of < > : " / \ | ? * becomes a dash
    assert build_filename('A/B:C*D', date(2026, 4, 1)) == "A-B-C-D April 2026 Total Effort.pdf"


def test_build_filename_collapses_runs_of_dashes():
    # Replacement should not produce ugly "----" runs from adjacent illegals
    assert build_filename('A///B', date(2026, 4, 1)) == "A-B April 2026 Total Effort.pdf"


def test_resolve_unique_path_no_collision(tmp_path: Path):
    p = tmp_path / "report.pdf"
    assert resolve_unique_path(p) == p


def test_resolve_unique_path_with_collision(tmp_path: Path):
    (tmp_path / "report.pdf").write_text("x")
    assert resolve_unique_path(tmp_path / "report.pdf") == tmp_path / "report (2).pdf"


def test_resolve_unique_path_multiple_collisions(tmp_path: Path):
    (tmp_path / "report.pdf").write_text("x")
    (tmp_path / "report (2).pdf").write_text("x")
    (tmp_path / "report (3).pdf").write_text("x")
    assert resolve_unique_path(tmp_path / "report.pdf") == tmp_path / "report (4).pdf"


def test_build_filename_rejects_empty_client():
    with pytest.raises(ValueError):
        build_filename("   ", date(2026, 4, 1))
```

- [ ] **Step 2: Run tests, confirm they fail**

```bash
pytest tests/test_naming.py -v
```

Expected: all 9 tests fail with `ModuleNotFoundError: No module named 'report_downloader.naming'`.

- [ ] **Step 3: Implement `report_downloader/naming.py`**

```python
"""Build the per-report filename and resolve collisions."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def build_filename(client: str, start_date: date) -> str:
    cleaned = client.strip()
    if not cleaned:
        raise ValueError("client must not be empty or whitespace")
    cleaned = _ILLEGAL_CHARS.sub("-", cleaned)
    month_name = start_date.strftime("%B")
    return f"{cleaned} {month_name} {start_date.year} Total Effort.pdf"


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

- [ ] **Step 4: Run tests, confirm pass**

```bash
pytest tests/test_naming.py -v
```

Expected: 9 passed.

- [ ] **Step 5: Commit**

```bash
git add report_downloader/naming.py tests/test_naming.py
git commit -m "feat(naming): filename builder with illegal-char and collision handling"
```

---

## Task 3: `events.py` — event types and queue

**Files:**
- Create: `report_downloader/events.py`
- Test: `tests/test_events.py`

Event objects flow from worker thread to GUI through a single `queue.Queue`. Also defines `StopRequested` exception raised inside the worker when the GUI sets the stop flag.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_events.py
import queue

from report_downloader.events import (
    LogEvent,
    LogLevel,
    ProgressEvent,
    SummaryEvent,
    StopRequested,
    drain,
)


def test_log_event_fields():
    e = LogEvent(level=LogLevel.INFO, message="hello")
    assert e.level == LogLevel.INFO
    assert e.message == "hello"


def test_progress_event_fields():
    e = ProgressEvent(current=2, total=5, label="Beta Inc")
    assert (e.current, e.total, e.label) == (2, 5, "Beta Inc")


def test_summary_event_fields():
    e = SummaryEvent(successes=["A"], failures=[("B", "not found")])
    assert e.successes == ["A"]
    assert e.failures == [("B", "not found")]


def test_stop_requested_is_exception():
    assert issubclass(StopRequested, Exception)


def test_drain_returns_all_pending_events_and_leaves_queue_empty():
    q: queue.Queue = queue.Queue()
    q.put(LogEvent(level=LogLevel.INFO, message="a"))
    q.put(LogEvent(level=LogLevel.ERROR, message="b"))
    items = drain(q)
    assert len(items) == 2
    assert q.empty()


def test_drain_on_empty_queue_returns_empty_list():
    q: queue.Queue = queue.Queue()
    assert drain(q) == []
```

- [ ] **Step 2: Run tests, confirm they fail**

```bash
pytest tests/test_events.py -v
```

Expected: all 6 fail with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `report_downloader/events.py`**

```python
"""Events passed from the worker thread to the GUI."""
from __future__ import annotations

import queue
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Tuple


class LogLevel(str, Enum):
    INFO = "info"
    ERROR = "error"


@dataclass
class LogEvent:
    level: LogLevel
    message: str


@dataclass
class ProgressEvent:
    current: int
    total: int
    label: str


@dataclass
class SummaryEvent:
    successes: List[str] = field(default_factory=list)
    failures: List[Tuple[str, str]] = field(default_factory=list)


class StopRequested(Exception):
    """Raised inside the worker when the GUI sets the stop flag."""


def drain(q: "queue.Queue") -> list:
    """Pop and return all currently-pending items without blocking."""
    items: list = []
    while True:
        try:
            items.append(q.get_nowait())
        except queue.Empty:
            return items
```

- [ ] **Step 4: Run tests, confirm pass**

```bash
pytest tests/test_events.py -v
```

Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add report_downloader/events.py tests/test_events.py
git commit -m "feat(events): event dataclasses, queue drain, StopRequested"
```

---

## Task 4: `config.py` — DPAPI credential store

**Files:**
- Create: `report_downloader/config.py`
- Test: `tests/test_config.py`

Stores URL, username, DPAPI-encrypted password, and last-used output folder in `%LOCALAPPDATA%\ReportDownloader\config.json`. Password encryption uses `win32crypt.CryptProtectData` (user-scoped DPAPI). Tests are marked Windows-only and skip elsewhere.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_config.py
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
        last_output_folder=str(tmp_path),
        remember=True,
    )
    save(cfg, path)
    loaded = load(path)
    assert loaded.url == cfg.url
    assert loaded.username == cfg.username
    assert loaded.password == cfg.password
    assert loaded.last_output_folder == cfg.last_output_folder
    assert loaded.remember is True


def test_save_without_remember_clears_credentials(tmp_path: Path):
    path = tmp_path / "config.json"
    save(
        Config(
            url="http://example.com/",
            username="alice",
            password="dummy-pass!",
            last_output_folder=str(tmp_path),
            remember=False,
        ),
        path,
    )
    loaded = load(path)
    assert loaded.url == "http://example.com/"
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.last_output_folder == str(tmp_path)
    assert loaded.remember is False


def test_load_missing_file_returns_empty_defaults(tmp_path: Path):
    loaded = load(tmp_path / "does_not_exist.json")
    assert loaded.url == ""
    assert loaded.username == ""
    assert loaded.password == ""
    assert loaded.last_output_folder == ""
    assert loaded.remember is False


def test_load_corrupt_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("not json at all")
    loaded = load(path)
    assert loaded.url == ""
    assert loaded.username == ""
    assert loaded.password == ""
```

- [ ] **Step 2: Run tests, confirm they fail**

```bash
pytest tests/test_config.py -v
```

Expected: all 4 fail with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `report_downloader/config.py`**

```python
"""Persistent config — URL, username, DPAPI-encrypted password, last output folder."""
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
    last_output_folder: str = ""
    remember: bool = False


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
    if cfg.remember:
        payload = {
            "url": cfg.url,
            "username": cfg.username,
            "password_encrypted": _encrypt(cfg.password),
            "last_output_folder": cfg.last_output_folder,
            "remember": True,
        }
    else:
        payload = {
            "url": cfg.url,
            "username": "",
            "password_encrypted": "",
            "last_output_folder": cfg.last_output_folder,
            "remember": False,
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
        last_output_folder=raw.get("last_output_folder", ""),
        remember=bool(raw.get("remember", False)),
    )
```

- [ ] **Step 4: Run tests, confirm pass**

```bash
pytest tests/test_config.py -v
```

Expected: 4 passed (on Windows).

- [ ] **Step 5: Commit**

```bash
git add report_downloader/config.py tests/test_config.py
git commit -m "feat(config): DPAPI-encrypted credential persistence"
```

---

## Task 5: GUI input validators (pure functions)

**Files:**
- Create: `report_downloader/validators.py`
- Test: `tests/test_validators.py`

Extracted from `gui.py` so they can be unit-tested without spinning up Tk. The GUI calls these on Start; first failure highlights the corresponding field.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_validators.py
from datetime import date
from pathlib import Path

import pytest

from report_downloader.validators import (
    ValidationError,
    parse_clients,
    validate_dates,
    validate_inputs,
    validate_output_folder,
    validate_url,
)


def test_validate_url_accepts_http():
    validate_url("http://reports.contoso.example/")


def test_validate_url_accepts_https():
    validate_url("https://example.com/")


def test_validate_url_rejects_empty():
    with pytest.raises(ValidationError, match="URL"):
        validate_url("")


def test_validate_url_rejects_garbage():
    with pytest.raises(ValidationError, match="URL"):
        validate_url("not a url")


def test_parse_clients_splits_and_trims():
    assert parse_clients(" Acme Corp , Beta Inc ,Gamma LLC ") == ["Acme Corp", "Beta Inc", "Gamma LLC"]


def test_parse_clients_drops_empty_entries():
    assert parse_clients("Acme,,Beta,") == ["Acme", "Beta"]


def test_parse_clients_rejects_all_empty():
    with pytest.raises(ValidationError, match="client"):
        parse_clients("  ,  ,")


def test_validate_dates_accepts_same_day():
    validate_dates(date(2026, 4, 1), date(2026, 4, 1))


def test_validate_dates_rejects_end_before_start():
    with pytest.raises(ValidationError, match="on or before"):
        validate_dates(date(2026, 4, 30), date(2026, 4, 1))


def test_validate_output_folder_accepts_writable(tmp_path: Path):
    validate_output_folder(str(tmp_path))


def test_validate_output_folder_rejects_missing(tmp_path: Path):
    with pytest.raises(ValidationError, match="folder"):
        validate_output_folder(str(tmp_path / "nope"))


def test_validate_inputs_aggregates_first_error():
    with pytest.raises(ValidationError, match="URL"):
        validate_inputs(
            url="",
            username="alice",
            password="x",
            clients_raw="Acme",
            start_date=date(2026, 4, 1),
            end_date=date(2026, 4, 30),
            output_folder=str(Path.home()),
        )


def test_validate_inputs_happy_path(tmp_path: Path):
    clients = validate_inputs(
        url="http://x/",
        username="alice",
        password="x",
        clients_raw="Acme, Beta",
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
        output_folder=str(tmp_path),
    )
    assert clients == ["Acme", "Beta"]
```

- [ ] **Step 2: Run tests, confirm they fail**

```bash
pytest tests/test_validators.py -v
```

Expected: 13 fail with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `report_downloader/validators.py`**

```python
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
```

- [ ] **Step 4: Run tests, confirm pass**

```bash
pytest tests/test_validators.py -v
```

Expected: 13 passed.

- [ ] **Step 5: Commit**

```bash
git add report_downloader/validators.py tests/test_validators.py
git commit -m "feat(validators): GUI input validators as pure functions"
```

---

## Task 6: `automation/browser.py` — Playwright lifecycle and login

**Files:**
- Create: `report_downloader/automation/browser.py`

This module owns the Playwright lifecycle and handles the login screen. Login detection: the username + password inputs are both visible. The screenshots show password placeholder `Enter password` and username field on the login modal. The strategy uses **role/label-based locators** so we don't depend on brittle class names; selectors will be confirmed during the manual smoke test (Task 13).

There are no unit tests for this file — it talks to a live browser. Coverage is via the worker integration test (Task 9, where Playwright is mocked) and the manual smoke test (Task 13).

- [ ] **Step 1: Implement `report_downloader/automation/browser.py`**

```python
"""Playwright lifecycle + login screen detection and submission."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright


class LoginFailed(Exception):
    pass


@contextmanager
def launch(*, headless: bool, downloads_dir: Path) -> Iterator[tuple[Browser, BrowserContext, Page]]:
    """Launch Chromium, yield (browser, context, page); guarantee close on exit."""
    downloads_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        try:
            yield browser, context, page
        finally:
            context.close()
            browser.close()


def is_login_screen(page: Page) -> bool:
    """Login is visible when both username and password inputs are present."""
    return (
        page.locator("input[name='username'], input#username").count() > 0
        and page.locator("input[type='password']").count() > 0
    )


def login(page: Page, *, username: str, password: str, timeout_ms: int = 15_000) -> None:
    """Fill credentials and submit. Raise LoginFailed if the login form is still showing afterward."""
    page.locator("input[name='username'], input#username").first.fill(username)
    page.locator("input[type='password']").first.fill(password)
    # Submit by clicking the visible Login button or pressing Enter
    submit = page.locator("button:has-text('Login'), input[type='submit']").first
    if submit.count() > 0:
        submit.click()
    else:
        page.locator("input[type='password']").first.press("Enter")
    # Wait for either the form to disappear or a visible error
    try:
        page.wait_for_function(
            "() => !document.querySelector(\"input[type='password']\")",
            timeout=timeout_ms,
        )
    except Exception as e:
        raise LoginFailed("Login form still visible after submit — check credentials") from e
```

- [ ] **Step 2: Quick import smoke test**

```bash
python -c "from report_downloader.automation.browser import launch, login, is_login_screen, LoginFailed; print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add report_downloader/automation/browser.py
git commit -m "feat(automation): browser lifecycle, login detection, login submit"
```

---

## Task 7: `automation/report.py` — open the report

**Files:**
- Create: `report_downloader/automation/report.py`

After login, the page shows a list of reports. We click the one whose visible text is exactly *Client Time Dashboard V5*. The screenshot shows it opens in a new tab, so we wait on the context for the popup, then wait for `#execute_button` in that new page.

- [ ] **Step 1: Implement `report_downloader/automation/report.py`**

```python
"""Find and open the 'Client Time Dashboard V5' report from the report list."""
from __future__ import annotations

from playwright.sync_api import BrowserContext, Page

REPORT_NAME = "Client Time Dashboard V5"


class ReportNotFound(Exception):
    pass


def open_report(context: BrowserContext, page: Page, *, timeout_ms: int = 15_000) -> Page:
    """Click the report link; return the new tab's Page once #execute_button is visible."""
    link = page.locator(f"a:has-text('{REPORT_NAME}')").first
    if link.count() == 0:
        raise ReportNotFound(f"Report '{REPORT_NAME}' not found in the report list")
    with context.expect_page(timeout=timeout_ms) as popup_info:
        link.click()
    new_page = popup_info.value
    new_page.wait_for_selector("#execute_button", timeout=timeout_ms)
    return new_page
```

- [ ] **Step 2: Import smoke test**

```bash
python -c "from report_downloader.automation.report import open_report, ReportNotFound, REPORT_NAME; print(REPORT_NAME)"
```

Expected: `Client Time Dashboard V5`.

- [ ] **Step 3: Commit**

```bash
git add report_downloader/automation/report.py
git commit -m "feat(automation): open Client Time Dashboard V5 report in new tab"
```

---

## Task 8: `automation/filters.py` — client + date filters

**Files:**
- Create: `report_downloader/automation/filters.py`

Sets the Client autocomplete (type → wait for suggestions → click the exact match) and both date ranges (TASK DATE and APPROVAL DATE) using `M/D/YYYY` text entry with calendar-popup fallback. Selectors are best-effort based on the screenshots (`form-control` inputs grouped within rows labelled by the filter name); they will be verified and refined during the smoke test (Task 13).

- [ ] **Step 1: Implement `report_downloader/automation/filters.py`**

```python
"""Set the Client autocomplete and the TASK DATE / APPROVAL DATE ranges."""
from __future__ import annotations

import re
from datetime import date

from playwright.sync_api import Page


class ClientNotFound(Exception):
    pass


def _format_date(d: date) -> str:
    # Match the site's displayed format, e.g. 4/1/2026 (no leading zeros)
    return f"{d.month}/{d.day}/{d.year}"


def set_client(page: Page, client: str, *, timeout_ms: int = 10_000) -> None:
    """Type the client name, wait for suggestions, click the exact (case-insensitive, trimmed) match."""
    # The Client filter row has a text input bound to autocomplete suggestions
    client_input = page.locator(
        "tr:has(td:has-text('CLIENT')) input.form-control, "
        "div:has(label:has-text('Client')) input.form-control"
    ).first
    client_input.click()
    client_input.fill("")
    client_input.type(client, delay=30)

    # Wait for autocomplete dropdown to render at least one suggestion
    suggestions = page.locator(".ui-autocomplete li, .typeahead .dropdown-menu li, .autocomplete-suggestion")
    try:
        suggestions.first.wait_for(state="visible", timeout=timeout_ms)
    except Exception as e:
        raise ClientNotFound(f"No suggestions appeared for client '{client}'") from e

    target = client.strip().casefold()
    n = suggestions.count()
    for i in range(n):
        item = suggestions.nth(i)
        text = (item.inner_text() or "").strip().casefold()
        if text == target:
            item.click()
            return
    raise ClientNotFound(f"Client '{client}' not found in suggestions")


def _set_date_pair(page: Page, label_pattern: str, start: date, end: date) -> None:
    """Set the start and end inputs of the filter row whose label matches label_pattern."""
    row = page.locator(f"tr:has(td:text-matches('{label_pattern}', 'i'))").first
    inputs = row.locator("input.form-control")
    # Convention from screenshots: first two inputs in the row are start and end
    inputs.nth(0).fill(_format_date(start))
    inputs.nth(0).press("Tab")
    inputs.nth(1).fill(_format_date(end))
    inputs.nth(1).press("Tab")


def set_task_date(page: Page, start: date, end: date) -> None:
    _set_date_pair(page, r"TASK\s*DATE", start, end)


def set_approval_date(page: Page, start: date, end: date) -> None:
    _set_date_pair(page, r"APPROVAL\s*DATE", start, end)
```

- [ ] **Step 2: Import smoke test**

```bash
python -c "from report_downloader.automation.filters import set_client, set_task_date, set_approval_date, ClientNotFound; print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add report_downloader/automation/filters.py
git commit -m "feat(automation): client autocomplete + task/approval date filters"
```

---

## Task 9: `automation/download.py` — execute, wait, export PDF

**Files:**
- Create: `report_downloader/automation/download.py`

Click Execute. Wait for the progress bar to disappear and the page to settle. Open the Results dropdown and click *View PDF Result* inside a `page.expect_download()` block. Save the captured download to the resolved unique path.

- [ ] **Step 1: Implement `report_downloader/automation/download.py`**

```python
"""Run the report and capture the PDF download."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from playwright.sync_api import Page

from report_downloader.naming import build_filename, resolve_unique_path


class ResultsTimedOut(Exception):
    pass


class PdfExportFailed(Exception):
    pass


# Selectors for the post-Execute progress indicator. The site uses a Bootstrap
# progress bar; we wait for any of these signals to clear.
_PROGRESS_SELECTORS = ".progress, .progress-bar, [role='progressbar']"


def _wait_for_results_loaded(page: Page, *, timeout_ms: int = 300_000) -> None:
    """Wait until the post-Execute progress bar is gone and #execute_button is enabled."""
    # 1. Wait for the progress bar to disappear (or never appear)
    try:
        page.wait_for_selector(_PROGRESS_SELECTORS, state="detached", timeout=timeout_ms)
    except Exception:
        # If it never appeared / was already gone, fall through to the next signal
        pass
    # 2. Wait for navigation/refresh to settle
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    # 3. Confirm execute_button is interactable again
    page.wait_for_function(
        "() => { const b = document.getElementById('execute_button'); "
        "return b && !b.disabled; }",
        timeout=timeout_ms,
    )


def run_report_and_download(
    page: Page,
    *,
    client: str,
    start_date: date,
    output_dir: Path,
    execute_timeout_ms: int = 300_000,
    download_timeout_ms: int = 60_000,
) -> Path:
    """Click Execute, wait for completion, export PDF, save under output_dir. Return saved path."""
    page.locator("#execute_button").click()
    try:
        _wait_for_results_loaded(page, timeout_ms=execute_timeout_ms)
    except Exception as e:
        raise ResultsTimedOut(f"Report did not finish within {execute_timeout_ms // 1000}s") from e

    # Open Results dropdown
    results_toggle = page.locator(
        "button:has-text('Results'), a:has-text('Results')"
    ).first
    results_toggle.click()

    pdf_item = page.locator("a:has-text('View PDF Result'), li:has-text('View PDF Result') a").first
    if pdf_item.count() == 0:
        raise PdfExportFailed("'View PDF Result' option not found in Results dropdown")

    try:
        with page.expect_download(timeout=download_timeout_ms) as dl_info:
            pdf_item.click()
        download = dl_info.value
    except Exception as e:
        raise PdfExportFailed("PDF download did not start within timeout") from e

    target_name = build_filename(client, start_date)
    target_path = resolve_unique_path(output_dir / target_name)
    download.save_as(target_path)
    return target_path
```

- [ ] **Step 2: Import smoke test**

```bash
python -c "from report_downloader.automation.download import run_report_and_download, ResultsTimedOut, PdfExportFailed; print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add report_downloader/automation/download.py
git commit -m "feat(automation): execute, wait for results, capture and save PDF"
```

---

## Task 10: `worker.py` — orchestrate one job with stop handling

**Files:**
- Create: `report_downloader/worker.py`
- Test: `tests/test_worker.py`

`run_job(spec, events_queue, stop_flag)` is the single entrypoint the GUI calls in a background thread. It owns the order of operations (launch → login if needed → open report → for each client: filter, execute, download), emits events, and respects `stop_flag.is_set()` between every step by raising `StopRequested`. To make this testable without Playwright, browser/report/filter/download functions are passed in as a small `Automation` protocol; production code wires the real implementations.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_worker.py
import queue
import threading
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable, List
from unittest.mock import MagicMock

import pytest

from report_downloader.events import LogEvent, LogLevel, ProgressEvent, SummaryEvent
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
    out = []
    while True:
        try:
            out.append(q.get_nowait())
        except queue.Empty:
            return out


def test_happy_path_logs_in_when_needed_and_processes_all_clients(tmp_path):
    auto = FakeAutomation(is_login_screen=True)
    q: queue.Queue = queue.Queue()
    stop = threading.Event()

    run_job(_spec(["Acme", "Beta"], tmp_path), auto, q, stop)

    assert "login:alice" in auto.calls
    assert "client:Acme" in auto.calls
    assert "download:Acme" in auto.calls
    assert "client:Beta" in auto.calls
    assert "download:Beta" in auto.calls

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
```

- [ ] **Step 2: Run tests, confirm they fail**

```bash
pytest tests/test_worker.py -v
```

Expected: 5 fail with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `report_downloader/worker.py`**

```python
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
    def snapshot_url(self, page) -> str: ...
    def reset_to(self, page, url: str) -> None: ...
    def set_client(self, page, client: str) -> None: ...
    def set_dates(self, page, start: date, end: date) -> None: ...
    def run_and_download(self, page, *, client: str, start_date: date, output_dir: Path) -> Path: ...


def _check_stop(stop_flag: threading.Event) -> None:
    if stop_flag.is_set():
        raise StopRequested()


def run_job(spec: JobSpec, auto: Automation, events, stop_flag: threading.Event) -> None:
    """Run a full job. Emits LogEvent / ProgressEvent / SummaryEvent into `events`."""
    successes: List[str] = []
    failures: List[tuple[str, str]] = []

    def log(msg: str, level: LogLevel = LogLevel.INFO) -> None:
        events.put(LogEvent(level=level, message=msg))

    with tempfile.TemporaryDirectory(prefix="rd_dl_") as tmp_dl:
        downloads_dir = Path(tmp_dl)
        log("Launching browser…")
        try:
            with auto.launch(headless=spec.headless, downloads_dir=downloads_dir) as (browser, context, page):
                _check_stop(stop_flag)
                log(f"Navigating to {spec.url}")
                auto.goto(page, spec.url)
                _check_stop(stop_flag)

                if auto.is_login(page):
                    log("Login screen detected. Logging in.")
                    auto.login(page, username=spec.username, password=spec.password)
                else:
                    log("Already authenticated; skipping login.")
                _check_stop(stop_flag)

                log("Opening 'Client Time Dashboard V5'.")
                report_page = auto.open_report(context, page)
                snapshot_url = auto.snapshot_url(report_page)

                total = len(spec.clients)
                for i, client in enumerate(spec.clients, 1):
                    _check_stop(stop_flag)
                    events.put(ProgressEvent(current=i, total=total, label=client))
                    log(f"[{i}/{total}] {client} — preparing.")
                    try:
                        auto.reset_to(report_page, snapshot_url)
                        _check_stop(stop_flag)

                        auto.set_client(report_page, client)
                        _check_stop(stop_flag)

                        auto.set_dates(report_page, spec.start_date, spec.end_date)
                        _check_stop(stop_flag)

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
                        failures.append((client, str(e)))
                        continue
        except StopRequested:
            log("Stopped by user. Aborting remaining clients.", LogLevel.ERROR)
        except Exception as e:  # noqa: BLE001
            log(f"Unexpected error: {e}", LogLevel.ERROR)

    events.put(SummaryEvent(successes=successes, failures=failures))
    msg = f"Done. {len(successes)} succeeded, {len(failures)} failed"
    if failures:
        msg += f" ({', '.join(name for name, _ in failures)})"
    log(msg + ".")
```

- [ ] **Step 4: Run tests, confirm pass**

```bash
pytest tests/test_worker.py -v
```

Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add report_downloader/worker.py tests/test_worker.py
git commit -m "feat(worker): orchestrate job with stop handling and per-client recovery"
```

---

## Task 11: `automation/__init__.py` — concrete `Automation` adapter

**Files:**
- Modify: `report_downloader/automation/__init__.py`

Wraps the four automation modules into a class that satisfies the `Automation` Protocol used by `worker.py`. This is the only place where `worker` meets Playwright.

- [ ] **Step 1: Implement `report_downloader/automation/__init__.py`**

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
        page.goto(url, wait_until="domcontentloaded")

    def is_login(self, page) -> bool:
        return browser.is_login_screen(page)

    def login(self, page, *, username: str, password: str) -> None:
        browser.login(page, username=username, password=password)

    def open_report(self, context, page):
        return report.open_report(context, page)

    def snapshot_url(self, page) -> str:
        return page.url

    def reset_to(self, page, url: str) -> None:
        page.goto(url, wait_until="domcontentloaded")

    def set_client(self, page, client: str) -> None:
        filters.set_client(page, client)

    def set_dates(self, page, start: date, end: date) -> None:
        filters.set_task_date(page, start, end)
        filters.set_approval_date(page, start, end)

    def run_and_download(self, page, *, client: str, start_date: date, output_dir: Path) -> Path:
        return download.run_report_and_download(
            page, client=client, start_date=start_date, output_dir=output_dir
        )
```

- [ ] **Step 2: Import smoke test**

```bash
python -c "from report_downloader.automation import PlaywrightAutomation; PlaywrightAutomation(); print('ok')"
```

Expected: `ok`.

- [ ] **Step 3: Commit**

```bash
git add report_downloader/automation/__init__.py
git commit -m "feat(automation): PlaywrightAutomation adapter implementing worker protocol"
```

---

## Task 12: `gui.py` and `main.py` — Tkinter UI

**Files:**
- Create: `report_downloader/gui.py`
- Create: `report_downloader/main.py`

The GUI builds the layout from the spec, validates inputs on Start (highlights the first invalid field), spawns a worker thread that calls `run_job()`, polls the event queue every 100 ms via `root.after`, and renders log / progress / summary events. Stop sets the cooperative flag.

There are no unit tests for `gui.py` widget wiring — covered by validators tests (Task 5) and manual smoke test (Task 13).

- [ ] **Step 1: Implement `report_downloader/gui.py`**

```python
"""Tkinter window: inputs, validation, log pane, progress bar."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from datetime import date, timedelta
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
from report_downloader.validators import ValidationError, validate_inputs
from report_downloader.worker import JobSpec, run_job


def _previous_month_range(today: date) -> tuple[date, date]:
    first_of_this = today.replace(day=1)
    last_of_prev = first_of_this - timedelta(days=1)
    first_of_prev = last_of_prev.replace(day=1)
    return first_of_prev, last_of_prev


class ReportDownloaderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Report Downloader")
        root.geometry("780x720")

        self.events: queue.Queue = queue.Queue()
        self.stop_flag = threading.Event()
        self.worker_thread: threading.Thread | None = None

        self._build_ui()
        self._load_config()
        self._poll_events()

    # ---------- UI ----------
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
        self.username_entry = ttk.Entry(frm, textvariable=self.username_var)
        self.username_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        ttk.Label(frm, text="Password").grid(row=row, column=0, sticky="e", **pad)
        self.password_var = tk.StringVar()
        self.password_entry = ttk.Entry(frm, textvariable=self.password_var, show="•")
        self.password_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1

        self.remember_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Remember credentials", variable=self.remember_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        ttk.Label(frm, text="Clients").grid(row=row, column=0, sticky="ne", **pad)
        self.clients_var = tk.StringVar()
        self.clients_entry = ttk.Entry(frm, textvariable=self.clients_var)
        self.clients_entry.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        row += 1
        ttk.Label(frm, text="(comma-separated — one report per client)", foreground="#666").grid(
            row=row, column=1, sticky="w", padx=8
        )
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

        ttk.Label(frm, text="Output folder").grid(row=row, column=0, sticky="e", **pad)
        self.output_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.output_var).grid(row=row, column=1, sticky="we", **pad)
        ttk.Button(frm, text="Browse…", command=self._browse).grid(row=row, column=2, **pad)
        row += 1

        self.show_browser_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, text="Show browser window", variable=self.show_browser_var).grid(
            row=row, column=1, sticky="w", **pad
        )
        row += 1

        ttk.Separator(frm, orient="horizontal").grid(
            row=row, column=0, columnspan=3, sticky="we", pady=8
        )
        row += 1

        self.progress_bar = ttk.Progressbar(frm, mode="determinate", maximum=1)
        self.progress_bar.grid(row=row, column=0, columnspan=2, sticky="we", **pad)
        self.progress_label = ttk.Label(frm, text="Idle")
        self.progress_label.grid(row=row, column=2, sticky="w", **pad)
        row += 1

        log_frame = ttk.LabelFrame(frm, text="Progress log")
        log_frame.grid(row=row, column=0, columnspan=3, sticky="nsew", **pad)
        frm.rowconfigure(row, weight=1)
        self.log_text = tk.Text(log_frame, height=14, wrap="word", state="disabled")
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.tag_config("error", foreground="#a00")
        row += 1

        button_frame = ttk.Frame(frm)
        button_frame.grid(row=row, column=0, columnspan=3, pady=10)
        self.start_btn = ttk.Button(button_frame, text="Start", command=self._on_start)
        self.start_btn.pack(side="left", padx=10)
        self.stop_btn = ttk.Button(button_frame, text="Stop", command=self._on_stop, state="disabled")
        self.stop_btn.pack(side="left", padx=10)

        self.error_label = ttk.Label(frm, text="", foreground="#a00")
        row += 1
        self.error_label.grid(row=row, column=0, columnspan=3, sticky="w", padx=8)

    # ---------- Config ----------
    def _load_config(self) -> None:
        try:
            cfg = cfg_mod.load()
        except Exception:
            cfg = cfg_mod.Config()
        self.url_var.set(cfg.url or "http://reports.contoso.example/")
        self.username_var.set(cfg.username)
        self.password_var.set(cfg.password)
        self.remember_var.set(cfg.remember)
        self.output_var.set(cfg.last_output_folder)

    def _save_config(self) -> None:
        cfg_mod.save(
            cfg_mod.Config(
                url=self.url_var.get(),
                username=self.username_var.get(),
                password=self.password_var.get(),
                last_output_folder=self.output_var.get(),
                remember=self.remember_var.get(),
            )
        )

    # ---------- Handlers ----------
    def _browse(self) -> None:
        folder = filedialog.askdirectory(initialdir=self.output_var.get() or str(Path.home()))
        if folder:
            self.output_var.set(folder)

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
                output_folder=self.output_var.get(),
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

    def _on_stop(self) -> None:
        self.stop_flag.set()
        self.stop_btn.config(state="disabled")

    # ---------- Event pump ----------
    def _poll_events(self) -> None:
        for ev in drain(self.events):
            if isinstance(ev, LogEvent):
                self._append_log(ev.message, error=ev.level == LogLevel.ERROR)
            elif isinstance(ev, ProgressEvent):
                self.progress_bar.config(maximum=ev.total, value=ev.current)
                self.progress_label.config(text=f"Org {ev.current} of {ev.total} — {ev.label}")
            elif isinstance(ev, SummaryEvent):
                self._on_done()
        self.root.after(100, self._poll_events)

    def _on_done(self) -> None:
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.progress_label.config(text="Idle")

    # ---------- Log ----------
    def _clear_log(self) -> None:
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def _append_log(self, msg: str, *, error: bool = False) -> None:
        from datetime import datetime
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}\n"
        self.log_text.config(state="normal")
        if error:
            self.log_text.insert("end", line, "error")
        else:
            self.log_text.insert("end", line)
        self.log_text.see("end")
        self.log_text.config(state="disabled")


def launch_gui() -> None:
    root = tk.Tk()
    ReportDownloaderApp(root)
    root.mainloop()
```

- [ ] **Step 2: Implement `report_downloader/main.py`**

```python
"""Entry point for Report Downloader."""
from report_downloader.gui import launch_gui


if __name__ == "__main__":
    launch_gui()
```

- [ ] **Step 3: Launch the GUI to verify it renders**

```bash
python -m report_downloader.main
```

Expected: window opens with all the fields described in the spec; defaults populated. Close the window.

- [ ] **Step 4: Run full test suite**

```bash
pytest -v
```

Expected: all tests from Tasks 2, 3, 4, 5, 10 pass.

- [ ] **Step 5: Commit**

```bash
git add report_downloader/gui.py report_downloader/main.py
git commit -m "feat(gui): Tkinter window with inputs, validation, log pane, progress bar"
```

---

## Task 13: Manual smoke test against the live site

**Files:**
- Create: `TESTING.md`

End-to-end verification against the real site. This is the step that confirms selectors actually match (progress bar, results dropdown, client autocomplete, date inputs). Expect to refine selectors in `automation/*` based on what's observed.

- [ ] **Step 1: Write `TESTING.md`**

````markdown
# Manual smoke test

Prerequisites:
- Valid credentials for `http://reports.contoso.example/`
- One known client name that exists in the system
- Output folder selected

Procedure:

1. Run `python -m report_downloader.main`
2. Enter URL, username, password
3. Enter one client name
4. Pick start and end date as the **same recent day** (small data, fast run)
5. Choose output folder; leave "Show browser window" checked
6. Click **Start**

Expected:
- Log shows: launching, login (or "already authenticated"), opening report
- Browser navigates: login → report list → Client Time Dashboard V5 (new tab)
- Filters populate: client name visible in client filter, dates in both TASK DATE and APPROVAL DATE rows
- Execute clicked; progress bar visible on the page; eventually data appears
- Results → View PDF Result triggers a download
- A file named `<Client> <Month> <Year> Total Effort.pdf` appears in the output folder
- Final log line: `Done. 1 succeeded, 0 failed.`

If something fails, the most common causes (in order):
- **Login form not detected** — inspect the live login page; adjust `is_login_screen` selectors in `automation/browser.py`
- **Report link not found** — inspect the report list; confirm exact link text
- **Client autocomplete suggestions not appearing** — inspect the DOM after typing; adjust the `suggestions` locator in `automation/filters.py`
- **Date fields reject typed input** — switch to the calendar-popup path in `filters._set_date_pair`
- **Progress bar selector wrong** — inspect the post-Execute DOM; update `_PROGRESS_SELECTORS` in `automation/download.py`
- **View PDF Result option in a sub-menu** — inspect the Results dropdown DOM; adjust the locator in `automation/download.py`

Multi-client run:

1. Repeat with three client names comma-separated, including one deliberately wrong (e.g. `Acme Corp, NotARealClient, Beta Inc`).
2. Expected: 2 succeed, 1 fails with `Client 'NotARealClient' not found in suggestions`. Run completes; summary lists the failure.

Stop button:

1. Start a multi-client run.
2. Click **Stop** while the second client is loading.
3. Expected: log shows `Stopped by user.`; summary lists only completed clients.
````

- [ ] **Step 2: Execute the smoke test, record observations**

Run through the procedure. If selectors need adjustment, make those changes in the relevant `automation/*.py` file, run the relevant unit tests, and commit each fix as `fix(automation): <what>`.

- [ ] **Step 3: Commit `TESTING.md`**

```bash
git add TESTING.md
git commit -m "docs: manual smoke-test procedure"
```

---

## Task 14: PyInstaller packaging

**Files:**
- Create: `build.spec`
- Create: `BUILD.md`

Produce a single `ReportDownloader.exe` that bundles Chromium so the user doesn't need a separate Playwright install.

- [ ] **Step 1: Locate the Playwright Chromium directory**

```powershell
python -c "import os, pathlib; p = pathlib.Path(os.environ['USERPROFILE']) / 'AppData/Local/ms-playwright'; print(p); print(list(p.iterdir()))"
```

Record the printed path; you'll embed it in the spec below.

- [ ] **Step 2: Create `build.spec`**

```python
# build.spec — PyInstaller spec for Report Downloader
# Run with: pyinstaller build.spec
import os
import pathlib

PLAYWRIGHT_DIR = pathlib.Path(os.environ["USERPROFILE"]) / "AppData/Local/ms-playwright"

block_cipher = None

a = Analysis(
    ["report_downloader/main.py"],
    pathex=[],
    binaries=[],
    datas=[(str(PLAYWRIGHT_DIR), "ms-playwright")],
    hiddenimports=["tkcalendar", "babel.numbers"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas,
    name="ReportDownloader",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
```

- [ ] **Step 3: Build the `.exe`**

```bash
pyinstaller build.spec
```

Expected: `dist/ReportDownloader.exe` produced.

- [ ] **Step 4: Run the packaged `.exe` from a clean directory**

Copy `dist/ReportDownloader.exe` into a folder that has no Python install path on PATH. Double-click. Confirm the window opens and is functional.

- [ ] **Step 5: Create `BUILD.md`**

```markdown
# Building Report Downloader

Prerequisites:
- Python 3.11+ on Windows
- `pip install -r requirements.txt`
- `python -m playwright install chromium`

Build:
```
pyinstaller build.spec
```

Output: `dist/ReportDownloader.exe` (single file, bundles Chromium).

To distribute, share that `.exe`. No Python required on the target machine.
```

- [ ] **Step 6: Commit**

```bash
git add build.spec BUILD.md
git commit -m "build: PyInstaller spec and build docs for single-file .exe"
```

---

## Self-review notes

- **Spec coverage:** every spec section maps to at least one task. Architecture (Tasks 6–12), GUI (12), Workflow (10–11), Filename format (2), Stop button (10), Credential storage (4), Error handling (5, 8, 9, 10), Security (4), Testing (2–5, 10, 13), Packaging (14). Open implementation questions in the spec are resolved during Task 13.
- **Placeholder scan:** no TBDs; every step contains the actual code or command.
- **Type consistency:** `JobSpec`, `LogEvent`, `ProgressEvent`, `SummaryEvent`, `StopRequested`, `Automation` Protocol all defined once and used consistently. `build_filename`/`resolve_unique_path` referenced from Task 9 match Task 2 definitions. `validate_inputs` signature in Task 5 matches the call site in Task 12.
