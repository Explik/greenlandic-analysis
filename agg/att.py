"""Pure-Python lookup in AT&T-format transducers (as shipped by Apertium).

``AttFST`` loads an AT&T text file (optionally gzipped) and maps an input
string to all outputs. Input is split into characters and ``<tag>``
multi-character symbols. ``ApertiumMorph`` pairs an analyser and a generator
behind the same ``analyse`` / ``generate`` interface as ``kal.fst.KalFST``.
"""
from __future__ import annotations

import gzip
import re
from collections import defaultdict
from pathlib import Path

EPSILONS = {"@0@", "@_EPSILON_SYMBOL_@", ""}
_ESCAPES = {"@_SPACE_@": " ", "@_TAB_@": "\t"}
_TOKEN = re.compile(r"<[^<>]+>|.", re.S)


def _sym(s: str) -> str:
    if s in EPSILONS:
        return ""
    return _ESCAPES.get(s, s)


def tokenize(s: str) -> list[str]:
    """Characters and ``<tag>`` symbols of an input string."""
    return _TOKEN.findall(s)


class AttFST:
    def __init__(self, path: str | Path, max_results: int = 50, max_depth: int = 400):
        self.max_results = max_results
        self.max_depth = max_depth
        # state -> input symbol ("" = epsilon) -> [(output, target)]
        self.arcs: dict[int, dict[str, list[tuple[str, int]]]] = defaultdict(lambda: defaultdict(list))
        self.finals: dict[int, float] = {}
        self.weights: dict[tuple[int, str, str, int], float] = {}
        opener = gzip.open if str(path).endswith(".gz") else open
        with opener(path, "rt", encoding="utf8") as fh:
            self._read(fh)
        self.arcs = {s: dict(d) for s, d in self.arcs.items()}

    @classmethod
    def from_lines(cls, lines: list[str], **kwargs) -> "AttFST":
        obj = cls.__new__(cls)
        obj.max_results = kwargs.get("max_results", 50)
        obj.max_depth = kwargs.get("max_depth", 400)
        obj.arcs = defaultdict(lambda: defaultdict(list))
        obj.finals = {}
        obj._read(lines)
        obj.arcs = {s: dict(d) for s, d in obj.arcs.items()}
        return obj

    def _read(self, lines) -> None:
        for line in lines:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 4:
                src, dst = int(p[0]), int(p[1])
                self.arcs[src][_sym(p[2])].append((_sym(p[3]), dst))
            elif p and p[0].strip():
                self.finals[int(p[0])] = float(p[1]) if len(p) > 1 and p[1] else 0.0

    def lookup(self, s: str) -> list[str]:
        """All outputs for input ``s`` (in order found, without duplicates)."""
        toks = tokenize(s)
        out: list[str] = []
        seen_out: set[str] = set()
        # (state, position, output so far, epsilon steps since last consumed symbol)
        stack: list[tuple[int, int, str, int]] = [(0, 0, "", 0)]
        visited: set[tuple[int, int, str]] = set()
        while stack:
            state, i, o, eps = stack.pop()
            key = (state, i, o)
            if key in visited or eps > self.max_depth:
                continue
            visited.add(key)
            if i == len(toks) and state in self.finals and o not in seen_out:
                seen_out.add(o)
                out.append(o)
                if len(out) >= self.max_results:
                    break
            arcs = self.arcs.get(state)
            if not arcs:
                continue
            for b, nxt in arcs.get("", ()):
                stack.append((nxt, i, o + b, eps + 1))
            if i < len(toks):
                for b, nxt in arcs.get(toks[i], ()):
                    stack.append((nxt, i + 1, o + b, 0))
        return out

    def input_symbols(self) -> set[str]:
        return {a for d in self.arcs.values() for a in d if a}


_BAD = re.compile(r"[#@]")


class ApertiumMorph:
    """Analyser + generator pair with the ``analyse`` / ``generate`` interface of ``KalFST``."""

    def __init__(self, analyser: AttFST, generator: AttFST, like: dict[str, str] | None = None,
                 preverbs: tuple[str, ...] = (), verb_tag: str = "<vblex>"):
        self.analyser = analyser
        self.generator = generator
        # lemma -> donor lemma whose paradigm it follows, for a lemma the dictionary inflects wrongly
        # (Hungarian kedd -> tett): its own readings are dropped and the donor's are used, respelled
        self.like = dict(like or {})
        # prefixes written onto a verb (Hungarian el-, meg-): a verb the dictionary lacks with one
        # (elhoz) is read and generated as the prefix on the verb it has (hoz)
        self.preverbs = tuple(sorted(preverbs, key=len, reverse=True))
        self.verb_tag = verb_tag

    @classmethod
    def load(cls, model_dir: str | Path, like: dict[str, str] | None = None,
             preverbs: tuple[str, ...] = ()) -> "ApertiumMorph":
        d = Path(model_dir)
        return cls(AttFST(d / "analyser.att.gz"), AttFST(d / "generator.att.gz"), like, preverbs)

    def _preverb(self, word: str) -> list[str]:
        """Readings of ``word`` as a preverb on a verb the dictionary has: elhozhatom → elhoz<vblex>…"""
        for p in self.preverbs:
            if word.startswith(p) and len(word) > len(p) + 1:
                found = [p + r for r in self._lookup(word[len(p):], preverbs=False)
                         if "<" in r and r[r.index("<"):].startswith(self.verb_tag)]
                if found:
                    return found
        return []

    def _lookup(self, word: str, preverbs: bool = True) -> list[str]:
        results = [r for r in self.analyser.lookup(word) if r.split("<", 1)[0] not in self.like]
        for lemma, donor in self.like.items():
            if word.startswith(lemma):
                results += [lemma + r[len(donor):] for r in self.analyser.lookup(donor + word[len(lemma):])
                            if r.startswith(donor + "<")]
        if not results and preverbs:
            results = self._preverb(word)
        return results

    def analyse(self, word: str) -> list[tuple[str, float]]:
        word = word.strip()
        if not word:
            return []
        results = self._lookup(word)
        if not results and word != word.lower():
            results = self._lookup(word.lower())
        return [(r, 0.0) for r in dict.fromkeys(results) if r and not r.startswith("@")]

    def generate(self, analysis: str) -> list[str]:
        lemma = analysis.split("<", 1)[0]
        if lemma in self.like:
            donor = self.like[lemma]
            return [lemma + f[len(donor):] for f in self.generate(donor + analysis[len(lemma):])
                    if f.startswith(donor)]
        # "~" marks a form the post-generator would adjust (Hungarian a/az): keep the plain form
        forms = (f.replace("~", "") for f in self.generator.lookup(analysis) if f and not _BAD.search(f))
        forms = list(dict.fromkeys(f for f in forms if f))
        if not forms and self.verb_tag in analysis:
            p = next((p for p in self.preverbs if lemma.startswith(p) and len(lemma) > len(p) + 1), None)
            if p:
                forms = [p + f for f in self.generate(analysis[len(p):])]
        return forms
