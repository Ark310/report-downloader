"""Tests for the pure pieces of download.py that don't need a live browser."""
from dataclasses import dataclass

from report_downloader.automation.download import _pick_pdf_download, _pick_xlsx_download


@dataclass
class FakeDownload:
    suggested_filename: str


def test_pick_pdf_when_only_one_capture():
    """A single non-PDF capture is returned unchanged (best we can do)."""
    d = FakeDownload(suggested_filename="redirect.html")
    assert _pick_pdf_download([d]) is d


def test_pick_pdf_prefers_pdf_suffixed():
    """When multiple downloads fire, prefer the .pdf one regardless of order."""
    stub = FakeDownload(suggested_filename="export-stub.html")
    real = FakeDownload(suggested_filename="Client Time Dashboard V5.pdf")
    assert _pick_pdf_download([stub, real]) is real
    assert _pick_pdf_download([real, stub]) is real


def test_pick_pdf_case_insensitive():
    """Extension match must be case-insensitive."""
    d = FakeDownload(suggested_filename="Report.PDF")
    assert _pick_pdf_download([d]) is d


def test_pick_pdf_handles_missing_suggested_filename():
    """A download with empty/None suggested_filename should not crash; fall back to first."""
    d1 = FakeDownload(suggested_filename="")
    d2 = FakeDownload(suggested_filename="other.txt")
    assert _pick_pdf_download([d1, d2]) is d1  # neither matches → first wins


def test_pick_pdf_picks_pdf_among_many():
    """First PDF wins when there are multiple non-PDF and one PDF."""
    a = FakeDownload(suggested_filename="a.html")
    b = FakeDownload(suggested_filename="b.txt")
    c = FakeDownload(suggested_filename="real.pdf")
    d = FakeDownload(suggested_filename="d.html")
    assert _pick_pdf_download([a, b, c, d]) is c


def test_pick_xlsx_prefers_xlsx_extension():
    class FakeDl:
        def __init__(self, name): self.suggested_filename = name
    captured = [FakeDl("report.pdf"), FakeDl("report.xlsx")]
    assert _pick_xlsx_download(captured).suggested_filename == "report.xlsx"


def test_pick_xlsx_falls_back_to_first_when_no_xlsx():
    class FakeDl:
        def __init__(self, name): self.suggested_filename = name
    captured = [FakeDl("report.pdf"), FakeDl("report.csv")]
    assert _pick_xlsx_download(captured).suggested_filename == "report.pdf"


def test_pick_xlsx_accepts_xls_extension():
    class FakeDl:
        def __init__(self, name): self.suggested_filename = name
    captured = [FakeDl("report.pdf"), FakeDl("report.xls")]
    assert _pick_xlsx_download(captured).suggested_filename == "report.xls"
