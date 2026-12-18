"""Breakdown RAG: let an LLM pick the steps a learner needs from FST-verified forms.

The FST *retrieves* candidates for each word of a sentence:

* breakdown stages (``biili``, ``biileqar-``, ``biileqarnanga``),
* slot alternatives that swap one ending (``ContNeg → Ind``: ``biileqarpunga``),
* forms with one derivational affix dropped,

optionally with machine translations as hints. The model only *selects and
glosses* candidates by id, and the surface forms shown are taken from the
candidates. So every Greenlandic form shown was produced by the generator::

    - biili = car
    - biileqar- = have a car
    - biileqarnanga = I don't have a car
    - biileqarpunga = I have a car
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from dotenv import load_dotenv

from . import tags as T
from .breakdown import _is_affix, breakdown, describe
from .graph import SLOTS, alternatives

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

DEFAULT_MODEL = "gpt-4.1-mini"
MODELS = ["gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini", "gpt-4o"]
MAX_CONTRASTS = 2


class RagError(RuntimeError):
    pass


class Morphology(Protocol):
    def analyse(self, word: str) -> list[tuple[str, float]]: ...
    def generate(self, analysis: str) -> list[str]: ...


@dataclass
class Candidate:
    id: str                 # e.g. "w0.c3"
    word_index: int         # which word of the sentence
    reading: int            # which analysis of that word (0 = most likely)
    kind: str               # "stem" | "stage" | "clitic" | "alternative" | "dropped"
    form: str               # what the learner sees: "biili", "biileqar-", "biileqarpunga"
    analysis: str
    grammar: str            # English description of the stage / change
    translatable: str       # text sent to a translator for a hint
    hint: str | None = None


@dataclass
class Step:
    candidate: Candidate
    meaning: str
    contrast: bool = False


@dataclass
class WordBreakdown:
    word: str
    reading: int | None
    steps: list[Step] = field(default_factory=list)


# --------------------------------------------------------------------------
# Retrieval
# --------------------------------------------------------------------------

_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)


def tokenize(sentence: str) -> list[str]:
    """Words of a sentence, punctuation stripped."""
    return _WORD.findall(sentence)


def dropped_affix_variants(analysis: str, fst: Morphology) -> list[tuple[str, str, str]]:
    """Forms of ``analysis`` with one derivational affix removed.

    Returns (analysis, form, affix) for every variant the generator accepts and
    that differs from the original word. The affix goes together with the tags
    that follow it (``Der/vv``, ``Gram/TV``, …).
    """
    tokens = analysis.split("+")
    original = {f.lower() for f in fst.generate(analysis)}
    out: list[tuple[str, str, str]] = []
    seen: set[str] = set(original)
    for i in range(1, len(tokens)):
        if not _is_affix(tokens[i]):
            continue
        j = i + 1
        while j < len(tokens) and "/" in tokens[j]:
            j += 1
        new = "+".join(tokens[:i] + tokens[j:])
        forms = fst.generate(new)
        if forms and forms[0].lower() not in seen:
            seen.add(forms[0].lower())
            out.append((new, forms[0], tokens[i]))
    return out


def _stem_form(surface: str, citation: str | None) -> str:
    """Nominal stems are shown in their citation form (biili, not biili-)."""
    if citation and surface.rstrip("-").lower() == citation.lower():
        return citation
    return surface


def distinct_readings(readings: list[tuple[str, float]]) -> list[str]:
    """Analyses in order, minus those that only add spelling tags (``Orth/Alt``) to an earlier one."""
    out: list[str] = []
    seen: set[str] = set()
    for analysis, _weight in readings:
        key = "+".join(t for t in analysis.split("+") if not t.startswith("Orth/"))
        if key not in seen:
            seen.add(key)
            out.append(analysis)
    return out


def gather_candidates(word: str, word_index: int, fst: Morphology, slots: list[str] | None = None,
                      max_readings: int = 3) -> list[Candidate]:
    """FST-verified candidate forms for one word, from its first readings."""
    slots = list(SLOTS) if slots is None else slots
    cands: list[Candidate] = []
    seen: set[str] = set()

    def add(reading: int, kind: str, form: str, analysis: str, grammar: str, translatable: str):
        key = form.lower()
        if key in seen:
            return
        seen.add(key)
        cands.append(Candidate(f"w{word_index}.c{len(cands)}", word_index, reading, kind, form,
                               analysis, grammar, translatable))

    for r, analysis in enumerate(distinct_readings(fst.analyse(word))[:max_readings]):
        for s in breakdown(analysis, fst, word=word, show_all_stems=True):
            if s.kind == "stem":
                add(r, "stem", _stem_form(s.surface, s.citation), s.analysis,
                    describe(s.added), s.translatable)
            else:
                add(r, "stage" if s.kind == "word" else "clitic", s.surface, s.analysis,
                    describe(s.added), s.surface)
        for alt in alternatives(analysis, fst, slots, match_case=word):
            add(r, "alternative", alt.surface, alt.analysis,
                f"{SLOTS[alt.slot][0]}: {alt.label} ({T.gloss(alt.new)})", alt.surface)
        for new, form, affix in dropped_affix_variants(analysis, fst):
            gloss = T.gloss(affix)
            add(r, "dropped", form, new, f"without {affix}" + (f" ({gloss})" if gloss else ""), form)
    return cands


def attach_hints(cands: list[Candidate],
                 translate: Callable[[list[str]], list[str] | None]) -> bool:
    """Fill ``hint`` from a batch translator; returns whether hints were added."""
    if not cands:
        return False
    hints = translate([c.translatable for c in cands])
    if not hints:
        return False
    for c, h in zip(cands, hints):
        c.hint = h
    return True


# --------------------------------------------------------------------------
# Prompt and structured output
# --------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are a West Greenlandic (Kalaallisut) tutor. For each word of the learner's \
input you build a short, logical breakdown: from the root, through the steps \
that add meaning, to the full word, in the style

- biili = car
- biileqar- = have a car
- biileqarnanga = I don't have a car

Rules:
- You may only use candidates from the list, referenced by their "id". Never \
invent Greenlandic forms; the app shows the candidate's form, not yours.
- Pick the reading that fits the sentence best and use candidates of that reading.
- Keep only steps that help a learner: usually the root, each step that adds \
real meaning, and the full word. Skip near-duplicate stages. Order them from \
the root to the full word, and always end with the word itself.
- "meaning" is a short, natural English gloss (a few words) of that form, not \
a grammar description. Use the grammar notes and translation hints, but \
correct hints that are clearly wrong.
{contrasts}
- "sentence_meaning" is a natural English translation of the whole input.
"""

