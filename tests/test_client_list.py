"""The client checklist: selection is the roster's `included` flag, saved."""
from __future__ import annotations

import pytest

from report_downloader import roster
from report_downloader.client_list import ClientChecklist
from report_downloader.roster import ClientEntry, load_roster


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Point the roster at a temp file so tests never touch the real one."""
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    return path


def test_the_checklist_lists_every_roster_client(root, store):
    roster.save_roster([ClientEntry("Acme"), ClientEntry("Beta")], store)
    widget = ClientChecklist(root, on_manage=lambda: None)
    assert [e.name for e in widget.entries] == ["Acme", "Beta"]


def test_selected_names_returns_only_the_ticked_clients(root, store):
    roster.save_roster([ClientEntry("Acme", True), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)
    assert widget.selected_names() == ["Acme"]


def test_toggling_a_client_saves_immediately(root, store):
    """What the user last ticked is what they see on reopening — that is the
    whole point of `included` being one concept rather than two."""
    roster.save_roster([ClientEntry("Acme", True)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    widget.set_all(False)

    assert load_roster(store)[0].included is False


def test_select_all_ticks_every_client(root, store):
    roster.save_roster([ClientEntry("Acme", False), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    widget.set_all(True)

    assert widget.selected_names() == ["Acme", "Beta"]


def test_the_count_reports_selected_out_of_total(root, store):
    roster.save_roster([ClientEntry("Acme", True), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)
    assert widget.count_var.get() == "1 of 2 selected"


def test_reload_picks_up_a_roster_changed_underneath_it(root, store):
    roster.save_roster([ClientEntry("Acme")], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    roster.save_roster([ClientEntry("Acme"), ClientEntry("Zulu")], store)
    widget.reload()

    assert [e.name for e in widget.entries] == ["Acme", "Zulu"]


def test_manage_button_invokes_the_callback(root, store):
    roster.save_roster([ClientEntry("Acme")], store)
    calls = []
    widget = ClientChecklist(root, on_manage=lambda: calls.append(1))

    widget.manage_button.invoke()

    assert calls == [1]


def test_a_corrupt_roster_leaves_an_empty_but_explained_checklist(root, store):
    """`ClientChecklist` is built inside `ReportDownloaderApp.__init__`, which
    `launch_gui` runs inside the startup splash's context manager. If
    `reload()` let `RosterFileUnreadable` escape, the splash would close
    correctly but the exception would kill a windowed exe silently — the app
    flashes and vanishes with no traceback the user can ever see. So a
    corrupt roster must still leave a constructible, explanatory widget."""
    store.write_text('{"clients": "not-a-list"}', encoding="utf-8")

    widget = ClientChecklist(root, on_manage=lambda: None)

    assert widget.entries == []
    assert store.name in widget.error_var.get()


def test_a_single_checkbox_toggle_saves_immediately_and_only_once(root, store, monkeypatch):
    """Every other save-exercising test in this file goes through set_all(),
    so the non-suppressed path — one checkbox ticked on its own, outside a
    bulk operation — has no coverage anywhere else. Without this test, a
    future edit that widens the set_all() suspend guard (say, into
    _rebuild()'s var-creation loop) could silently kill per-click saving with
    the rest of this suite still green."""
    roster.save_roster(
        [ClientEntry("Acme", False), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    save_calls = []
    real_save_roster = roster.save_roster

    def counting_save_roster(entries, path=None):
        save_calls.append(1)
        return real_save_roster(entries, path)

    monkeypatch.setattr(roster, "save_roster", counting_save_roster)

    widget._vars[0].set(True)

    assert save_calls == [1]
    assert load_roster(store)[0].included is True


def test_set_all_writes_the_roster_exactly_once(root, store, monkeypatch):
    """32 clients ticked by one 'Select all' click must be one save, not 32 —
    save_roster is an atomic temp-file-plus-replace, and doing that per
    checkbox for a bulk operation is needless disk I/O for a single click."""
    roster.save_roster(
        [ClientEntry("Acme", False), ClientEntry("Beta", False)], store)
    widget = ClientChecklist(root, on_manage=lambda: None)

    save_calls = []
    real_save_roster = roster.save_roster

    def counting_save_roster(entries, path=None):
        save_calls.append(1)
        return real_save_roster(entries, path)

    monkeypatch.setattr(roster, "save_roster", counting_save_roster)

    widget.set_all(True)

    assert save_calls == [1]
