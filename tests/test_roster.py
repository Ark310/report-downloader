"""The client roster: seed, persistence, and the edit rules."""
from __future__ import annotations

import json

import pytest

from report_downloader import roster
from report_downloader.roster import (
    ClientEntry,
    RosterError,
    RosterFileUnreadable,
    add_client,
    load_roster,
    remove_client,
    rename_client,
    save_roster,
    seed_roster,
)


def test_the_seed_holds_the_thirty_two_clients_from_the_previous_runs():
    entries = seed_roster()
    assert len(entries) == 32
    names = [e.name for e in entries]
    # June ran Southridge Financial and not Wingtip Toys; July ran Wingtip Toys and not Southridge.
    # Both are seeded so neither is lost.
    assert "Southridge Financial" in names
    assert "Wingtip Toys" in names


def test_every_seeded_client_starts_included():
    assert all(e.included for e in seed_roster())


def test_the_seed_is_sorted_case_insensitively():
    """So Coho Winery and CPL sit together rather than being split apart by
    ASCII case ordering."""
    names = [e.name for e in seed_roster()]
    assert names == sorted(names, key=str.lower)


def test_save_then_load_round_trips_names_and_flags(tmp_path):
    path = tmp_path / "clients.json"
    entries = [ClientEntry("Acme", True), ClientEntry("Beta", False)]
    save_roster(entries, path)
    assert load_roster(path) == entries


def test_a_missing_file_falls_back_to_the_seed(tmp_path):
    assert load_roster(tmp_path / "absent.json") == seed_roster()


def test_a_corrupt_file_raises_rather_than_reseeding(tmp_path):
    """Load-bearing, not pedantic. Every roster edit saves, so returning the
    seed for a corrupt file means the next save silently overwrites it and the
    user's curation is gone unrecoverably."""
    path = tmp_path / "clients.json"
    path.write_text("{not json,", encoding="utf-8")

    with pytest.raises(RosterFileUnreadable) as excinfo:
        load_roster(path)
    assert str(path) in str(excinfo.value)


def test_save_creates_the_parent_directory(tmp_path):
    path = tmp_path / "nested" / "deeper" / "clients.json"
    save_roster([ClientEntry("Acme")], path)
    assert json.loads(path.read_text(encoding="utf-8"))["clients"][0]["name"] == "Acme"


def test_save_leaves_no_temp_files_behind(tmp_path):
    """save_roster writes atomically (temp file + os.replace) so an
    interrupted write can't leave a truncated clients.json behind; confirm
    the temp file used to get there doesn't linger."""
    path = tmp_path / "clients.json"
    save_roster([ClientEntry("Acme")], path)
    assert [p.name for p in tmp_path.iterdir()] == ["clients.json"]


@pytest.mark.parametrize("bad_document", [
    {},
    {"clientz": []},
    "not a dict at all",
    ["clients", "as", "a", "list"],
    {"clients": "not a list"},
    {"clients": {"name": "Acme"}},
])
def test_a_file_missing_or_misshapen_clients_raises(tmp_path, bad_document):
    path = tmp_path / "clients.json"
    path.write_text(json.dumps(bad_document), encoding="utf-8")

    with pytest.raises(RosterFileUnreadable) as excinfo:
        load_roster(path)
    assert str(path) in str(excinfo.value)


@pytest.mark.parametrize("bad_entry", [
    "Acme",
    {},
    {"included": True},
    {"name": 42},
    {"name": None},
])
def test_a_client_entry_missing_or_invalid_name_raises(tmp_path, bad_entry):
    path = tmp_path / "clients.json"
    path.write_text(json.dumps({"clients": [bad_entry]}), encoding="utf-8")

    with pytest.raises(RosterFileUnreadable) as excinfo:
        load_roster(path)
    assert str(path) in str(excinfo.value)


def test_an_empty_clients_list_loads_as_a_deliberately_emptied_roster(tmp_path):
    """{"clients": []} is a roster the user emptied on purpose, not a
    malformed file — it must load cleanly rather than raising."""
    path = tmp_path / "clients.json"
    path.write_text(json.dumps({"clients": []}), encoding="utf-8")

    assert load_roster(path) == []


def test_the_roster_lives_beside_the_config():
    """Separate files, so a corrupt roster cannot take the saved credentials
    down with it."""
    from report_downloader.config import default_config_path

    assert roster.roster_path().parent == default_config_path().parent
    assert roster.roster_path().name == "clients.json"


# --- edit rules -------------------------------------------------------------

def test_add_client_appends_and_keeps_the_sort():
    entries = [ClientEntry("Acme"), ClientEntry("Zulu")]
    assert [e.name for e in add_client(entries, "Meridian")] == ["Acme", "Meridian", "Zulu"]


def test_add_client_leaves_the_original_list_untouched():
    entries = [ClientEntry("Acme")]
    add_client(entries, "Beta")
    assert [e.name for e in entries] == ["Acme"]


def test_add_client_does_not_alias_the_callers_entries():
    """add_client must rebuild every ClientEntry rather than reusing the
    caller's instances. ClientEntry is a mutable dataclass and the checklist
    widget mutates `.included` in place, so if the returned list shared
    entry objects with the caller's list, ticking a checkbox on one would
    silently flip the flag on the other."""
    original = ClientEntry("Acme", included=True)
    entries = [original]
    result = add_client(entries, "Beta")

    acme_in_result = next(e for e in result if e.name == "Acme")
    acme_in_result.included = False

    assert original.included is True
    assert entries[0].included is True
    assert acme_in_result is not original


def test_a_new_client_starts_included():
    assert add_client([], "Acme")[0].included is True


@pytest.mark.parametrize("bad", ["", "   ", "\t"])
def test_add_client_rejects_an_empty_name(bad):
    with pytest.raises(RosterError, match="name"):
        add_client([], bad)


def test_add_client_rejects_a_case_insensitive_duplicate():
    with pytest.raises(RosterError, match="already"):
        add_client([ClientEntry("Acme")], "ACME")


def test_add_client_trims_surrounding_whitespace():
    assert add_client([], "  Acme  ")[0].name == "Acme"


def test_rename_client_replaces_the_name_and_keeps_the_flag():
    entries = [ClientEntry("WWI", included=False)]
    renamed = rename_client(entries, "WWI", "WWI Canada")
    assert renamed[0].name == "WWI Canada"
    assert renamed[0].included is False


def test_rename_client_rejects_a_duplicate_of_another_entry():
    entries = [ClientEntry("Acme"), ClientEntry("Beta")]
    with pytest.raises(RosterError, match="already"):
        rename_client(entries, "Acme", "beta")


def test_rename_client_allows_a_pure_case_change_of_itself():
    """Renaming Acme to ACME is not a duplicate — it is the same entry."""
    assert rename_client([ClientEntry("Acme")], "Acme", "ACME")[0].name == "ACME"


def test_rename_client_rejects_an_unknown_name():
    with pytest.raises(RosterError, match="not in the roster"):
        rename_client([ClientEntry("Acme")], "Nobody", "Somebody")


def test_remove_client_drops_the_entry():
    entries = [ClientEntry("Acme"), ClientEntry("Beta")]
    assert [e.name for e in remove_client(entries, "Acme")] == ["Beta"]


def test_remove_client_rejects_an_unknown_name():
    with pytest.raises(RosterError, match="not in the roster"):
        remove_client([ClientEntry("Acme")], "Nobody")