CONTRASTS_ON = (
    f"- You may add up to {MAX_CONTRASTS} contrasting forms per word (kind \"alternative\" "
    "or \"dropped\") when the contrast teaches something, e.g. the positive form of a "
    "negative word. Put them after the word and set \"contrast\": true."
)
CONTRASTS_OFF = "- Do not add contrasting forms: set \"contrast\": false on every step."

RESPONSE_SCHEMA: dict[str, Any] = {
    "name": "learner_breakdown",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["words", "sentence_meaning"],
        "properties": {
            "words": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["word", "reading", "steps"],
                    "properties": {
                        "word": {"type": "string"},
                        "reading": {"type": "integer"},
                        "steps": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": ["candidate_id", "meaning", "contrast"],
                                "properties": {
                                    "candidate_id": {"type": "string"},
                                    "meaning": {"type": "string"},
                                    "contrast": {"type": "boolean"},
                                },
                            },
                        },
                    },
                },
            },
            "sentence_meaning": {"type": "string"},
        },
    },
}


def build_messages(sentence: str, words: list[str], cands: list[Candidate],
                   include_contrasts: bool = True) -> list[dict[str, str]]:
    system = SYSTEM_PROMPT.format(contrasts=CONTRASTS_ON if include_contrasts else CONTRASTS_OFF)
    payload = {
        "input": sentence,
        "words": [
            {
                "index": i,
                "word": w,
                "candidates": [
                    {k: v for k, v in asdict(c).items()
                     if k in ("id", "reading", "kind", "form", "analysis", "grammar", "hint") and v is not None}
                    for c in cands if c.word_index == i
                ],
            }
            for i, w in enumerate(words)
        ],
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


# --------------------------------------------------------------------------
# OpenAI
# --------------------------------------------------------------------------

def default_model() -> str:
    return os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL


def get_client():
    """An OpenAI client using ``OPENAI_API_KEY`` (environment or ``.env``)."""
    if not os.environ.get("OPENAI_API_KEY"):
        raise RagError("OPENAI_API_KEY is not set. Add it to the environment or to `.env` in the project root.")
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RagError("The `openai` package is not installed: run `pip install -r requirements.txt`.") from exc
    return OpenAI()


def select(client, model: str, messages: list[dict[str, str]]) -> dict:
    """Ask the model to select and gloss candidates; returns the parsed JSON."""
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=messages,
            response_format={"type": "json_schema", "json_schema": RESPONSE_SCHEMA},
            temperature=0.2,
        )
    except Exception as exc:  # noqa: BLE001 - surface any API error to the page
        raise RagError(f"OpenAI request failed: {exc}") from exc
    msg = resp.choices[0].message
    if getattr(msg, "refusal", None):
        raise RagError(f"The model refused: {msg.refusal}")
    try:
        return json.loads(msg.content)
    except (TypeError, json.JSONDecodeError) as exc:
        raise RagError("The model did not return valid JSON.") from exc


# --------------------------------------------------------------------------
# Resolution and output
# --------------------------------------------------------------------------

def resolve(result: dict, cands: list[Candidate], words: list[str]) -> tuple[list[WordBreakdown], list[str]]:
    """Map the model's candidate ids back to candidates.

    Returns one breakdown per input word (in input order) and warnings about
    ids that do not exist or belong to another word.
    """
    by_id = {c.id: c for c in cands}
    out = [WordBreakdown(w, None) for w in words]
    warnings: list[str] = []
    for entry in result.get("words", []):
        for step in entry.get("steps", []):
            cid = step.get("candidate_id", "")
            cand = by_id.get(cid)
            if cand is None:
                warnings.append(f"Ignored unknown candidate id {cid!r} ({step.get('meaning', '')!r}).")
                continue
            wb = out[cand.word_index]
            if any(s.candidate.id == cid for s in wb.steps):
                continue
            if wb.reading is None and not step.get("contrast"):
                wb.reading = cand.reading
            wb.steps.append(Step(cand, step.get("meaning", "").strip(), bool(step.get("contrast"))))
    return out, warnings


def to_markdown(breakdowns: list[WordBreakdown], sentence_meaning: str = "") -> str:
    """The learner breakdown as a markdown list (headings when there are several words)."""
    many = len(breakdowns) > 1
    blocks: list[str] = []
    for wb in breakdowns:
        if not wb.steps:
            continue
        lines = [f"#### {wb.word}"] if many else []
        for s in wb.steps:
            suffix = " *(contrast)*" if s.contrast else ""
            lines.append(f"- {s.candidate.form} = {s.meaning}{suffix}")
        blocks.append("\n".join(lines))
    if many and sentence_meaning:
        blocks.append(f"**Sentence:** {sentence_meaning}")
    return "\n\n".join(blocks)
