"""The Manage clients dialog: confirmations, and the destructive-action gate.

`root` comes from tests/conftest.py's shared, retrying fixture — it is not
redefined here. A per-file `tk.Tk()` fixture without the retry turned
transient TclErrors into silent skips in about half of local runs; see
conftest.py's docstring for the measurements.
"""
from __future__ import annotations

import pytest

from report_downloader import roster
from report_downloader.roster import ClientEntry, load_roster
from report_downloader.roster_dialog import RosterDialog


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    roster.save_roster([ClientEntry("Acme"), ClientEntry("Beta")], path)
    return path


def dialog(root, *, answers=(), confirms=()):
    """A dialog with the modal seams stubbed. Never opens a real modal —
    one in a test suite hangs the run with nothing to click."""
    replies = list(answers)
    yeses = list(confirms)
    return RosterDialog(
        root,
        prompt=lambda *a, **k: replies.pop(0) if replies else None,
        confirm=lambda *a, **k: yeses.pop(0) if yeses else False,
    )


def test_add_appends_the_client_and_confirms(root, store):
    d = dialog(root, answers=["Meridian"])

    d.do_add()

    assert [e.name for e in d.entries] == ["Acme", "Beta", "Meridian"]
    assert d.status_var.get() == '✓ Added "Meridian"'


def test_add_rejects_a_duplicate_with_an_inline_error(root, store):
    d = dialog(root, answers=["ACME"])

    d.do_add()

    assert "already" in d.status_var.get()
    assert d.status_label.cget("style") == "Error.TLabel"
    assert len(d.entries) == 2


def test_add_cancelled_changes_nothing(root, store):
    d = dialog(root, answers=[None])

    d.do_add()

    assert len(d.entries) == 2
    assert d.status_var.get() == ""


def test_rename_reports_both_names(root, store):
    d = dialog(root, answers=["Acme Global"])
    d.select("Acme")

    d.do_rename()

    assert d.status_var.get() == '✓ Renamed "Acme" → "Acme Global"'


def test_remove_asks_first_and_does_nothing_when_declined(root, store):
    """Remove destroys data that exists nowhere else, so it gets a real
    modal rather than the inline confirmation the other actions use."""
    d = dialog(root, confirms=[False])
    d.select("Acme")

    d.do_remove()

    assert [e.name for e in d.entries] == ["Acme", "Beta"]


def test_remove_drops_the_client_once_confirmed(root, store):
    d = dialog(root, confirms=[True])
    d.select("Acme")

    d.do_remove()

    assert [e.name for e in d.entries] == ["Beta"]
    assert d.status_var.get() == '✓ Removed "Acme"'


def test_an_action_with_nothing_selected_says_so(root, store):
    d = dialog(root)

    d.do_rename()

    assert "Select a client" in d.status_var.get()


def test_save_writes_the_roster_and_confirms_the_count(root, store):
    d = dialog(root, answers=["Meridian"])
    d.do_add()

    d.do_save()

    assert [e.name for e in load_roster(store)] == ["Acme", "Beta", "Meridian"]
    assert d.status_var.get() == "✓ Saved — 3 clients"
    assert d.status_label.cget("style") == "Ok.TLabel"


def test_save_reports_a_write_failure_instead_of_a_silent_no_op(root, store, monkeypatch):
    """In a console=False build sys.stderr is None, so an unhandled OSError
    from roster.save_roster (OneDrive holding the file, antivirus, a roaming
    profile) would vanish with no traceback anywhere the user could ever see
    it, and the click would look like it simply did nothing — worse than a
    silent failure elsewhere, since this dialog's whole confirmation is the
    '✓ Saved' the click never produces."""
    d = dialog(root, answers=["Meridian"])
    d.do_add()

    def failing_save_roster(entries, path=None):
        raise PermissionError("clients.json.tmp123 is in use by another process")

    monkeypatch.setattr(roster, "save_roster", failing_save_roster)

    d.do_save()

    assert "not written" in d.status_var.get()
    assert d.status_label.cget("style") == "Error.TLabel"
    assert d.dirty is True  # the failed save is not mistaken for a real one
    assert [e.name for e in load_roster(store)] == ["Acme", "Beta"]


