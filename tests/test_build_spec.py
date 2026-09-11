"""The build spec must ship one Chromium, not every browser on the machine."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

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


def _real_playwright_revisions() -> dict[str, str]:
    package = Path(importlib.util.find_spec("playwright").origin).parent
    manifest = json.loads(
        (package / "driver" / "package" / "browsers.json").read_text(encoding="utf-8"))
    return {b["name"]: b["revision"] for b in manifest["browsers"]}


def _fake_ms_playwright(tmp_path: Path, *, with_winldd: bool) -> tuple[Path, dict[str, str]]:
    """A fake %USERPROFILE%\\AppData\\Local\\ms-playwright, with directories
    named exactly as build.spec will look for them.

    The revisions come from the real, installed playwright package's own
    browsers.json — the same source build.spec itself resolves against —
    so this fake tree matches whatever Playwright version is pinned in
    requirements.txt without hardcoding a revision number here that would
    drift from it.
    """
    revisions = _real_playwright_revisions()
    ms_playwright = tmp_path / "AppData" / "Local" / "ms-playwright"
    ms_playwright.mkdir(parents=True)
    (ms_playwright / f"chromium-{revisions['chromium']}").mkdir()
    (ms_playwright / f"chromium_headless_shell-{revisions['chromium-headless-shell']}").mkdir()
    if with_winldd:
        # winldd has no browsers.json entry, so its real revision isn't
        # knowable here — any name matching the winldd-* glob the spec uses
        # is sufficient.
        (ms_playwright / "winldd-1007").mkdir()
    return ms_playwright, revisions


def _exec_spec(namespace: dict | None = None) -> dict:
    namespace = {
        "Analysis": _FakeAnalysis,
        "PYZ": lambda *args, **kwargs: None,
        "EXE": lambda *args, **kwargs: None,
        **(namespace or {}),
    }
    exec(SPEC.read_text(encoding="utf-8"), namespace)
    return namespace


def test_the_spec_resolves_browser_datas_with_correct_directory_names(tmp_path, monkeypatch):
    """Executes the spec's actual resolution logic, rather than asserting on
    its source text. A swapped hyphen/underscore or a wrong dict key would
    pass every other test in this file while still shipping a directory
    Playwright's driver cannot find at runtime — this is the one that would
    have caught it.

    Runs against a FAKE ms-playwright tree under tmp_path rather than the
    real one: the spec's own missing-directory guard (SystemExit) means this
    test used to require `playwright install chromium` to have actually
    downloaded the browser BINARIES, not just the pip package — so it failed
    on any fresh clone that hadn't run that install step. Building the fake
    tree from Playwright's own browsers.json keeps the test honest about the
    real resolution logic without that machine dependency.
    """
    _ms_playwright, revisions = _fake_ms_playwright(tmp_path, with_winldd=True)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))

    namespace = _exec_spec()

    browser_datas = namespace["browser_datas"]
    targets = [target for _source, target in browser_datas]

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


def test_the_spec_still_raises_when_a_wanted_browser_directory_is_missing(tmp_path, monkeypatch):
    """The behaviour the fake tree above must not paper over: a build.spec
    run against a machine missing a browser directory (winldd here) has to
    fail loudly at build time with SystemExit, not produce an exe that looks
    fine and cannot launch a browser. Points USERPROFILE at a tmp_path whose
    ms-playwright directory exists but is missing winldd-*, which the spec
    checks first."""
    _fake_ms_playwright(tmp_path, with_winldd=False)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))

    with pytest.raises(SystemExit, match="winldd"):
        _exec_spec()
