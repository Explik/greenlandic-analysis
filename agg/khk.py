"""Khalkha Mongolian specifics for the endings builder."""
from __future__ import annotations

import re

COOP = "<coop>"
_COOP_SUFFIX = re.compile(r"цг[аэоө]{2}")


def coop_stem(lemma: str, form: str) -> str | None:
    """The cooperative stem inside ``form``: бай, байцгаана → байцгаа."""
    if form.lower().startswith(lemma.lower()):
        m = _COOP_SUFFIX.match(form, len(lemma))
        if m:
            return form[: m.end()]
    m = re.match(r".*?" + _COOP_SUFFIX.pattern, form)   # a stem that changed before the suffix
    return m.group(0) if m else None


# Tenses with a negative form, and the participles that share their positive form
# (явсан is past or perfective participle; its negative is the past яваагүй).
_NEG_OF = {"<past>": "<past>", "<aor>": "<aor>", "<ger_prf><nom>": "<past>", "<ger><nom>": "<aor>"}


def contrast(analysis: str) -> tuple[str, str] | None:
    """The same verb with the opposite polarity: яв<v><iv><past><neg> ↔ яв<v><iv><past>.

    Returns (label, analysis) or None when the form has no negative counterpart
    (Apertium has negatives only for the past and the present-future).
    """
    if "+" in analysis or "<v>" not in analysis:
        return None
    if analysis.endswith("<neg>"):
        return "Positive", analysis[: -len("<neg>")]
    for tag, neg in _NEG_OF.items():
        if analysis.endswith(tag):
            return "Negative", analysis[: -len(tag)] + neg + "<neg>"
    return None


def adjust(steps: list) -> list:
    """Verbs: the cooperative -цгаа- comes before the tense ending.

    The finite ending is an anchor, so it is added first (бай- → байна → байцгаана), which
    would read /бай +на ±цгаана/. The cooperative stem is shown instead:
    бай- → байцгаа- (+цгаа) → байцгаана (+на).
    """
    from .build import Step   # build imports profiles, which imports this module

    i = next((k for k, s in enumerate(steps) if COOP in s.tags_added), None)
    if not i:
        return steps
    step = steps[i]
    lemma = step.analysis.split("<", 1)[0]
    stem = coop_stem(lemma, step.form)
    if not stem or stem.lower() == step.form.lower():
        return steps
    head = "".join(re.findall(r"<(?:v|iv|tv)>", step.analysis))
    coop = Step(stem + "-", lemma + head + COOP, [COOP], kind="stem", status="lemma")
    rest = [t for t in step.tags_added if t != COOP]
    prev = steps[i - 1]
    if prev.kind == "word" and i > 1:     # the anchor's own form (байна): built on the new stem instead
        rest = prev.tags_added + rest
        before = steps[: i - 1]
    else:
        before = steps[:i]
    return before + [coop, Step(step.form, step.analysis, rest, status=step.status, note=step.note)] + steps[i + 1:]
