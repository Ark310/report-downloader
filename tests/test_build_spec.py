"""The build spec must ship one Chromium, not every browser on the machine."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

SPEC = Path(__file__).resolve().parent.parent / "build.spec"


def code_lines() -> str:
    """The spec with comments stripped.

    The spec's header comment explains what it stopped bundling, so it names
    firefox and webkit on purpose. Checking the raw text would fail on the
    explanation of the very thing being asserted.
    """
    return "\n".join(
        line for line in SPEC.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )


def test_the_spec_resolves_revisions_from_playwrights_own_manifest():
    """Hardcoding '1148' means a Playwright upgrade silently ships a Chromium
    its driver refuses to drive."""
    source = code_lines()
    assert "browsers.json" in source
    assert not re.search(r"-1\d{3}\b", source), "a browser revision is hardcoded"


def test_the_spec_never_bundles_firefox_webkit_or_ffmpeg():
    """browser.py calls .chromium.launch() and nothing else."""
    source = code_lines().lower()
    for unwanted in ("firefox", "webkit", "ffmpeg"):
        assert unwanted not in source, unwanted


def test_the_spec_bundles_the_assets_folder_and_sets_the_icon():
    source = SPEC.read_text(encoding="utf-8")
    assert '("assets", "assets")' in source
    assert "report_downloader.ico" in source


def test_playwright_still_names_the_revisions_the_spec_expects():
    """A canary: if a Playwright upgrade renames these keys, the spec's
    lookup would raise at build time. Better to fail here."""
    package = Path(importlib.util.find_spec("playwright").origin).parent
    manifest = json.loads(
        (package / "driver" / "package" / "browsers.json").read_text(encoding="utf-8"))
    names = {b["name"] for b in manifest["browsers"]}
    assert {"chromium", "chromium-headless-shell"} <= names
