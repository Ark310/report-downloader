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
