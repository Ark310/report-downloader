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


class _FakeAnalysis:
    """Stands in for PyInstaller's Analysis(): the spec only reads back the
    attributes it assigns to PYZ()/EXE() afterward, so those can be blank."""

    def __init__(self, *args, **kwargs):
        self.datas = kwargs.get("datas", [])
        self.pure = []
        self.zipped_data = []
        self.scripts = []
        self.binaries = []
        self.zipfiles = []


def test_the_spec_resolves_browser_datas_with_correct_directory_names():
    """Executes the spec's actual resolution logic, rather than asserting on
    its source text. A swapped hyphen/underscore or a wrong dict key would
    pass every other test in this file while still shipping a directory
    Playwright's driver cannot find at runtime — this is the one that would
    have caught it.
    """
    namespace = {
        "Analysis": _FakeAnalysis,
        "PYZ": lambda *args, **kwargs: None,
        "EXE": lambda *args, **kwargs: None,
    }
    exec(SPEC.read_text(encoding="utf-8"), namespace)

    browser_datas = namespace["browser_datas"]
    targets = [target for _source, target in browser_datas]

    package = Path(importlib.util.find_spec("playwright").origin).parent
    manifest = json.loads(
        (package / "driver" / "package" / "browsers.json").read_text(encoding="utf-8"))
    revisions = {b["name"]: b["revision"] for b in manifest["browsers"]}

    expected_chromium = f"ms-playwright/chromium-{revisions['chromium']}"
    expected_headless_shell = (
        f"ms-playwright/chromium_headless_shell-{revisions['chromium-headless-shell']}"
    )

    assert expected_chromium in targets
    assert expected_headless_shell in targets
    # winldd has no browsers.json entry, so its revision isn't predictable —
    # matched by prefix instead of an exact expected value. Asserted by
    # presence, not an exact count: the production guard appends every
    # winldd-* match and rejects only the empty case, so a machine with two
    # (leftovers from multiple Playwright installs) still builds correctly,
    # and this test must not be stricter than the code it's testing.
    assert any(t.startswith("ms-playwright/winldd-") for t in targets), targets
    # Every source path resolved must actually exist on disk: the spec's own
    # missing-directory guard already enforces this, but assert it again here
    # so a future refactor that skips the guard fails this test too.
    for source, _target in browser_datas:
        assert Path(source).is_dir(), source
