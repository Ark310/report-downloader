"""Unit tests for filters.py helpers that don't need a live browser."""
from report_downloader.automation.filters import _by_id


def test_by_id_digit_prefixed():
    """IDs starting with a digit must use the attribute-selector form."""
    assert _by_id("0_Option_Value") == '[id="0_Option_Value"]'
    assert _by_id("1_Value_1") == '[id="1_Value_1"]'


def test_by_id_letter_prefixed():
    """Letter-prefixed IDs also use the attribute form for consistency."""
    assert _by_id("execute_button") == '[id="execute_button"]'


def test_by_id_escapes_embedded_double_quote():
    """Embedded double-quotes are escaped so the attribute syntax stays well-formed."""
    assert _by_id('foo"bar') == '[id="foo\\"bar"]'


def test_by_id_escapes_backslash():
    assert _by_id('foo\\bar') == '[id="foo\\\\bar"]'
