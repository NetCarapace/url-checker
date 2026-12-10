"""Tests for the shared URL rules (url_rules.py)."""

# find_forbidden_char

import pytest

from url_checker.main.url_rules import find_forbidden_char


@pytest.mark.parametrize(
    "value,expected",
    [
        ("http://a.com", None),
        ("http://a.com/ x", " "),
        ("http://a.com/\t", "\t"),
        ("http://a.com/\n", "\n"),
        ("http://a.com/\r", "\r"),
        ("http://a.com/\x00", "\x00"),
        ("http://a.com/\x7f", "\x7f"),
        ("http://a.com/\x85", "\x85"),  # C1 control
        ("http://a.com/\u00a0", "\u00a0"),  # NBSP
        ("http://a.com/\u2028", "\u2028"),  # line separator
        ("http://a.com/\u202e", "\u202e"),  # bidi override
        ("http://a\u200b.com", "\u200b"),  # zero-width space
        ("http://a.com/\ufeff", "\ufeff"),  # BOM / zero-width no-break
    ],
    ids=repr,
)
def test_find_forbidden_char(value, expected):
    assert find_forbidden_char(value) == expected
