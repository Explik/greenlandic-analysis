"""Read compiled lttoolbox transducers (``*.bin``) and write them as AT&T text.

Apertium languages built from ``.dix`` files (such as Hungarian) are shipped only
as lttoolbox binaries. This reader turns them into the AT&T format read by
:mod:`agg.att`, so no Apertium tools are needed.

File layout (lttoolbox ≥ 3.5)::

    ["LTTB" + uint64 features]          optional file header
    letters                             multibyte string (alphabetic characters)
    alphabet                            tag names, then (input, output) symbol pairs
    n sections, each:                   name, ["LTTD" + uint64 features] transducer

Integers use lttoolbox's variable-length "multibyte" encoding; symbols are
Unicode code points (> 0), tags (< 0) or epsilon (0).
"""
from __future__ import annotations

import gzip
import io
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Iterator

TDF_WEIGHTS = 1


class LttoolboxError(ValueError):
    pass


def _multibyte(f: BinaryIO) -> int:
    b = f.read(1)
    if not b:
        raise LttoolboxError("unexpected end of file")
    up = b[0]
    if up < 0x40:
        return up
    n = 1 if up < 0x80 else 2 if up < 0xC0 else 3
    rest = f.read(n)
    if len(rest) != n:
        raise LttoolboxError("unexpected end of file")
    value = up & 0x3F
    for byte in rest:
        value = (value << 8) | byte
    return value


def _long_multibyte(f: BinaryIO) -> float:
    """A weight: mantissa and exponent, each a multibyte int with a sign bit."""
    mantissa = _multibyte(f)
    if mantissa >= 0x04000000:
        mantissa = -(mantissa - 0x04000000)
    exponent = _multibyte(f)
    if exponent >= 0x04000000:
        exponent = -(exponent - 0x04000000)
    import math
    return math.ldexp(mantissa / 0x04000000, exponent)


def _string(f: BinaryIO) -> str:
    n = _multibyte(f)
    return "".join(chr(_multibyte(f)) for _ in range(n))


def _optional_header(f: BinaryIO, magic: bytes) -> int | None:
    pos = f.tell()
    if f.read(4) == magic:
        return struct.unpack("<Q", f.read(8))[0]
    f.seek(pos)
    return None


@dataclass
class Transducer:
    initial: int
    finals: dict[int, float]
    # state -> list of (pair index, target state, weight)
    transitions: dict[int, list[tuple[int, int, float]]] = field(default_factory=dict)


@dataclass
class Bin:
    letters: str
    tags: list[str]                     # "<n>", "<pl>", …
    pairs: list[tuple[int, int]]        # symbol pairs (input, output)
    sections: dict[str, Transducer]

    def symbol(self, s: int) -> str:
        if s == 0:
            return ""
        if s < 0:
            return self.tags[-s - 1]
        return chr(s)


def _transducer(f: BinaryIO) -> Transducer:
    features = _optional_header(f, b"LTTD")
    weights = bool(features and features & TDF_WEIGHTS)
    initial = _multibyte(f)
    finals: dict[int, float] = {}
    base = 0
    for _ in range(_multibyte(f)):
        base += _multibyte(f)
        finals[base] = _long_multibyte(f) if weights else 0.0
    n_states = _multibyte(f)
    t = Transducer(initial, finals)
    for state in range(n_states):
        local = _multibyte(f)
        if not local:
            continue
        arcs = []
        tagbase = 0
        for _ in range(local):
            tagbase += _multibyte(f)
            target = (state + _multibyte(f)) % n_states
            w = _long_multibyte(f) if weights else 0.0
            arcs.append((tagbase, target, w))
        t.transitions[state] = arcs
    return t


def read_bin(path: str | Path) -> Bin:
    with open(path, "rb") as fh:
        f = io.BytesIO(fh.read())
    _optional_header(f, b"LTTB")
    letters = _string(f)
    tags = ["<" + _string(f) + ">" for _ in range(_multibyte(f))]
    bias = len(tags)
    pairs = [(_multibyte(f) - bias, _multibyte(f) - bias) for _ in range(_multibyte(f))]
    sections = {}
    for _ in range(_multibyte(f)):
        name = _string(f)
        sections[name] = _transducer(f)
    return Bin(letters, tags, pairs, sections)


def _escape(sym: str) -> str:
    if sym == "":
        return "@0@"
    if sym == " ":
        return "@_SPACE_@"
    if sym == "\t":
        return "@_TAB_@"
    return sym


def att_lines(b: Bin) -> Iterator[str]:
    """All sections joined into one AT&T transducer under a new start state 0."""
    offset = 1
    starts = []
    for t in b.sections.values():
        n = max([t.initial, *t.finals, *t.transitions,
                 *(tgt for arcs in t.transitions.values() for _, tgt, _ in arcs)], default=0) + 1
        starts.append((t, offset))
        offset += n
    for t, off in starts:
        yield f"0\t{t.initial + off}\t@0@\t@0@\t0"
    for t, off in starts:
        for state, arcs in t.transitions.items():
            for pair, target, w in arcs:
                a, o = b.pairs[pair]
                yield f"{state + off}\t{target + off}\t{_escape(b.symbol(a))}\t{_escape(b.symbol(o))}\t{w:g}"
        for state, w in t.finals.items():
            yield f"{state + off}\t{w:g}"


def bin_to_att(src: str | Path, dest: str | Path) -> None:
    """Convert ``src`` (lttoolbox .bin) to ``dest`` (AT&T text, gzipped if it ends in .gz)."""
    b = read_bin(src)
    opener = gzip.open if str(dest).endswith(".gz") else open
    with opener(dest, "wt", encoding="utf8", newline="\n") as out:
        for line in att_lines(b):
            out.write(line + "\n")
