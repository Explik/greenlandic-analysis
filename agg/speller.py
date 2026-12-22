"""Hunspell spell checking (pure Python, via spylls) to verify generated forms."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

# "ph:" fields only feed spelling suggestions, and some of them are patterns
# spylls cannot compile; they are dropped when the dictionary is saved.
_PH_AFF = re.compile(rb"[ \t]ph:[^ \t\r\n]*")
_PH_DIC = re.compile(rb"\[ph:[^\]]*\]|[ \t]ph:[^ \t\r\n]*")


def clean_aff(data: bytes) -> bytes:
    return _PH_AFF.sub(b"", data)


def clean_dic(data: bytes) -> bytes:
    return _PH_DIC.sub(b"", data)


def load_checker(stem: str | Path) -> Callable[[str], bool] | None:
    """A ``word -> bool`` checker from ``<stem>.aff`` / ``<stem>.dic``, or None if unavailable."""
    stem = Path(stem)
    if not (stem.with_suffix(".aff").is_file() and stem.with_suffix(".dic").is_file()):
        return None
    try:
        from spylls.hunspell import Dictionary
    except ImportError:
        return None
    d = Dictionary.from_files(str(stem))
    cache: dict[str, bool] = {}

    def check(word: str) -> bool:
        if word not in cache:
            cache[word] = bool(d.lookup(word))
        return cache[word]

    return check
