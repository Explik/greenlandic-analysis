"""Build ``models/underlying.json``: underlying morpheme forms from the giella-kal lexc sources.

The compiled transducers only map surface forms to tag strings, so the
morphophonemic level (``atiq-qar+vuq``) is lost. The lexc affix lexicons the
transducers are compiled from still have it, e.g.::

    +QAR+Der/nv:^T%>qar Der_3_IV_vn ;     ->  QAR+Der/nv   -qar   (^T = truncative)
    +MIU+Der/nn:miu tp ;                  ->  MIU+Der/nn   +miu   (additive)
    +V+Ind:%<v2u verb_itr_pers_num ;      \\
    +3Sg:%<q K ;                          /->  V+Ind+3Sg    +vuq

This script downloads those lexicons from giellalt/lang-kal (GPL-3.0) at the
commit the installed transducers were built from, and writes a table
``tag key -> [underlying forms]`` in the notation of Danish/English learner
grammars: ``+`` additive, ``-`` truncative (drops a stem-final consonant),
``÷`` replacive (drops the stem's last vowel and consonant), ``=`` clitic.
Spelling is made phonemic (e -> i, o -> u, ng -> ŋ, archiphonemes -> letters).

Usage: ``python scripts/build_underlying.py [--force]``
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import requests

REPO = "giellalt/lang-kal"
AFFIX_DIR = "src/fst/morphology/affixes"
MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
OUT_PATH = MODELS_DIR / "underlying.json"

# Tags that annotate a morpheme but do not change its form; dropped from keys.
_IGNORED_TAG = re.compile(r"^(?:Gram|Sem|Orth|Use|OLang|Err|Hom|Dial|Area|Cmp|Foc)/|^(?:Hyb|Der/Vok|encl)$")
_POS = {"V", "N", "Pron", "Adv", "Conj", "Interj", "Num", "Prop", "Symbol", "PUNCT", "Pali", "Gram"}
_INFLECTION_START = _POS | {
    "Ind", "Int", "Imp", "Opt", "Cau", "Con", "IteCau", "Par", "Cont", "ContNeg",
    "Abs", "Rel", "Ins", "Abl", "Lok", "Trm", "Via", "Aeq", "Sg", "Pl", "Du",
}
_PERSON = re.compile(r"^[1-4](?:Sg|Pl|Du)(?:O|Poss)?$")

MAX_DEPTH = 6          # continuation lexicons followed inside one inflectional ending
MAX_COMPLETIONS = 600  # per lexicon, to keep the walk bounded
MAX_FORMS = 24         # allomorphs kept per key

# --------------------------------------------------------------------------
# lexc parsing
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    upper: str   # raw upper side, e.g. "+QAR+Der/nv"
    lower: str   # raw lower side, e.g. "^T%>qar"
    cont: str    # continuation lexicon, "#" for end of word


_FLAG = re.compile(r"@[^@\s]*@")
_LEXICON = re.compile(r"^\s*LEXICON\s+(\S+)")


def _strip_comment(line: str) -> str:
    out = []
    i = 0
    while i < len(line):
        c = line[i]
        if c == "%" and i + 1 < len(line):
            out.append(line[i:i + 2])
            i += 2
            continue
        if c == "!":
            break
        out.append(c)
        i += 1
    return "".join(out)


def _split_unescaped(s: str, sep: str) -> tuple[str, str] | None:
    i = 0
    while i < len(s):
        if s[i] == "%":
            i += 2
            continue
        if s[i] == sep:
            return s[:i], s[i + 1:]
        i += 1
    return None


def _unescape(s: str) -> str:
    return re.sub(r"%(.)", r"\1", s)


def parse_lexc(text: str) -> dict[str, list[Entry]]:
    """Parse lexc text into ``{lexicon name: [entries]}``.

    Handles ``upper:lower Cont ;``, ``form Cont ;``, ``Cont ;`` (epsilon) and
    ``< regex > Cont ;`` (treated as epsilon). Flag diacritics are removed.
    """
    lexicons: dict[str, list[Entry]] = defaultdict(list)
    current: str | None = None
    for raw in text.splitlines():
        line = _strip_comment(raw).strip()
        if not line:
            continue
        m = _LEXICON.match(line)
        if m:
            current = m.group(1)
            continue
        if current is None or not line.endswith(";"):
            continue
        body = line[:-1].strip()
        if body.startswith("<"):
            end = body.rfind(">")
            cont = body[end + 1:].strip() if end >= 0 else ""
            if cont:
                lexicons[current].append(Entry("", "", cont))
            continue
        parts = body.split()
        if not parts:
            continue
        cont = parts[-1]
        form = "".join(parts[:-1])
        form = _FLAG.sub("", form)
        split = _split_unescaped(form, ":")
        if split is None:
            upper = lower = form
        else:
            upper, lower = split
        if upper == "0":
            upper = ""
        if lower == "0":
            lower = ""
        lexicons[current].append(Entry(upper, lower, cont))
    return dict(lexicons)


# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------

def tag_tokens(upper: str) -> list[str]:
    """``+QAR+Der/nv+Gram/IV`` -> ``["QAR", "Der/nv"]`` (annotation tags dropped)."""
    toks = [t for t in _unescape(upper).split("+") if t]
    return [t for t in toks if not _IGNORED_TAG.search(t)]


def has_error_tag(upper: str) -> bool:
    return "Err/" in upper


def is_tag_upper(upper: str) -> bool:
    """True when the upper side is only tags (``+X+Y``), not stem material."""
    return upper.startswith("+") or upper == ""


_ARCHIPHONEMES = [
    ("g2", "g"), ("g3", "g"), ("g4", "g"), ("g5", "g"), ("i2", "i"), ("i3", "i"),
    ("j2", "j"), ("n2", "n"), ("r2", "r"), ("t3", "t"), ("v2", "v"), ("f2", "f"),
    ("ĸ", "q"),
]
_MARKER = re.compile(r"\^(?:ALTINF|CLIT|CVqT|EPH|GEMC|GEMEQ|GEMS|GEM|Loan|POSST|PROP|ProgI|ST|VCT|VT|T)?")
_HEAD = re.compile(r"^(?:\^(?:ALTINF|CLIT|CVqT|EPH|GEMC|GEMEQ|GEMS|GEM|Loan|POSST|PROP|ProgI|ST|VCT|VT|T)|\^|[<>]|-)*")


def phonemic(orth: str) -> str:
    """Orthography -> phonemic spelling: e -> i, o -> u, (n)ng -> (ŋ)ŋ, lower case."""
    s = orth.lower()
    s = s.replace("nng", "ŋŋ").replace("ng", "ŋ")
    return s.replace("e", "i").replace("o", "u")


def normalise_lower(lower: str) -> tuple[str, str]:
    """Raw lexc lower side -> (boundary, phonemic form).

    ``^T%>qar`` -> ("-", "qar"); ``%<v2u`` -> ("+", "vu"); ``^CLITlu`` -> ("=", "lu").
    """
    s = _unescape(lower)
    head = _HEAD.match(s).group(0)
    if "^CLIT" in head:
        boundary = "="
    elif "^VT" in head or "^VCT" in head:
        boundary = "÷"
    elif "^T" in head or "^CVqT" in head:
        boundary = "-"
    else:
        boundary = "+"
    body = s[len(head):]
    body = _MARKER.sub("", body)
    body = body.replace("<", "").replace(">", "").replace("-", "").replace("«", "").replace("»", "")
    for arch, letter in _ARCHIPHONEMES:
        body = body.replace(arch, letter)
    # c2: geminates the next consonant (Cau/Con 3rd person "c2ma" -> "mma")
    body = re.sub(r"c2(.)", r"\1\1", body).replace("c2", "")
    return boundary, phonemic(body)


def join_pieces(pieces: list[str]) -> tuple[str, str]:
    """Join the raw lower sides of one inflectional ending into a single morph."""
    boundary, form = None, ""
    for raw in pieces:
        b, f = normalise_lower(raw)
        if boundary is None:
            boundary = b                      # the ending attaches like its first piece
        elif b == "-" and form and form[-1] not in "aiu":
            form = form[:-1]                  # truncation inside the ending
        form += f
    return boundary or "+", form


# --------------------------------------------------------------------------
# Table construction
# --------------------------------------------------------------------------

def _starts_new_morpheme(tags: list[str], lower: str) -> bool:
    """A derivational affix or clitic: ends the inflectional ending being built."""
    if not tags:
        return False
    first = tags[0]
    if "^CLIT" in lower:
        return True
    return any(t.startswith("Der/") for t in tags) or (
        first.isupper() and first not in _INFLECTION_START and not _PERSON.match(first))


class Builder:
    def __init__(self, lexicons: dict[str, list[Entry]]):
        self.lexicons = lexicons
        self._memo: dict[str, list[tuple[tuple[str, ...], tuple[str, ...]]]] = {}
        self._indegree: Counter = Counter(e.cont for entries in lexicons.values() for e in entries)
        self._epsilon_in: dict[str, list[str]] = defaultdict(list)   # lexicon -> lexicons with an epsilon entry to it
        for name, entries in lexicons.items():
            for e in entries:
                if not e.upper and not e.lower:
                    self._epsilon_in[e.cont].append(name)
        self._weights: dict[str, int] = {}

    def weight(self, name: str, stack: frozenset = frozenset()) -> int:
        """How many entries lead into lexicon ``name``, also through epsilon (flag-only) entries."""
        if name in self._weights:
            return self._weights[name]
        w = self._indegree[name] or 1
        for src in self._epsilon_in.get(name, []):
            if src not in stack and src != name:
                w += self.weight(src, stack | {name})
        if not stack:
            self._weights[name] = w
        return w

    def completions(self, name: str, depth: int = 0, stack: frozenset = frozenset()):
        """(tags, lower pieces) that can follow inside one ending, starting at lexicon ``name``.

        The walk stops at the end of the word, at derivational affixes and clitics
        (they are morphemes of their own), at the depth limit and on cycles.
        The empty completion is included where the ending may stop.
        """
        if name == "#" or name not in self.lexicons or depth >= MAX_DEPTH or name in stack:
            return [((), ())]
        if name in self._memo:
            return self._memo[name]
        out: list[tuple[tuple[str, ...], tuple[str, ...]]] = []
        seen = set()

        def push(item):
            if item not in seen and len(out) < MAX_COMPLETIONS:
                seen.add(item)
                out.append(item)

        for e in self.lexicons[name]:
            if has_error_tag(e.upper) or not is_tag_upper(e.upper):
                continue
            tags = tag_tokens(e.upper)
            if _starts_new_morpheme(tags, e.lower):
                push(((), ()))
                continue
            for t2, l2 in self.completions(e.cont, depth + 1, stack | {name}):
                push((tuple(tags) + t2, (e.lower,) + l2 if e.lower else l2))
        if not out:
            out.append(((), ()))
        if not stack:
            self._memo[name] = out
        return out

    def build(self) -> dict[str, list[str]]:
        """``{key: [forms]}``, most frequent form first.

        A form's frequency is the number of lexicon paths that produce it: the
        general paradigm form (``+vuq``) is reached from many stem classes, a
        stem-specific allomorph (``÷ujuq``) from few.
        """
        counts: dict[str, Counter] = defaultdict(Counter)

        def add(tags: list[str] | tuple[str, ...], boundary: str, form: str, weight: int = 1):
            key = "+".join(tags)
            if key:
                counts[key][boundary + form if form else ""] += weight

        for name, entries in self.lexicons.items():
            w = self.weight(name)
            for e in entries:
                if has_error_tag(e.upper) or not is_tag_upper(e.upper) or not e.upper:
                    continue
                tags = tag_tokens(e.upper)
                if not tags:
                    continue
                if _starts_new_morpheme(tags, e.lower):
                    add(tags, *normalise_lower(e.lower), w)   # affix / clitic (maybe a portmanteau)
                    continue
                for t2, l2 in self.completions(e.cont):        # inflectional ending
                    pieces = ([e.lower] if e.lower else []) + list(l2)
                    add(tuple(tags) + t2, *(join_pieces(pieces) if pieces else ("+", "")), w)
        return {k: [v for v, _ in c.most_common(MAX_FORMS)] for k, c in counts.items()}


# --------------------------------------------------------------------------
# Download
# --------------------------------------------------------------------------

def _version_timestamp(models_dir: Path) -> str | None:
    """``analyser-kal/v1.0.3-dev.20261214T105913Z+build.880`` -> ``2026-12-14T10:59:13Z``."""
    try:
        text = (models_dir / "VERSION").read_text(encoding="utf8")
    except OSError:
        return None
    m = re.search(r"(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z", text)
    return f"{m[1]}-{m[2]}-{m[3]}T{m[4]}:{m[5]}:{m[6]}Z" if m else None


def _source_commit(models_dir: Path, log) -> str:
    """The lang-kal commit the installed transducers were built from (else main's head)."""
    params = {"sha": "main", "per_page": 1}
    until = _version_timestamp(models_dir)
    if until:
        params["until"] = until
    try:
        resp = requests.get(f"https://api.github.com/repos/{REPO}/commits", params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()[0]["sha"]
    except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
        log(f"Could not resolve the source commit ({exc}); using main.")
        return "main"


def download_lexc(ref: str, log=print) -> dict[str, str]:
    resp = requests.get(f"https://api.github.com/repos/{REPO}/contents/{AFFIX_DIR}",
                        params={"ref": ref}, timeout=30)
    resp.raise_for_status()
    names = sorted(x["name"] for x in resp.json() if x["name"].endswith(".lexc"))
    out = {}
    for name in names:
        url = f"https://raw.githubusercontent.com/{REPO}/{ref}/{AFFIX_DIR}/{name}"
        log(f"Downloading {name} ...")
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        out[name] = r.text
    return out


def build_table(texts: dict[str, str]) -> dict[str, list[str]]:
    lexicons: dict[str, list[Entry]] = {}
    for text in texts.values():
        for name, entries in parse_lexc(text).items():
            lexicons.setdefault(name, []).extend(entries)
    return Builder(lexicons).build()


def build_underlying(models_dir: Path = MODELS_DIR, force: bool = False, log=print) -> Path:
    out = models_dir / "underlying.json"
    if out.is_file() and not force:
        log(f"{out} already present")
        return out
    ref = _source_commit(models_dir, log)
    log(f"Reading giella-kal affix lexicons at {ref[:12]} ...")
    table = build_table(download_lexc(ref, log))
    models_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": f"https://github.com/{REPO}/tree/{ref}/{AFFIX_DIR}",
        "licence": "GPL-3.0 (giellalt/lang-kal)",
        "forms": table,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    log(f"Done: {len(table)} morpheme keys -> {out}")
    return out


if __name__ == "__main__":
    build_underlying(force="--force" in sys.argv)
