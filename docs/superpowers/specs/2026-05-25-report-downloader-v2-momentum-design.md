# Report Downloader V2 — Momentum report addition

**Date:** 2026-05-25
**Status:** Approved by user, ready for implementation plan
**Builds on:** `2026-05-21-report-downloader-design.md` (V1 — Client Time Dashboard V5)
**New target:** Client Momentum Dashboard V4

## Problem

V1 downloads only one report (Client Time Dashboard V5 → "Total Effort"). The
monthly workflow also requires downloading a second report — Client Momentum
Dashboard V4 → "Momentum" — for the same set of clients and the same date
range. Both reports share login, the report-list page, the Client filter
mechanism, and the Results → View PDF Result export. Where they differ:

1. The clickable link in the report list is a different name
2. V2 has a different set of filter columns. We only set Client + Event Date;
   the report's other filters (Project, Category, Priority) are left at their
   defaults.
3. V2 uses one date range (Event Date), V1 uses two (TASK DATE + APPROVAL DATE)
4. The filename suffix is "Momentum" instead of "Total Effort"

## Goals

- A single GUI lets the user run either report or both, in one session
- When both are selected, run them sequentially: all clients on Report 1, then
  all clients on Report 2
- One login, one disconnect — both reports share the same authenticated
  browser session
- Per-client failures within a report don't stop the rest of that report;
  per-report failures don't stop the next report
- Develop and test the changes under a `beta/` folder that's a literal copy of
  V1, so V1 stays runnable until the user explicitly approves merge

## Non-Goals

- Other reports (only V1's "Total Effort" and V2's "Momentum")
- Cross-platform support (Windows only, same as V1)
- Multi-session parallelism (still strictly sequential)
- Filter columns other than Client and the per-report date filter
- Configurable extra filters via the GUI (Project / Category / Priority on V2
  are left at their defaults)

## Workspace layout & merge plan

### During development

```
Report Downloader/
├── report_downloader/   ← V1, untouched. Your working .exe.
├── tests/               ← V1's 52 tests, untouched
├── build.spec           ← V1's build
├── dist/                ← V1's ReportDownloader.exe
└── beta/                ← NEW — full copy of V1, modified for V2
    ├── report_downloader/   (mirror of the V1 package)
    ├── tests/               (mirror of V1's tests, extended)
    ├── scripts/qa_full_flow.py  (extended for the dual-report run)
    ├── build.spec           (outputs ReportDownloaderBeta.exe)
    ├── BUILD.md
    └── README.md            (documents the dual-report behaviour)
```

`beta/` is a literal copy created via `Copy-Item -Recurse` at the start of
implementation. V1 is frozen — `pyinstaller build.spec` from the project root
still produces the V1 single-report executable.

### Merge — only after user explicit approval

1. Create `old/retired versions/v1/` at the project root
2. Move V1's `report_downloader/`, `tests/`, `build.spec`, `BUILD.md`,
   `README.md`, and the prior `dist/ReportDownloader.exe` into that folder
3. Copy `beta/*` over the project root
4. Delete `beta/`
5. Rebuild → fresh `dist/ReportDownloader.exe` supporting both reports

If anything goes wrong post-merge, `old/retired versions/v1/` holds a
self-contained rollback artifact.

## Architecture

Same three-layer model as V1 (GUI, worker thread, automation modules). The
only structural addition is a new `reports.py` module that captures
per-report differences in a data-only `ReportDefinition` dataclass.

```
┌─────────────────────────────────────────┐
│  GUI (Tkinter, main thread)             │
│   - Adds two Report checkboxes          │
│   - Validates at-least-one-checked      │
└──────────────┬──────────────────────────┘
               │ JobSpec.reports: List[ReportDefinition]
┌──────────────▼──────────────────────────┐
│  Worker thread (run_job)                │
│   - outer loop: for report in reports   │
│   - inner loop: for client in clients   │
│   - disconnect in finally as in V1      │
└──────────────┬──────────────────────────┘
               │ calls
┌──────────────▼──────────────────────────┐
│  Automation modules (Playwright)        │
│   - report.open_report(link_text)       │
│   - filters.set_dates(start, end, idxs) │
│   - download.run_report_and_download(   │
│       …, filename_suffix=…)             │
└─────────────────────────────────────────┘
```

## ReportDefinition

