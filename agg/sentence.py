"""Sentence analyser: every word of a sentence built up one ending at a time.

The sentence is split into words, each word is analysed, and the endings
builder (``agg.build.build_up``) builds it up from its base form. Words the
dictionary does not know, and words of a part of speech the builder does not
cover, are kept as single steps, so they still get a translation::

    Holnap a barátommal moziba megyünk
    holnap      /holnap/ → holnap
    a           /a/ → a
    barátommal  /barát +om ±val/ → barátommal
    moziba      /mozi +ba/ → moziba
    megyünk     /megy +ünk/ → megyünk

For the Apertium languages a word and the next are analysed together when the
analyser reads them as one unit: the Mongolian question particle goes with its
verb (*байцгаана уу*), since on its own *уу* reads as the verb "drink!".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from .build import Morphology, Step, build_up, contrast, notation, parse, supported
from .profiles import Language

_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)

STATUS_BUILT = "built"
STATUS_UNKNOWN = "unknown"            # no analysis
STATUS_UNSUPPORTED = "unsupported"    # a part of speech the builder does not cover


@dataclass
class WordResult:
    token: str                       # as written in the sentence
    readings: list[str]
    reading: int                     # index into readings (0 when there are none)
    steps: list[Step]
    status: str = STATUS_BUILT
    contrast: tuple[str, list[Step]] | None = None
    pos: str = ""

    @property
    def analysis(self) -> str:
        return self.readings[self.reading] if self.readings else ""

    @property
    def final(self) -> Step:
        return self.steps[-1]


def _joins(pair: str, lang: Language, morph: Morphology) -> bool:
    """Whether the analyser reads two words as one unit (Mongolian *байцгаана уу*)."""
    return any(parse(a, lang).joined for a, _ in morph.analyse(pair))


def tokenize(sentence: str, lang: Language | None = None, morph: Morphology | None = None) -> list[str]:
    """Words of a sentence, punctuation stripped.

    With an Apertium language and its analyser, two adjacent words separated by
    spaces only are kept together when the analyser reads them as one unit.
    """
    matches = list(_WORD.finditer(sentence))
    words = [m.group() for m in matches]
    if lang is None or morph is None or lang.engine != "apertium":
        return words
    out: list[str] = []
    i = 0
    while i < len(matches):
        if i + 1 < len(matches):
            gap = sentence[matches[i].end():matches[i + 1].start()]
            pair = f"{words[i]} {words[i + 1]}"
            if gap.strip() == "" and _joins(pair, lang, morph):
                out.append(pair)
                i += 2
                continue
        out.append(words[i])
        i += 1
    return out


def _first_tag(analysis: str) -> str:
    m = re.search(r"<([^<>]+)>", analysis)
    return m.group(1) if m else ""


def _rebuilds(steps: list[Step], token: str) -> bool:
    return steps[-1].form.rstrip("-").lower() == token.lower()


def analyse_word(token: str, lang: Language, morph: Morphology, check: Callable[[str], bool] | None = None,
                 reading: int | None = None, with_contrast: bool = True) -> WordResult:
    """Analyse one word and build it up.

    ``reading=None`` picks the first reading whose build-up gives back the word as
    written (Georgian *და* "and" before the vocative of "sister", which builds *დავ*),
    or the first reading when none does.
    """
    readings = [a for a, _ in morph.analyse(token)]
    if not readings:
        return WordResult(token, [], 0, [Step(token, "", status=STATUS_UNKNOWN)], STATUS_UNKNOWN)

    built: dict[int, list[Step]] = {}
    if reading is None or not 0 <= reading < len(readings):
        reading = 0
        for i, a in enumerate(readings):
            if not supported(a, lang):
                continue
            built[i] = build_up(a, lang, morph, word=token, check=check)
            if _rebuilds(built[i], token):
                reading = i
                break
    analysis = readings[reading]
    pos = "" if lang.build else (parse(analysis, lang).pos or _first_tag(analysis))
    if not supported(analysis, lang):
        return WordResult(token, readings, reading, [Step(token, analysis, status=STATUS_UNSUPPORTED)],
                          STATUS_UNSUPPORTED, pos=pos)
    steps = built.get(reading) or build_up(analysis, lang, morph, word=token, check=check)
    opposite = contrast(analysis, lang, morph) if with_contrast else None
    return WordResult(token, readings, reading, steps, STATUS_BUILT, opposite, pos)


def learner_line(steps: list[Step], lang: Language) -> str:
    """The word's endings in learner notation: ``/ház +aim +ban/ → házaimban``."""
    return lang.summary(steps) if lang.summary else notation(steps)


def contrast_line(opposite: tuple[str, list[Step]], lang: Language) -> str:
    """``Positive, for contrast: /ajor {+vuŋa}/ → Ajorpunga = I am bad``."""
    label, other = opposite
    line = f"{label}, for contrast: {learner_line(other, lang)}"
    meaning = other[-1].translation if other else None
    return f"{line} = {meaning}" if meaning else line


def learner_lines(steps: list[Step], lang: Language, meanings: list[str] | None = None,
                  opposite: tuple[str, list[Step]] | None = None) -> list[str]:
    """The learner line, one ``- form = meaning`` line per step, and the contrast if any.

    ``meanings`` overrides the translations (an edited table); an empty meaning falls
    back to what the ending means.
    """
    if meanings is None:
        meanings = [s.translation or "" for s in steps]
    lines = [learner_line(steps, lang), ""]
    for s, m in zip(steps, meanings):
        m = m or s.gloss
        lines.append(f"- {s.form} = {m}" if m else f"- {s.form}")
    if opposite:
        lines += ["", contrast_line(opposite, lang)]
    return lines


@dataclass
class SentenceResult:
    sentence: str
    words: list[WordResult] = field(default_factory=list)
    translation: str | None = None


def bold_word(line: str) -> str:
    """``/szeret +nél/ → **szeretnél**``; a word with no breakdown is just ``**együtt**``."""
    breakdown, arrow, word = line.rpartition("/ → ")
    if not arrow or not breakdown.startswith("/"):
        return line
    base = breakdown[1:]
    if " " not in base and base.casefold() == word.casefold():
        return f"**{word}**"
    return f"{breakdown}{arrow}**{word}**"


def word_lines(w: WordResult, lang: Language, meanings: list[str] | None = None) -> list[str]:
    if w.status == STATUS_UNKNOWN:
        m = (meanings or [w.final.translation or ""])[0]
        return [f"{w.token}: not in the {lang.name} dictionary" + (f" ({m})" if m else "")]
    if w.status == STATUS_UNSUPPORTED:
        m = (meanings or [w.final.translation or ""])[0]
        return [f"{w.token}: {w.analysis}, not broken down" + (f" ({m})" if m else "")]
    lines = learner_lines(w.steps, lang, meanings, w.contrast)
    return [bold_word(lines[0]), *lines[1:]]


def to_markdown(result: SentenceResult, lang: Language,
                meanings: list[list[str] | None] | None = None) -> str:
    """The whole sentence for a learner: its translation, then every word's breakdown."""
    lines = [f"**{result.sentence}**", ""]
    if result.translation:
        lines += [f"*{result.translation}*", ""]
    for i, w in enumerate(result.words):
        m = meanings[i] if meanings else None
        lines += [*word_lines(w, lang, m), ""]
    return "\n".join(lines).rstrip() + "\n"
