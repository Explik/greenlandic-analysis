"""Underlying-form notation for an analysis, e.g. ``ateq-QAR{+vuq} ⟹ ateqarpoq``.

The notation of the learner grammars:

* Derivational morphemes and clitics are written by their tag, with a sign:
  ``+MIU`` is *additive* (simply added: Qaqortoq+MIU ⟹ Qaqortormiu), ``-QAR`` /
  ``-SSA`` / ``-U`` are *truncative* (they delete a preceding consonant:
  Qaqortoq-U{+vuq} ⟹ Qaqortuuvoq).
* Inflectional endings are written in braces: ``{+vuq}``. ``{±mi}`` means the
  type of stem, not the ending, decides whether the consonant is deleted.
* After ⟹ comes the written word.

The morph forms come from ``models/underlying.json`` (built from the giella-kal
lexicons by ``scripts/build_underlying.py``). An ending often has several
allomorphs there, and the compiled transducers do not say which one a word
used: the allomorphs whose joined (phonemic) form is closest to the real word
are chosen. The result is *verified* when that distance is small enough to be
explained by assimilation at the morpheme boundaries (``atiqmiu`` ~ *atermiu*).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import tags as T

UNDERLYING_PATH = Path(__file__).resolve().parent.parent / "models" / "underlying.json"

VOWELS = set("aiu")
BEAM = 24
MAX_MERGE = 3          # adjacent morphemes that may share one (portmanteau) lexicon entry

# Kept out of the lookup keys, as in the builder.
_IGNORED_PREFIXES = ("Gram/", "Sem/", "Orth/", "Use/", "OLang/", "Err/", "Hom/", "Dial/", "Area/", "Cmp/", "Foc/")
_IGNORED = {"Hyb", "Der/Vok", "encl"}
_INFLECTION = (set(T.MOODS) | set(T.CASES) | set(T.NUMBERS) | set(T.PERSONS) | set(T.OBJECTS)
               | set(T.POSSESSORS))


@dataclass
class Morph:
    kind: str             # "root" | "der" | "infl" | "clitic"
    tags: str             # lookup key, e.g. "QAR+Der/nv" or "V+Ind+3Sg"
    boundary: str         # chosen allomorph's boundary: "+", "-", "÷", "=" ("" for the root)
    form: str | None      # chosen phonemic form, "" for a zero ending, None when not in the table
    label: str = ""       # how it is written: "ateq", "-QAR", "{+vuq}", "{±mi}", "+LU"

    @property
    def text(self) -> str:
        return self.label


@dataclass
class Underlying:
    morphs: list[Morph]
    joined: str           # phonemic form after the boundaries are applied (for verification)
    target: str           # the real word, spelled phonemically
    distance: int
    verified: bool
    surface: str = ""     # the written word ("ateqarpoq", or a stem "ateqar-")

    @property
    def notation(self) -> str:
        return "".join(m.text for m in self.morphs)

    @property
    def text(self) -> str:
        return f"{self.notation} ⟹ {self.surface}" if self.surface else self.notation


# --------------------------------------------------------------------------
# Spelling
# --------------------------------------------------------------------------

def phonemic(orth: str) -> str:
    """Orthography -> phonemic spelling: e -> i, o -> u, (n)ng -> (ŋ)ŋ, lower case."""
    s = orth.lower().strip().rstrip("-")
    s = s.replace("nng", "ŋŋ").replace("ng", "ŋ")
    return s.replace("e", "i").replace("o", "u")


def attach(stem: str, boundary: str, form: str) -> str:
    """Apply one boundary: ``attach("atiq", "-", "qar") == "atiqar"``."""
    if boundary == "-" and stem and stem[-1] not in VOWELS:
        stem = stem[:-1]
    elif boundary == "÷":
        if stem and stem[-1] not in VOWELS:
            stem = stem[:-1]
        if stem and stem[-1] in VOWELS:
            stem = stem[:-1]
    return stem + form


# Sound changes at morpheme boundaries that the comparison with the real word forgives:
# consonant assimilation (atiqar+vuq -> ateqarpoq, atiq+miu -> atermiu) and v-deletion
# between vowels (taku+vaa -> takuaa).
_FREE_SUBST = {frozenset(p) for p in ("vp", "qr", "gk", "ts", "vf")}
_FREE_DELETE = {"v"}


def _sub_cost(a: str, b: str) -> int:
    return 0 if a == b or frozenset((a, b)) in _FREE_SUBST else 1


def _edit_rows(a: str, b: str) -> list[int]:
    """Last row of the edit-distance table from ``a`` (joined form) to every prefix of ``b`` (real word)."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        dele = 0 if ca in _FREE_DELETE else 1
        cur = [prev[0] + dele] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + dele, cur[j - 1] + 1, prev[j - 1] + _sub_cost(ca, cb))
        prev = cur
    return prev