```python
# beta/report_downloader/reports.py

from dataclasses import dataclass

@dataclass(frozen=True)
class ReportDefinition:
    link_text: str                          # exact text of the <a> in the report list
    filename_suffix: str                    # "Total Effort" or "Momentum"
    date_filter_indices: tuple[int, ...]    # which n_Value_1/n_Value_2 inputs to fill


TOTAL_EFFORT = ReportDefinition(
    link_text="Client Time Dashboard V5",
    filename_suffix="Total Effort",
    date_filter_indices=(1, 2),    # TASK DATE + APPROVAL DATE
)

MOMENTUM = ReportDefinition(
    link_text="Client Momentum Dashboard V4",
    filename_suffix="Momentum",
    date_filter_indices=(4,),      # Event Date
)

ALL_REPORTS = (TOTAL_EFFORT, MOMENTUM)
```

Adding a third report later = one more `ReportDefinition` instance and one
checkbox; no code changes elsewhere.

## JobSpec change

```python
@dataclass
class JobSpec:
    url: str
    username: str
    password: str
    clients: List[str]
    reports: List[ReportDefinition]   # NEW
    start_date: date
    end_date: date
    output_dir: Path
    headless: bool
```

GUI builds `reports` from checkbox state, in display order (Total Effort
first, Momentum second).

## Automation module changes

### `automation/report.py`

`open_report(context, page, link_text, *, timeout_ms=30_000) -> Page`

- Takes the link text as a parameter (was hardcoded `"Client Time Dashboard V5"`)
- Reports-sidebar click logic unchanged (will be reused for both reports)
- Keeps the existing "wait 3s for link visibility, click Reports nav if not"
  logic
- Returns the new tab's Page once `#execute_button` is visible

The `REPORT_NAME` module constant is removed; callers pass `link_text`
explicitly from the `ReportDefinition`.

### `automation/filters.py`

`set_client` is unchanged — the Client filter is always at index 0
(`0_Option_Value`) on both reports.

`set_dates(page, start, end, indices, *, timeout_ms=10_000)` — new public
function:

- Takes a tuple of filter indices (e.g. `(1, 2)` or `(4,)`)
- For each index `i`, fills `<i>_Value_1` (start) and `<i>_Value_2` (end)
- Uses the existing `_by_id` attribute-selector helper
- Replaces the V1 helpers `set_task_date` / `set_approval_date`, which are
  removed since the worker no longer calls them

### `automation/download.py`

`run_report_and_download(page, *, client, start_date, output_dir, filename_suffix, ...)`

- New required keyword argument `filename_suffix: str`
- Passed through to `naming.build_filename` as the suffix
- All other behaviour (wait_for_busy, wait_for_ready, Results dropdown,
  download capture, file verification, popup cleanup, listener cleanup) is
  unchanged

### `naming.py`

`build_filename(client, start_date, *, suffix: str = "Total Effort") -> str`

- Suffix becomes a parameter (was hardcoded)
- Result: `<Client> <FullMonthName> <Year> <suffix>.pdf`
- Existing behaviour for illegal-character substitution and
  `resolve_unique_path` is unchanged
- Default kept as `"Total Effort"` so existing tests pass without modification

## Worker change

`run_job` gains an outer report loop:

```
launch browser
  goto + login (once)
  for report in spec.reports:
      log "▶ Report i of N: {filename_suffix}"
      report_page = open_report(context, page, link_text=report.link_text)
      wait_for_ready(report_page)
      for j, client in enumerate(spec.clients):
          progress(j, len(clients), report_index, report_count, client, report)
          try:
              set_client(report_page, client)
              set_dates(report_page, start, end, report.date_filter_indices)
              run_report_and_download(
                  report_page,
                  client=client,
                  start_date=start,
                  output_dir=output_dir,
                  filename_suffix=report.filename_suffix,
              )
              successes.append((report.filename_suffix, client))
          except StopRequested: raise
          except Exception as e:
              log error; failures.append((report.filename_suffix, client, str(e)))
              continue
      report_page.close()         # close report tab, back to main tab
  (caught: stop / unexpected)
  finally: if logged_in → disconnect; close browser
  emit SummaryEvent
```

### Progress display

The progress bar resets between reports — its `maximum` is `len(spec.clients)`,
and it ticks 1..N within each report. The label shows both axes:

```
Report 1 of 2 — Total Effort
Org 2 of 3 — Northwind
```

This is two `ProgressEvent` shapes — one when starting a report, one when
starting a client — or a single combined event. Implementation will use a
single combined event with fields `(report_current, report_total,
report_label, client_current, client_total, client_label)`.

### Stop semantics

Identical to V1:

