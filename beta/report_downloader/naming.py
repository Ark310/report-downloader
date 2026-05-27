"""Build the per-report filename and resolve collisions."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

_ILLEGAL_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def build_filename(
    client: str,
    start_date: date,
    *,
    suffix: str = "Total Effort",
    ext: str = ".pdf",
) -> str:
    cleaned = client.strip()
    if not cleaned:
        raise ValueError("client must not be empty or whitespace")
    cleaned = _ILLEGAL_CHARS.sub("-", cleaned)
    month_name = start_date.strftime("%B")
    return f"{cleaned} {month_name} {start_date.year} {suffix}{ext}"


def resolve_unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    n = 2
    while True:
        candidate = path.with_name(f"{stem} ({n}){suffix}")
        if not candidate.exists():
            return candidate
        n += 1
