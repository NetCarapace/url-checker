"""Shared URL rules used by both the schema (early gate) and the validator (authority)."""

import unicodedata

# Cc: controls (incl. \x00-\x1f, \x7f, C1)   Cf: format chars (zero-width, bidi)
# Zs/Zl/Zp: space, line and paragraph separators (incl. ASCII space, NBSP, U+2028/2029)
_FORBIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zs", "Zl", "Zp"})


def find_forbidden_char(value: str) -> str | None:
    """
    Return the first whitespace/control/format character in value, or None.
    | Characters                                                                            | Unicode category | find_forbidden_char |
    | ------------------------------------------------------------------------------------- | ---------------- | ------------------- |
    | \\x00--\\x1f, including tab, CR and LF                                                 | Cc               | Yes                 |
    | \\x20 (space)                                                                         | Zs               | Yes                 |
    | \\x7f (DEL)                                                                           | Cc               | Yes                 |
    | \\x80--\\x9f (C1 controls)                                                             | Cc               | Yes                 |
    | NBSP, U+2000--U+200A, U+3000                                                           | Zs               | Yes                 |
    | U+2028, U+2029                                                                        | Zl, Zp           | Yes                 |
    | Ze ro-width and bidi characters (U+200B--U+200F, U+202A--U+202E, U+2066--U+2069, U+FEFF) | Cf               | Yes                 |
    """
    for char in value:
        if unicodedata.category(char) in _FORBIDDEN_CATEGORIES:
            return char
    return None