def distance(a: str, b: str) -> int:
    return _edit_rows(a, b)[-1]


def prefix_distance(a: str, b: str) -> int:
    """How far ``a`` is from the closest prefix of ``b``."""
    return min(_edit_rows(a, b))


# --------------------------------------------------------------------------
# Table
# --------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, list[str]] | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf8"))["forms"]
    except (OSError, ValueError, KeyError):
        return None


def table(path: Path = UNDERLYING_PATH) -> dict[str, list[str]] | None:
    return _load(str(path))


def available(path: Path = UNDERLYING_PATH) -> bool:
    return table(path) is not None


def _split_value(value: str) -> tuple[str, str]:
    if value and value[0] in "+-÷=":
        return value[0], value[1:]
    return "+", value


# --------------------------------------------------------------------------
# Segmentation
# --------------------------------------------------------------------------

def _keep(tok: str) -> bool:
    return bool(tok) and tok not in _IGNORED and not tok.startswith(_IGNORED_PREFIXES)


def morpheme_groups(analysis: str) -> tuple[str, list[list[str]]]:
    """Split an analysis into its root and morpheme tag groups.

    ``ateq+QAR+Der/nv+Gram/IV+V+Ind+3Sg+LU`` -> ``("ateq", [["QAR", "Der/nv"], ["V", "Ind", "3Sg"], ["LU"]])``
    """
    tokens = analysis.split("+")
    root, rest = tokens[0], [t for t in tokens[1:] if _keep(t)]
    groups: list[list[str]] = []
    for tok in rest:
        starts = (
            tok in T.POS
            or tok in T.CLITIC_MORPHS
            or (tok.isupper() and tok not in _INFLECTION and not tok.startswith("Der/"))
        )
        if starts or not groups:
            groups.append([tok])
        else:
            groups[-1].append(tok)
    # a bare word-class tag (Qaqortoq+Prop+MIU, aqagu+Adv) only labels the stem: no ending
    groups = [g for g in groups if not (len(g) == 1 and g[0] in T.POS)]
    return root, groups


def group_kind(group: list[str]) -> str:
    if group[0] in T.POS:
        return "infl"
    if group[0] in T.CLITIC_MORPHS:
        return "clitic"
    return "der"


# --------------------------------------------------------------------------
# Signs
# --------------------------------------------------------------------------

def morpheme_sign(values: list[str] | None) -> str:
    """A derivation's or clitic's own sign: that of its most frequent allomorph.

    ``=`` (clitic) counts as additive and ``÷`` as truncative; ``?`` when unknown.
    """
    if not values:
        return "?"
    for v in values:
        b, f = _split_value(v)
        if f:
            return {"=": "+", "÷": "-"}.get(b, b)
    return "+"


def ending_sign(values: list[str], boundary: str, form: str) -> str:
    """``±`` when the same ending is both additive and truncative, depending on the stem."""
    signs = {"=": "+", "÷": "-"}
    seen = {signs.get(b, b) for b, f in map(_split_value, values) if f == form}
    if {"+", "-"} <= seen:
        return "±"
    return signs.get(boundary, boundary)


