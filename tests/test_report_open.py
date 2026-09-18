"""open_report must not hand back a tab it did not open.

The live failure this guards against, from a real run:

    11:10:02  Could not open report 'Client Time Dashboard V5':
              Timeout 30000ms exceeded while waiting for event "page"
    11:11:09  [1/31] Fabrikam (Momentum) - FAILED:
              Date input id='4_Value_1' not found on the page   (x31, in 1s)

The site was slow, Total Effort's tab exceeded its 30s wait, the worker moved
on — and the tab then opened late. Momentum's `context.expect_page()` returns
the next page to open *anywhere in the context*, so it swallowed that orphan.
Every downstream check passed, because every report parameters page has an
`#execute_button`. Momentum then drove the Total Effort page, whose date
filters are at indices 1 and 2, looking for index 4. Hence the same missing
selector 31 times, in one second, with no network work at all.
"""
from __future__ import annotations

import pytest

from report_downloader.automation.report import (
    WrongReportPage,
    close_stray_pages,
    open_report,
)


class FakePage:
    def __init__(self, name: str, *, url: str = "", has_execute: bool = True) -> None:
        self.name = name
        self.url = url
        self.closed = False
        self._has_execute = has_execute
        self.title_text = name

    def is_closed(self) -> bool:
        return self.closed

    def close(self) -> None:
        self.closed = True

    def title(self) -> str:
        return self.title_text

    def wait_for_load_state(self, *a, **k) -> None:
        pass

    def wait_for_selector(self, selector, **k):
        if selector == "#execute_button" and not self._has_execute:
            raise TimeoutError("no execute button")
        return object()

    # -- report-list behaviour used by open_report's link lookup -------------
    def locator(self, selector):
        return FakeLocator()

    def wait_for_timeout(self, ms) -> None:
        pass


class FakeLocator:
    first = property(lambda self: self)

    def count(self) -> int:
        return 1

    def is_visible(self, **k) -> bool:
        return True

    def click(self, **k) -> None:
        pass

    def nth(self, i):
        return self


class FakeContext:
    """Yields whichever page the test says opens next."""

    def __init__(self, pages, opens: FakePage | None = None) -> None:
        self.pages = list(pages)
        self._opens = opens

    def expect_page(self, timeout=None):
        context = self

        class _Ctx:
            def __enter__(_self):
                return _self

            def __exit__(_self, *a):
                return False

            @property
            def value(_self):
                if context._opens is None:
                    raise TimeoutError(
                        f'Timeout {timeout}ms exceeded while waiting for event "page"')
                context.pages.append(context._opens)
                return context._opens

        return _Ctx()


def test_close_stray_pages_closes_everything_but_the_one_kept():
    main = FakePage("main")
    orphan = FakePage("orphan from a timed-out report")
    ctx = FakeContext([main, orphan])

    closed = close_stray_pages(ctx, keep=main)

    assert closed == 1
    assert orphan.closed is True
    assert main.closed is False


def test_close_stray_pages_ignores_pages_already_closed():
    main = FakePage("main")
    gone = FakePage("gone")
    gone.closed = True

    assert close_stray_pages(FakeContext([main, gone]), keep=main) == 0


def test_open_report_closes_an_orphan_before_clicking():
    """The orphan must be gone *before* the click, or expect_page can still
    return it. This is the actual fix for the live failure."""
    main = FakePage("main")
    orphan = FakePage("late Total Effort tab", url="/SWExecuteReport?id=TIME")
    wanted = FakePage("Client Momentum Dashboard V4", url="/SWExecuteReport?id=MOM")
    ctx = FakeContext([main, orphan], opens=wanted)

    got = open_report(ctx, main, "Client Momentum Dashboard V4")

    assert orphan.closed is True, "the stale tab was still around to be swallowed"
    assert got is wanted


def test_open_report_rejects_a_page_without_an_execute_button():
    main = FakePage("main")
    not_a_report = FakePage("some other popup", has_execute=False)
    ctx = FakeContext([main], opens=not_a_report)

    with pytest.raises((WrongReportPage, TimeoutError)):
        open_report(ctx, main, "Client Momentum Dashboard V4")


def test_open_report_closes_the_wrong_page_rather_than_leaving_it_open():
    """A rejected page left open is the next run's orphan."""
    main = FakePage("main")
    not_a_report = FakePage("some other popup", has_execute=False)
    ctx = FakeContext([main], opens=not_a_report)

    with pytest.raises(Exception):
        open_report(ctx, main, "Client Momentum Dashboard V4")

    assert not_a_report.closed is True


def test_open_report_timeout_message_still_names_the_report():
    main = FakePage("main")
    ctx = FakeContext([main], opens=None)

    with pytest.raises(Exception) as excinfo:
        open_report(ctx, main, "Client Time Dashboard V5")

    assert "Client Time Dashboard V5" in str(excinfo.value)


def test_the_default_timeout_allows_for_a_slow_site():
    """30s was not enough on the run that failed — login alone took 29s."""
    import inspect

    sig = inspect.signature(open_report)
    assert sig.parameters["timeout_ms"].default >= 60_000
