"""Stage-by-stage breakdown of a Greenlandic word.

Starting from a full analysis such as::

    ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Sg+2PlO+LU

morphemes are peeled off and each intermediate analysis is fed back to the
generator, giving the build-up of the word::

    ilinniartip-          (stem)
    ilinniartippassi      I teach you
    ilinniartissavassi    I will teach you
    ilinniartissavassilu  and I will teach you
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Protocol

from . import tags as T

_INFLECTION = set(T.MOODS) | set(T.CASES) | set(T.NUMBERS) | set(T.PERSONS) | set(T.OBJECTS) | set(T.POSSESSORS)


class Generator(Protocol):
    def generate(self, analysis: str) -> list[str]: ...


@dataclass
class Stage:
    kind: str                     # "stem" | "word" | "clitic"
    surface: str                  # e.g. "ilinniartip-", "ilinniartippassi"
    analysis: str                 # tag string for this stage
    added: list[str] = field(default_factory=list)  # tokens new relative to the previous stage
    citation: str | None = None   # full word used to represent a stem (e.g. "ilinniartippaa")

    @property
    def translatable(self) -> str:
        """The text to send to a translator (a bare stem can't be translated)."""
        return self.citation or self.surface.rstrip("-")


# --------------------------------------------------------------------------
# Token helpers
# --------------------------------------------------------------------------

def _is_affix(tok: str) -> bool:
    """A derivational affix token such as TIP, SSA, NIAR, IP (not a tag)."""
    return (
        "/" not in tok
        and tok.isupper()
        and tok not in T.POS
        and tok not in _INFLECTION
        and tok not in T.CLITIC_MORPHS
    )


def _split_tail(tail: list[str]) -> tuple[list[str], list[list[str]]]:
    """Split the tokens after (and including) the last POS into inflection and clitic groups.

    Each clitic group is one clitic morpheme plus any tag tokens that follow it
    (e.g. ``TTAAQ+encl``).
    """
    infl: list[str] = []
    groups: list[list[str]] = []
    for tok in tail:
        if tok in T.CLITIC_MORPHS:
            groups.append([tok])
        elif groups:
            groups[-1].append(tok)
        else:
            infl.append(tok)
    return infl, groups


def _diff(new: list[str], old: list[str]) -> list[str]:
    """Tokens in ``new`` not present in ``old`` (multiset difference, order kept)."""
    remaining = Counter(old)
    out = []
    for tok in new:
        if remaining[tok]:
            remaining[tok] -= 1
        else:
            out.append(tok)
    return out


def _der_after(tokens: list[str], start: int) -> str | None:
    for tok in tokens[start + 1:]:
        if tok.startswith("Der/"):
            return tok
        if _is_affix(tok) or tok in T.POS:
            return None
    return None


# --------------------------------------------------------------------------
# Stems
# --------------------------------------------------------------------------

_VERB_ENDINGS = [
    (re.compile(r"ngila[aq]$"), "ngit"),   # negated: nerinngilaq -> nerinngit-
    (re.compile(r"(?<=[aeiou])v(?:oq|aa)$"), ""),  # nerivoq -> neri-
    (re.compile(r"p(?:oq|aa)$"), ""),       # ilinniartippaa -> ilinniartip-
    (re.compile(r"aaq$"), "a"),             # ilinniartissaaq -> ilinniartissa-
]


def verb_stem_from_citation(citation: str) -> str | None:
    for pattern, repl in _VERB_ENDINGS:
        if pattern.search(citation):
            return pattern.sub(repl, citation)
    return None


def stem_surface(prefix: list[str], nominal: bool, fst: Generator) -> tuple[str, str | None]:
    """Return (stem with trailing '-', citation form used to derive it)."""
    base = "+".join(prefix)
    if nominal:
        forms = fst.generate(base + "+N+Abs+Sg")
        if forms:
            return forms[0] + "-", forms[0]
    else:
        for infl in ("+V+Ind+3Sg+3SgO", "+V+Ind+3Sg"):
            forms = fst.generate(base + infl)
            if forms:
                stem = verb_stem_from_citation(forms[0])
                return (stem + "-" if stem else forms[0]), forms[0]
    # Fallback: hyphenated underlying morphemes, e.g. "ilinniar-tip-"
    morphs = [prefix[0]] + [t.lower() for t in prefix[1:] if _is_affix(t)]
    return "-".join(morphs) + "-", None


# --------------------------------------------------------------------------
# Description of what a stage adds
# --------------------------------------------------------------------------

def describe(added: list[str]) -> str:
    """Short English description of the morphemes a stage adds."""
    parts: list[str] = []
    infl: list[str] = []
    for tok in added:
        if tok.startswith(("Der/", "Gram/", "Sem/", "Orth/", "Use/", "OLang/")) or tok == "encl":
            continue
        if tok in T.POS:
            continue
        if tok in _INFLECTION:
            infl.append(tok)
            continue
        if not tok.isupper():
            parts.append(f"root: {tok}")
            continue
        g = T.gloss(tok)
        parts.append(f"{tok}: {g}" if g else tok)
    if infl:
        bits = []
        for tok in infl:
            if tok in T.PERSONS:
                bits.append(f"subject {T.PERSONS[tok]}")
            elif tok in T.OBJECTS:
                bits.append(f"object {T.OBJECTS[tok]}")
            elif tok in T.POSSESSORS:
                bits.append(f"possessor {T.POSSESSORS[tok]}")
            else:
                bits.append(T.gloss(tok))
        parts.append(f"{'+'.join(infl)}: " + ", ".join(bits))
    return "; ".join(parts)


# --------------------------------------------------------------------------
# Main algorithm
# --------------------------------------------------------------------------

def _match_case(surface: str, word: str | None) -> str:
    if word and word[:1].isupper() and surface:
        return surface[0].upper() + surface[1:]
    return surface


def breakdown(analysis: str, fst: Generator, word: str | None = None,
              show_all_stems: bool = False) -> list[Stage]:
    tokens = analysis.split("+")
    pos_idx = [i for i, t in enumerate(tokens) if i > 0 and t in T.POS]
    if not pos_idx:
        forms = fst.generate(analysis)
        return [Stage("word", _match_case(forms[0] if forms else analysis, word), analysis, tokens)]

    last_pos = pos_idx[-1]
    infl, clitic_groups = _split_tail(tokens[last_pos:])
    final_pos = tokens[last_pos]
    cuts = [i for i in range(1, last_pos) if _is_affix(tokens[i])]
    bounds = cuts + [last_pos]                       # prefix_k = tokens[:bounds[k]]

    def nominal(k: int) -> bool:
        if k < len(cuts):
            der = _der_after(tokens, cuts[k])
            return bool(der) and der.startswith("Der/n")
        return final_pos != "V"

    def word_for(prefix: list[str]) -> tuple[str, list[str]] | None:
        """Generate a word from a prefix; returns (form, tokens used) or None."""
        toks = prefix + infl
        forms = fst.generate("+".join(toks))
        if forms:
            return forms[0], toks
        if any(t in T.POS for t in prefix[1:]):
            # an inflected noun inside the word, e.g. Nuuk+Prop+Lok+Sg+Gram/Hyb+IP:
            # the prefix is a complete word on its own ("Nuummi")
            trimmed = list(prefix)
            while trimmed and "/" in trimmed[-1]:
                trimmed.pop()
            forms = fst.generate("+".join(trimmed))
            if forms:
                return forms[0], trimmed
        return None

    prefixes = [tokens[:b] for b in bounds]
    words = [word_for(p) for p in prefixes]
    base = next((k for k, w in enumerate(words) if w), len(prefixes) - 1)

    stages: list[Stage] = []
    prev_tokens: list[str] = []

    def add(kind: str, surface: str, toks: list[str], citation: str | None = None):
        nonlocal prev_tokens
        stages.append(Stage(kind, _match_case(surface, word), "+".join(toks),
                            _diff(toks, prev_tokens), citation))
        prev_tokens = toks

    def add_stem(k: int):
        stem, citation = stem_surface(prefixes[k], nominal(k), fst)
        add("stem", stem, prefixes[k], citation)

    for k in range(len(prefixes)):
        if k < base:
            # the bare root is skipped unless asked for, but a derived stem before the
            # first word is kept (Ivittoormiu- between Ivittuut and Ivittoormiuuvoq)
            if show_all_stems or k > 0:
                add_stem(k)
            continue
        found = words[k]
        if k == base:
            inner_noun = found is not None and found[1] != prefixes[k] + infl
            stem, citation = stem_surface(prefixes[k], nominal(k), fst)
            if not inner_noun and (found is None or stem.rstrip("-") != found[0]):
                add("stem", stem, prefixes[k], citation)
        if found is None:
            if k != base:
                add_stem(k)
            continue
        w, toks = found
        if stages and stages[-1].kind == "word" and stages[-1].surface.lower() == w.lower():
            continue
        if k != base and stages and stages[-1].kind == "stem" and toks == prefixes[k] + infl:
            # an affix added to a bare stem (e.g. najugaq- + QAR): show the new
            # stem (najugaqar-) before the word built on it
            stem, citation = stem_surface(prefixes[k], nominal(k), fst)
            if stem.rstrip("-").lower() not in (w.lower(), stages[-1].surface.rstrip("-").lower()):
                add("stem", stem, prefixes[k], citation)
        add("word", w, toks)

    full = prefixes[-1] + infl
    for j in range(1, len(clitic_groups) + 1):
        toks = full + [t for g in clitic_groups[:j] for t in g]
        forms = fst.generate("+".join(toks))
        if forms:
            add("clitic", forms[0], toks)

    return stages
