"""Thin wrapper around the giella-kal HFST transducers (via pyhfst)."""
from __future__ import annotations

import re
from pathlib import Path

import pyhfst

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
ANALYSER_PATH = MODELS_DIR / "analyser-gt-desc.hfstol"
GENERATOR_PATH = MODELS_DIR / "generator-gt-norm.hfstol"

# Tags the descriptive analyser may emit but the normative generator may reject.
_STRIPPABLE = re.compile(r"\+(?:Sem|Orth|Use|OLang)/[^+]+")


class KalFST:
    def __init__(self, analyser_path: Path = ANALYSER_PATH, generator_path: Path = GENERATOR_PATH):
        self.analyser = pyhfst.HfstInputStream(str(analyser_path)).read()
        self.generator = pyhfst.HfstInputStream(str(generator_path)).read()

    # -- analysis ---------------------------------------------------------
    def analyse(self, word: str) -> list[tuple[str, float]]:
        word = word.strip()
        if not word:
            return []
        results = self.analyser.lookup(word)
        if not results and word != word.lower():
            results = self.analyser.lookup(word.lower())
        seen: dict[str, float] = {}
        for analysis, weight in results:
            if analysis not in seen or weight < seen[analysis]:
                seen[analysis] = weight
        return sorted(seen.items(), key=lambda kv: kv[1])

    # -- generation -------------------------------------------------------
    def generate(self, analysis: str) -> list[str]:
        forms = self._gen(analysis)
        if not forms:
            stripped = _STRIPPABLE.sub("", analysis)
            if stripped != analysis:
                forms = self._gen(stripped)
        return forms

    def _gen(self, analysis: str) -> list[str]:
        out: list[str] = []
        for form, _w in self.generator.lookup(analysis):
            if form not in out:
                out.append(form)
        return out

    # -- inventory --------------------------------------------------------
    def generator_symbols(self) -> list[str]:
        try:
            return [s for s in self.generator.tr.alphabet.keyTable if isinstance(s, str)]
        except AttributeError:  # pyhfst internals changed
            return []
