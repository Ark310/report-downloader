"""The four output folders, created from one parent the user picks.

Setting up a reporting month used to mean four Browse dialogs. This creates
all four save locations inside a single chosen folder instead.

Pure filesystem work, no Tkinter — every rule about what the folders are
called and what counts as a failure is testable without a display, and the
GUI is left with nothing to decide.
"""
from __future__ import annotations

from pathlib import Path

# Ordered, and the order is load-bearing: the GUI zips this against its four
# save-location fields in the order they appear on screen. Sorting these or
# returning them arbitrarily would quietly route Momentum PDFs into the
# billing folder — a failure with no error message, discovered a month later.
#
# The names mirror the field labels rather than the abbreviations used by
# earlier runs ("time pdf", "litware"), so the folder a file lands in reads like
# the field that chose it.
SUBFOLDER_NAMES: tuple[str, ...] = (
    "Total Effort PDF",
    "Total Effort Excel",
    "Momentum",
    "Billing output",
)


class FolderCreationFailed(OSError):
    """A save-location folder could not be created.

    Subclasses OSError so a caller already guarding filesystem work keeps
    working without knowing this module exists, while callers that do know
    can name the offending path in their own message.
    """


def planned_paths(parent: Path | str) -> list[Path]:
    """Where the four folders would go. Touches nothing on disk."""
    base = Path(parent)
    return [base / name for name in SUBFOLDER_NAMES]


def create_output_folders(parent: Path | str) -> list[Path]:
    """Create the four save locations inside `parent` and return them in
    SUBFOLDER_NAMES order.

    Existing folders are reused rather than treated as an error — the user
    re-picks the same month every time they reopen the app, and their
    contents from previous runs must survive that. The parent is created too
    if it does not exist, so typing a not-yet-created month folder works.
    """
    if not str(parent).strip():
        raise FolderCreationFailed("No folder chosen.")

    base = Path(parent)
    if base.exists() and not base.is_dir():
        raise FolderCreationFailed(f"{base} exists but is not a folder.")

    created: list[Path] = []
    for path in planned_paths(base):
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise FolderCreationFailed(
                f"Could not create {path}: {exc.strerror or exc}. "
                f"Nothing else was changed."
            ) from exc
        created.append(path)
    return created