def _label(m: Morph, groups: list[list[str]], forms: dict[str, list[str]]) -> str:
    if m.kind == "infl":
        if m.form is None:
            return "{?" + m.tags + "}"
        if not m.form:
            return ""
        return "{" + ending_sign(forms.get(m.tags, []), m.boundary, m.form) + m.form + "}"
    # a derivation or clitic (a merged segment lists several): each with its own sign
    return "".join(morpheme_sign(forms.get("+".join(g))) + g[0] for g in groups)


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------

def _segmentations(groups: list[list[str]], forms: dict[str, list[str]]):
    """Ways to cover the groups with table keys.

    Adjacent derivations may share one (portmanteau) lexicon entry, up to
    MAX_MERGE of them; an inflectional ending or clitic is always its own segment.
    Each segment is ``(key, values or None, kind, groups)``.
    """
    n = len(groups)
    kinds = [group_kind(g) for g in groups]
    out: list[list[tuple]] = []

    def rec(i: int, acc: list):
        if len(out) >= 64:
            return
        if i == n:
            out.append(list(acc))
            return
        found = False
        limit = min(n, i + MAX_MERGE) if kinds[i] == "der" else i + 1
        for j in range(i + 1, limit + 1):
            if any(k != "der" for k in kinds[i + 1:j]):
                break
            key = "+".join(t for g in groups[i:j] for t in g)
            if key in forms:
                found = True
                rec(j, acc + [(key, forms[key], kinds[i], groups[i:j])])
        if not found:
            rec(i + 1, acc + [("+".join(groups[i]), None, kinds[i], groups[i:i + 1])])

    rec(0, [])
    return out


def _best(root: str, segs, target: str):
    """Beam search over allomorph choices; returns (distance, joined, [(morph, groups)])."""
    start = phonemic(root)
    beam = [(0, start, [(Morph("root", root, "", start, root), [])])]
    for key, values, kind, groups in segs:
        nxt = []
        for _, joined, morphs in beam:
            if values is None:
                nxt.append((prefix_distance(joined, target), joined,
                            morphs + [(Morph(kind, key, "+", None), groups)]))
                continue
            for value in values:
                b, f = _split_value(value)
                j2 = attach(joined, b, f) if f else joined
                nxt.append((prefix_distance(j2, target), j2, morphs + [(Morph(kind, key, b, f), groups)]))
        nxt.sort(key=lambda x: x[0])
        beam = nxt[:BEAM]
    scored = [(distance(j, target), j, m) for _, j, m in beam]
    return min(scored, key=lambda x: x[0])


def underlying(analysis: str, surface: str, stem: bool = False,
               path: Path = UNDERLYING_PATH) -> Underlying | None:
    """The notation of ``analysis``, whose generated word is ``surface``.

    ``stem`` marks an unfinished stem such as ``ateqar-`` (shown with its hyphen).
    Returns ``None`` when the table has not been built.
    """
    forms = table(path)
    if forms is None:
        return None
    root, groups = morpheme_groups(analysis)
    target = phonemic(surface)
    best = None
    for segs in _segmentations(groups, forms):
        d, joined, pairs = _best(root, segs, target)
        unknown = sum(m.form is None for m, _ in pairs)
        score = (unknown, d, -len(pairs))
        if best is None or score < best[0]:
            best = (score, joined, pairs)
    if best is None:
        return None
    (unknown, d, _), joined, pairs = best
    morphs = []
    for m, gs in pairs:
        if m.kind != "root":
            m.label = _label(m, gs, forms)
        morphs.append(m)
    boundaries = sum(1 for m in morphs[1:] if m.form)
    verified = unknown == 0 and d <= max(1, boundaries)
    word = surface.strip()
    if stem and not word.endswith("-"):
        word += "-"
    return Underlying(morphs, joined, target, d, verified, word)
