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