- Stop pressed before login → no disconnect, abort immediately
- Stop pressed after login → disconnect always runs in `finally`
- Stop pressed during a client's processing → the current PDF is allowed to
  finish (Playwright's `download.save_as` blocks); the loop checks the flag
  between clients and between reports

## GUI changes

### Layout additions (relative to V1)

```
... existing URL / username / password / clients fields ...

Reports
  [x] Total Effort  (Client Time Dashboard V5)
  [x] Momentum      (Client Momentum Dashboard V4)

... existing dates / output / show-browser ...
```

Both checkboxes default to checked.

### Validation additions

In `validators.validate_inputs`, after the existing checks:

| Rule | Failure message |
|---|---|
| At least one report checked | "Pick at least one report to run" |

The validators return a `List[ReportDefinition]` so the GUI can pass it into
`JobSpec`. Existing rules (URL, credentials, clients, dates, output folder)
unchanged.

### Progress pane

Two lines in the label area:
- top: `Report X of N — <suffix>`
- bottom: `Org Y of M — <client>`

Progress bar uses `client_total` as `maximum`, fills 0..M, resets between
reports.

### Log lines

New lines emitted by the worker (existing lines unchanged):
- `▶ Report X of N: <suffix>` at the start of each report
- `Report 1 done. Moving to Report 2.` at the boundary (when N > 1)

Summary line at the end (when N > 1) breaks down by report:
- `Done. Total Effort: 3 succeeded, 0 failed. Momentum: 2 succeeded, 1 failed (Tailspin Toys).`

When only one report is selected, the existing single-line summary is used
verbatim.

## Error handling

| Failure | Behaviour |
|---|---|
| Bad input (no report checked, no clients, bad dates, etc.) | Inline GUI validation; run never starts |
| Login failure | Whole run halts; no reports attempted; no disconnect needed |
| Report 1 link not found | Skip Report 1 entirely; try Report 2 |
| Report 2 link not found | Logged as a per-report failure; nothing else to try; disconnect still runs |
| Client X fails inside report Y | Per-client failure; loop continues to client X+1 |
| Execute hangs (5-minute timeout) | Per-client failure; continue |
| PDF download fails (3-minute timeout) | Per-client failure; continue |
| Disk write fails | Per-client failure; continue |
| User clicks Stop | Abort before next client or next report; disconnect still runs if logged in |
| Unexpected exception | Caught at worker level; logged with stack trace location; disconnect runs |

Disconnect runs in `finally` exactly as in V1 — the only difference is the
`finally` block now sits after the OUTER for-report loop.

## Security / privacy

Identical to V1: passwords redacted from all log lines and failure records via
the existing `_redact()` helper; credentials encrypted with Windows DPAPI in
`%LOCALAPPDATA%\ReportDownloader\config.json` (path is unchanged from V1 —
beta's config persistence reads/writes the same file so users don't have to
re-enter credentials when they switch between V1 and beta during testing).

## Testing

### Unit tests (pytest)

New / updated tests:

- `tests/test_reports.py` — `ReportDefinition` is frozen; `ALL_REPORTS` lists
  the expected two entries with the expected attributes
- `tests/test_naming.py` — adds tests for the new `suffix` parameter:
  default behaviour preserved, `suffix="Momentum"` produces the right
  filename, illegal-character substitution unchanged
- `tests/test_worker.py` — extends `FakeAutomation` to record which report
  each call refers to. New scenarios:
  - One report selected → identical behaviour to V1
  - Two reports selected → all clients processed for report 1, then for
    report 2; disconnect runs once
  - Report 1 fails to open → report 2 still attempts; disconnect runs
  - Client fails in report 1 → other clients still process; report 2 still
    attempts
  - Stop fired during report 1 → report 2 not attempted; disconnect runs
- `tests/test_validators.py` — at-least-one-report-checked validator with
  positive and negative cases

### Manual end-to-end smoke

`beta/scripts/qa_full_flow.py` is updated:
- Prompts for which report(s) to test (defaults to both)
- Runs the full chosen-report sequence after one manual login
- Same disconnect-fallback prompt as V1's probe

### No new live-site automated tests

Same reasoning as V1.

## Packaging

`beta/build.spec` is identical to V1's, except `name="ReportDownloaderBeta"`,
so during the testing phase the user can have both `ReportDownloader.exe`
(V1 from root) and `ReportDownloaderBeta.exe` (V2 from beta/dist) installed
side by side.

Post-merge, the spec is renamed back to `ReportDownloader` and replaces V1.

## Open implementation questions

These do not block design approval; they get resolved during implementation
by inspecting the live site:

1. Confirm V2's filter indices — the Client filter being at index 0 and the
   Event Date filter being at index 4 are inferred from the screenshots; a
   one-time probe will verify the actual `<select>` / `<input>` IDs
2. Whether V2's Execute button is the same `#execute_button` ID as V1
   (very likely — the report list visibly reuses the framework)
3. Whether the Results dropdown contains the same "View PDF Result" item
   text on V2 (likely the same)

If any of these turn out different, the change is local to one selector in
`filters.py`, `download.py`, or `report.py`.
