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
    """
    target = Path(path) if path else roster_path()
    if not target.exists():
        return seed_roster()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RosterFileUnreadable(
            f"{target} exists but could not be read: {type(exc).__name__}: {exc}. "
            f"Refusing to continue, because the next save would overwrite it and "
            f"the edits in it cannot be recovered. Fix or move the file."
        ) from exc
    return [
        ClientEntry(name=e["name"], included=bool(e.get("included", True)))
        for e in data.get("clients", [])
    ]


def save_roster(entries: Sequence[ClientEntry], path: Path | None = None) -> Path:
    target = Path(path) if path else roster_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"clients": [{"name": e.name, "included": e.included} for e in entries]}
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return target


def add_client(entries: Sequence[ClientEntry], name: str) -> list[ClientEntry]:
    """Return a new list with `name` added, sorted. Raises RosterError."""
    cleaned = _clean(name)
    _reject_duplicate(entries, cleaned)
    return _sorted(list(entries) + [ClientEntry(cleaned)])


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
