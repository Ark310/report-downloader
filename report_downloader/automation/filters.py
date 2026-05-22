"""Set the Client filter and the TASK DATE / APPROVAL DATE ranges.

Selectors are derived from the actual DOM of the Client Time Dashboard V5
report parameters page:
  - Client filter is a bootstrap-select wrapper around a hidden
    <select multiple id="0_Option_Value">. Each <option> has a label
    matching a client name (e.g. "Fabrikam", "Northwind", "Tailspin Toys"). To set the
    selection we drive the underlying <select> via select_option, which
    fires change events and updates the visual UI.
  - TASK DATE inputs are #1_Value_1 (start) and #1_Value_2 (end).
  - APPROVAL DATE inputs are #2_Value_1 (start) and #2_Value_2 (end).

We do NOT interact with the visible dropdown-toggle buttons because
they're disabled (`disabled` class) while the report auto-executes;
working with the native <select> sidesteps that.
"""
from __future__ import annotations

from datetime import date

from playwright.sync_api import Page


class ClientNotFound(Exception):
    pass


_CLIENT_SELECT_ID = "0_Option_Value"
_TASK_DATE_START_ID = "1_Value_1"
_TASK_DATE_END_ID = "1_Value_2"
_APPROVAL_DATE_START_ID = "2_Value_1"
_APPROVAL_DATE_END_ID = "2_Value_2"


def _by_id(element_id: str) -> str:
    """Return a Playwright locator string that works for IDs starting with a digit.

    CSS ID selectors (`#foo`) require the identifier to start with a letter
    (or escape sequence). The target site uses IDs like '0_Option_Value' and
    '1_Value_1' which break `#...` parsing, so we use an attribute selector.
    """
    escaped = element_id.replace("\\", "\\\\").replace('"', '\\"')
    return f'[id="{escaped}"]'


def _format_date(d: date) -> str:
    # Match the site's M/D/YYYY format (no leading zeros), e.g. 4/1/2026.
    return f"{d.month}/{d.day}/{d.year}"


def _available_client_labels(page: Page) -> list[str]:
    """Return all option labels in the client <select>, for error messages."""
    try:
        return page.evaluate(
            f"""() => {{
                const s = document.getElementById({_CLIENT_SELECT_ID!r});
                if (!s) return [];
                return Array.from(s.options).map(o => (o.label || o.textContent || '').trim());
            }}"""
        ) or []
    except Exception:
        return []


def _currently_selected_labels(page: Page) -> list[str]:
    """Return the labels of any currently-selected options in the client <select>."""
    try:
        return page.evaluate(
            f"""() => {{
                const s = document.getElementById({_CLIENT_SELECT_ID!r});
                if (!s) return [];
                return Array.from(s.selectedOptions).map(o => (o.label || o.textContent || '').trim());
            }}"""
        ) or []
    except Exception:
        return []


def set_client(page: Page, client: str, *, timeout_ms: int = 10_000) -> None:
    """Replace the Client filter selection with exactly the named client.

    The underlying element is a <select multiple>, so passing a single label
    to select_option replaces the prior selection rather than adding to it.
    """
    select = page.locator(_by_id(_CLIENT_SELECT_ID))
    if select.count() == 0:
        raise ClientNotFound(
            f"Client filter <select> id={_CLIENT_SELECT_ID!r} not found on the page"
        )
    target = client.strip()
    if not target:
        raise ClientNotFound("Client name is empty")

    # Case-insensitive match against the available labels (use the canonical
    # label from the page when calling select_option).
    labels = _available_client_labels(page)
    matched = None
    target_cf = target.casefold()
    for label in labels:
        if label.strip().casefold() == target_cf:
            matched = label
            break

    if matched is None:
        preview = ", ".join(labels[:8])
        more = f", ... ({len(labels) - 8} more)" if len(labels) > 8 else ""
        raise ClientNotFound(
            f"Client {target!r} not in the dropdown. Available: [{preview}{more}]"
        )

    # No-op if the only currently-selected option already matches. Re-selecting
    # the same option on a Bootstrap-Select multi-select still fires deselect+
    # select change events, which has been observed to destabilise the page
    # state and lead to "Target closed" failures on the subsequent Execute.
    currently = _currently_selected_labels(page)
    if len(currently) == 1 and currently[0].strip().casefold() == matched.strip().casefold():
        return

    try:
        select.select_option(label=matched, timeout=timeout_ms)
    except Exception as e:
        raise ClientNotFound(
            f"Could not select client {matched!r}: {e}"
        ) from None


def _fill_date(page: Page, input_id: str, value: str, *, timeout_ms: int) -> None:
    field = page.locator(_by_id(input_id))
    if field.count() == 0:
        raise RuntimeError(f"Date input id={input_id!r} not found on the page")
    field.fill(value, timeout=timeout_ms)
    # Blur to trigger any onchange/validation handlers
    try:
        field.press("Tab")
    except Exception:
        pass


def set_task_date(page: Page, start: date, end: date, *, timeout_ms: int = 10_000) -> None:
    _fill_date(page, _TASK_DATE_START_ID, _format_date(start), timeout_ms=timeout_ms)
    _fill_date(page, _TASK_DATE_END_ID, _format_date(end), timeout_ms=timeout_ms)


def set_approval_date(page: Page, start: date, end: date, *, timeout_ms: int = 10_000) -> None:
    _fill_date(page, _APPROVAL_DATE_START_ID, _format_date(start), timeout_ms=timeout_ms)
    _fill_date(page, _APPROVAL_DATE_END_ID, _format_date(end), timeout_ms=timeout_ms)