def test_edits_are_not_written_until_save(root, store):
    d = dialog(root, answers=["Meridian"])

    d.do_add()

    assert [e.name for e in load_roster(store)] == ["Acme", "Beta"]


def test_a_stale_confirmation_never_sits_beneath_unsaved_edits(root, store):
    """The ✓ Saved line must not still be showing after a later edit."""
    d = dialog(root, answers=["Meridian"])
    d.do_save()
    assert d.status_var.get().startswith("✓ Saved")

    d.do_add()

    assert not d.status_var.get().startswith("✓ Saved")


def test_closing_with_unsaved_edits_asks_before_discarding(root, store):
    d = dialog(root, answers=["Meridian"], confirms=[False])
    d.do_add()

    d.do_close()

    assert d.winfo_exists()          # declined, so the dialog stays open


def test_closing_with_no_edits_just_closes(root, store):
    d = dialog(root)

    d.do_close()

    assert not d.winfo_exists()


# --- an unreadable roster file (controller ruling, task-8 amendment 2) -----
#
# load_roster() raises RosterFileUnreadable not only on broken JSON but on
# valid-JSON-with-the-wrong-shape too — a hand-edit that drops "clients", a
# half-written file from an older build. A dialog that throws in __init__ is
# as dead an end as a window that never opens: the user clicked "Manage
# clients..." to reach the one screen that could fix this, and instead gets
# nothing, or a dead app.


@pytest.fixture
def corrupt_store(tmp_path, monkeypatch):
    """A roster file that exists but load_roster() refuses to parse."""
    path = tmp_path / "clients.json"
    monkeypatch.setattr(roster, "roster_path", lambda: path)
    path.write_text('{"clients": "not-a-list"}', encoding="utf-8")
    return path


def test_a_corrupt_roster_opens_empty_with_the_reason_shown(root, corrupt_store):
    d = dialog(root)

    assert d.entries == []
    assert corrupt_store.name in d.status_var.get()
    assert d.status_label.cget("style") == "Error.TLabel"


def test_save_refuses_to_overwrite_an_unreadable_roster_file(root, corrupt_store):
    """Saving the empty list the dialog opened with would overwrite the
    broken file with nothing — the exact disaster roster.py exists to
    prevent. Save must refuse until the file is fixed outside the dialog."""
    original = corrupt_store.read_text(encoding="utf-8")
    d = dialog(root, answers=["Meridian"])
    d.do_add()  # building a fresh in-memory list must not unlock Save

    d.do_save()

    assert corrupt_store.read_text(encoding="utf-8") == original
    assert d.status_label.cget("style") == "Error.TLabel"
    assert not d.status_var.get().startswith("✓ Saved")
    # A Save click must visibly do *something* — the banner sits there at
    # rest showing this exact text (see the test below), so an unprefixed
    # repeat here would be indistinguishable from the click doing nothing.
    assert d.status_var.get().startswith("Save refused")
    assert corrupt_store.name in d.status_var.get()


def test_cancelling_an_edit_does_not_wipe_the_load_error_banner(root, corrupt_store):
    """_clear_status() runs on every cancelled prompt and declined Remove
    confirmation. When the roster failed to load, that message is the only
    on-screen reason Save is locked — blanking it on an unrelated cancel
    would leave the user with no explanation at all."""
    d = dialog(root, answers=[None])

    d.do_add()

    assert corrupt_store.name in d.status_var.get()
    assert d.status_label.cget("style") == "Error.TLabel"


def test_the_status_label_wraps_to_its_own_width_rather_than_a_wider_window(root, store):
    """The dialog is not resizable, and the load-error message names a full
    file path — long enough, on a real install path, to need more width
    than the dialog has. The label must wrap to whatever width it is
    actually given rather than demand a wider window. Mirrors
    client_list.py's identical fix for its own error label."""
    d = dialog(root)

    d.status_label.event_generate("<Configure>", width=250, height=20)

    assert int(d.status_label.cget("wraplength")) == 250
