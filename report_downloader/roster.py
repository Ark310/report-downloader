"""The client roster: the list of clients, and which of them a run covers.

Stored beside config.json rather than inside it. The two have different
lifetimes — credentials and folders change rarely, the roster is edited from a
dedicated dialog — and keeping them apart means a corrupt roster cannot take
the saved credentials down with it.

`included` is one concept, not two: the checkbox beside a client in the main
window IS this flag, and ticking it saves. There is no separate "last
selection" field, because two pieces of state that mean the same thing drift
apart, and then what the user sees on reopening is not what they last chose.
"""
from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from report_downloader.config import default_config_path


@dataclass
class ClientEntry:
    name: str
    included: bool = True


class RosterFileUnreadable(Exception):
    """The roster file exists but could not be parsed."""


class RosterError(ValueError):
    """An edit the roster refuses — an empty name, or a duplicate."""


# The union of the June 2026 and July 2026 runs, read from the PDF filenames in
# the user's own output folders. June ran Southridge Financial and not Wingtip Toys; July
# ran Wingtip Toys and not Southridge Financial. Both are seeded, so neither is lost and
# whichever is not billing this month is simply unticked.
SEED_CLIENTS: tuple[str, ...] = (
    "Fabrikam", "Northwind", "Adventure Works", "Bellows", "Tailspin Toys", "Proseware",
    "Coho Winery", "Fourth Coffee", "Lucerne Publishing", "CPL", "Trey Research", "Blue Yonder Airlines",
    "Humongous Insurance", "Wingtip Toys", "Consolidated Messenger Ltd", "Relecloud",
    "Southridge Financial", "VanArsdel", "Munson USA", "WWI", "Nod Publishers", "Lamna Healthcare",
    "Fincher Architects", "Tasmanian Traders", "Alpine Ski House", "Cronus", "Northridge", "Adatum Bank", "Margie's Travel",
    "Woodgrove Bank", "Woodgrove Bank USA", "Tailwind First",
)


def roster_path() -> Path:
    return default_config_path().parent / "clients.json"


def seed_roster() -> list[ClientEntry]:
    """The roster used when no file exists yet."""
    return [ClientEntry(name) for name in _sorted_names(SEED_CLIENTS)]


def load_roster(path: Path | None = None) -> list[ClientEntry]:
    """Load the roster. Falls back to the seed only when the file is ABSENT.

    An existing-but-unparseable file **raises**, and that distinction is
    load-bearing rather than pedantic. Every edit in the dialog saves, so
    returning the seed for a corrupt file would mean the next save silently
    overwrote it: every client added since, every one unticked, replaced by the
    32-entry seed, unrecoverably, from a single stray comma.

    The same is true of a file that parses as JSON but has the wrong shape —
    missing "clients", or an entry with no "name" — so those raise too rather
    than silently loading as an empty roster or leaking a bare KeyError.
    `{"clients": []}` is the one exception: that is a roster the user
    deliberately emptied, and it loads cleanly.
    """
    target = Path(path) if path else roster_path()
    if not target.exists():
        return seed_roster()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise _unreadable(target, f"could not be read: {type(exc).__name__}: {exc}") from exc

    clients = _require_clients_list(data, target)
    return [
        ClientEntry(name=_require_name(entry, target), included=bool(entry.get("included", True)))
        for entry in clients
    ]


def _unreadable(target: Path, problem: str) -> RosterFileUnreadable:
    return RosterFileUnreadable(
        f"{target} exists but {problem}. Refusing to continue, because the next "
        f"save would overwrite it and the edits in it cannot be recovered. Fix or "
        f"move the file."
    )


def _require_clients_list(data: object, target: Path) -> list:
    if not isinstance(data, dict):
        raise _unreadable(target, "does not contain a JSON object")
    if "clients" not in data:
        raise _unreadable(target, 'is missing its top-level "clients" list')
    clients = data["clients"]
    if not isinstance(clients, list):
        raise _unreadable(target, '"clients" is not a list')
    return clients


def _require_name(entry: object, target: Path) -> str:
    if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
        raise _unreadable(target, 'has a client entry with a missing or invalid "name"')
    return entry["name"]


def save_roster(entries: Sequence[ClientEntry], path: Path | None = None) -> Path:
    """Write the roster, atomically.

    Written to a temp file in the same directory and swapped into place with
    `os.replace`, which is atomic on Windows. Without this, a write
    interrupted partway (crash, power loss) leaves a truncated file — and once
    `load_roster` refuses to silently reseed a malformed file, that truncated
    file becomes a hard error the user has to repair by hand rather than a
    quiet reseed.
    """
    target = Path(path) if path else roster_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"clients": [{"name": e.name, "included": e.included} for e in entries]}
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.remove(tmp_name)
        except OSError:
            pass
        raise
    return target


def add_client(entries: Sequence[ClientEntry], name: str) -> list[ClientEntry]:
    """Return a new list with `name` added, sorted. Raises RosterError.

    Rebuilds every entry rather than reusing the caller's `ClientEntry`
    instances, matching `rename_client` and `remove_client`. `ClientEntry` is
    a mutable dataclass and the checklist widget mutates `.included` in
    place, so reusing the caller's objects here would let that mutation leak
    back into the caller's own list.
    """
    cleaned = _clean(name)
    _reject_duplicate(entries, cleaned)
    out = [ClientEntry(e.name, e.included) for e in entries] + [ClientEntry(cleaned)]
    return _sorted(out)


def rename_client(entries: Sequence[ClientEntry], old: str,
                  new: str) -> list[ClientEntry]:
    """Return a new list with `old` renamed to `new`, keeping its included
    flag. Raises RosterError."""
    cleaned = _clean(new)
    index = _index_of(entries, old)
    # A pure case change of the entry itself is not a duplicate.
    _reject_duplicate(entries, cleaned, ignoring=index)
    out = [ClientEntry(e.name, e.included) for e in entries]
    out[index] = ClientEntry(cleaned, out[index].included)
    return _sorted(out)


def remove_client(entries: Sequence[ClientEntry], name: str) -> list[ClientEntry]:
    """Return a new list without `name`. Raises RosterError."""
    index = _index_of(entries, name)
    out = [ClientEntry(e.name, e.included) for e in entries]
    del out[index]
    return out


def _clean(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise RosterError("Enter a client name.")
    return cleaned


def _index_of(entries: Sequence[ClientEntry], name: str) -> int:
    for i, entry in enumerate(entries):
        if entry.name == name:
            return i
    raise RosterError(f"{name!r} is not in the roster.")


def _reject_duplicate(entries: Sequence[ClientEntry], name: str,
                      *, ignoring: int | None = None) -> None:
    for i, entry in enumerate(entries):
        if i != ignoring and entry.name.casefold() == name.casefold():
            raise RosterError(f"{entry.name!r} is already in the roster.")


def _sorted(entries: list[ClientEntry]) -> list[ClientEntry]:
    return sorted(entries, key=lambda e: e.name.casefold())


def _sorted_names(names: Sequence[str]) -> list[str]:
    return sorted(names, key=str.casefold)
