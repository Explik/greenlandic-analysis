"""Greenlandic for the endings builder.

Greenlandic does not fit the slot model of the Apertium languages: a word is a
chain of derivational affixes followed by one inflectional ending and clitics.
The steps come from the Greenlandic breakdown (``kal.breakdown``), and each
step's ending is identified in learner notation by ``kal.underlying``::

    ateq                (root)
    ateqar-     -QAR    have
    ateqarpoq   {+vuq}  indicative, 3rd person singular

``{…}`` marks an ending whose shape depends on the stem it is added to.
"""
from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from kal import tags as T
from kal import underlying as U
from kal.breakdown import Stage, breakdown, describe

if TYPE_CHECKING:
    from .build import Morphology, Step


def _key(m: U.Morph) -> tuple[str, str, str]:
    return m.kind, m.tags, m.label


def _new_morphs(prev: list[U.Morph], cur: list[U.Morph]) -> list[U.Morph]:
    """Morphs of ``cur`` not in ``prev``, in written order.

    Not a simple slice: a derivational affix goes in before the ending
    (ilinniartippassi → ilinniartissavassi adds -SSA before {+vassi}).
    """
    left = Counter(_key(m) for m in prev)
    out = []
    for m in cur:
        k = _key(m)
        if left[k]:
            left[k] -= 1
        else:
            out.append(m)
    return out


def _label(morphs: list[U.Morph]) -> str:
    return " ".join(m.label for m in morphs if m.label and m.kind != "root")


def _root_step(stage: Stage, fst: Morphology) -> Step | None:
    """A step for the bare root when the first stage already adds an affix (ateq before ateqar-)."""
    from .build import Step
    toks = stage.analysis.split("+")
    cut = next((i for i, t in enumerate(toks) if i > 0 and (t in T.POS or (t.isupper() and "/" not in t))),
               len(toks))
    head = toks[:cut]                      # root plus its Gram/ and Sem/ tags
    if not any(t.isupper() and "/" not in t and t not in T.POS for t in toks[cut:]):
        return None                        # nothing but inflection: the stage itself starts from the root
    root = head[0]
    for infl, kind in (("+N+Abs+Sg", "word"), ("+V+Ind+3Sg", "stem")):
        forms = fst.generate("+".join(head) + infl)
        if forms:
            if kind == "word":
                return Step(forms[0], "+".join(head) + infl, kind="stem", status="lemma")
            return Step(root + "-", "+".join(head), kind="stem", status="lemma", citation=forms[0],
                        note=f"stem, as in {forms[0]}")
    return Step(root + "-", "+".join(head), kind="stem", status="lemma")


def build(analysis: str, fst: Morphology, word: str | None = None) -> list[Step]:
    """Steps from the root to the full word, with each ending in learner notation."""
    from .build import Step, ending

    stages = breakdown(analysis, fst, word=word)
    steps: list[Step] = []
    prev_morphs: list[U.Morph] = []
    covered: set[str] = set()              # tokens the root step already shows
    if stages and (root := _root_step(stages[0], fst)) is not None:
        if root.form.rstrip("-").lower() != stages[0].surface.rstrip("-").lower():
            if word and word[:1].isupper():          # match the word's case, as kal.breakdown does
                root.form = root.form[:1].upper() + root.form[1:]
            steps.append(root)
            u = U.underlying(root.analysis, root.form, stem=root.form.endswith("-"))
            prev_morphs = [m for m in (u.morphs if u else []) if m.kind == "root"]
            covered = set(root.analysis.split("+")) - set(T.POS) - set(T.CASES) - set(T.NUMBERS)

    for i, s in enumerate(stages):
        u = U.underlying(s.analysis, s.surface, stem=s.kind == "stem")
        morphs = u.morphs if u else []
        added = _new_morphs(prev_morphs, morphs)
        if steps:
            prev_form = steps[-1].form.rstrip("-")
            end = ending(prev_form, s.surface.rstrip("-"))[0]
            if s.surface.endswith("-"):
                end += "-"
        else:
            end = ""
        status = "lemma" if not steps and s.kind == "stem" else (
            "generated" if u is None else "verified" if u.verified else "unverified")
        note = f"stem, as in {s.citation}" if s.kind == "stem" and s.citation else (
            "clitic" if s.kind == "clitic" else "")
        steps.append(Step(
            form=s.surface,
            analysis=s.analysis,
            tags_added=list(s.added),
            ending=end,
            gloss=describe([t for t in s.added if t not in covered] if i == 0 else s.added),
            note=note,
            kind="stem" if s.kind == "stem" else "word",
            status=status,
            notation=_label(added) if steps else "",
            citation=s.citation,
        ))
        prev_morphs = morphs
    return steps


def summary(steps: list[Step]) -> str:
    """``/ilinniar +TIP -SSA {+vassi} +LU/ → ilinniartissavassilu``: the word's morphemes in written order.

    Taken from the whole word's identification rather than from the steps, since a step may
    add a derivational affix before an ending shown earlier (-SSA before {+vassi}).
    """
    from .build import notation
    if not steps:
        return ""
    last = steps[-1]
    u = U.underlying(last.analysis, last.form, stem=last.form.endswith("-"))
    if u is None:
        return notation(steps)
    root = "".join(m.label for m in u.morphs if m.kind == "root") or steps[0].form.rstrip("-")
    rest = _label(u.morphs)
    return f"/{root} {rest}/ → {last.form}" if rest else f"/{root}/ → {last.form}"
