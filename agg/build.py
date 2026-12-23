"""Build a word up one ending at a time.

An Apertium analysis such as ``ház<n><pl><ine>`` is split into its
lemma, head tags (part of speech) and ending tags. Starting from the base form
(every slot at its default: ``ház<n><sg><nom>`` → *ház*), the word's own
endings are switched on one at a time in written order, and each intermediate
analysis is regenerated::

    ház          (base)
    házak        + -ak     plural
    házakban     + -ban    inessive: in

A tag whose intermediate form does not generate (or adds nothing visible) is
merged into the next step, and a language may merge endings that form one unit
(Hungarian plural + possessor: ház → házaim, /ház +aim/).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .profiles import Language, Slot

_UNIT_SPLIT = re.compile(r"\+(?=[^<>+]*<)")
_TAG = re.compile(r"<[^<>]+>")


class Morphology(Protocol):
    def analyse(self, word: str) -> list[tuple[str, float]]: ...
    def generate(self, analysis: str) -> list[str]: ...


@dataclass
class Parsed:
    lemma: str
    head: list[str]            # "<n>", "<vblex>", "<iv>" …
    tags: list[str]            # ending tags after the head, in analysis order
    joined: list[str]          # further lexical units: "ში<post>"

    @property
    def pos(self) -> str:
        return self.head[0].strip("<>") if self.head else ""


@dataclass
class Step:
    form: str
    analysis: str
    tags_added: list[str] = field(default_factory=list)
    ending: str = ""
    gloss: str = ""
    note: str = ""
    kind: str = "word"             # "stem" | "word"
    status: str = "generated"      # "generated" | "verified" | "corrected" | "unverified"
    notation: str = ""             # the ending in learner notation: "+ak", "-im", "±val"
    translation: str | None = None
    citation: str | None = None    # a full word standing for a bare stem (ateqar- → ateqarpoq)


def parse(analysis: str, lang: Language) -> Parsed:
    units = _UNIT_SPLIT.split(analysis)
    first = units[0]
    cut = first.find("<")
    lemma = first if cut < 0 else first[:cut]
    tags = _TAG.findall(first)
    n_head = 0
    while n_head < len(tags) and tags[n_head].strip("<>") in lang.head_tags:
        n_head += 1
    return Parsed(lemma, tags[:n_head], tags[n_head:], units[1:])


def _slot_for(tag: str, slots: list[Slot]) -> Slot:
    name = tag.strip("<>")
    for s in slots:
        if name in s.tags:
            return s
    return Slot(name, frozenset({name}))


@dataclass
class _Ending:
    index: int          # position in Parsed.tags, or len(tags) + j for joined unit j
    tag: str            # "<pl>" or "ში<post>"
    rank: float


def _endings(p: Parsed, lang: Language) -> tuple[list[_Ending], list[int]]:
    """Endings to add (in written order) and the indexes of anchor tags."""
    slots = lang.slots_for(p.pos)
    order = lang.surface.get(p.pos, [s.name for s in slots])
    out: list[_Ending] = []
    anchors: list[int] = []
    last_rank = -1.0
    for i, t in enumerate(p.tags):
        s = _slot_for(t, slots)
        rank = float(order.index(s.name)) if s.name in order else last_rank + 0.5
        last_rank = rank
        if s.anchor:
            anchors.append(i)
        elif t.strip("<>") != s.default:
            out.append(_Ending(i, t, rank))
    out.sort(key=lambda e: e.rank)
    n = len(p.tags)
    out += [_Ending(n + j, u, 1e6 + j) for j, u in enumerate(p.joined)]
    return out, anchors


def _analysis(p: Parsed, lang: Language, active: set[int], anchors_on: bool) -> str:
    slots = lang.slots_for(p.pos)
    tags: list[str] = list(p.head)
    for i, t in enumerate(p.tags):
        s = _slot_for(t, slots)
        name = t.strip("<>")
        if s.anchor:
            if anchors_on:
                tags.append(t)
        elif i in active or name == s.default:
            tags.append(t)
        elif s.default:
            tags.append(f"<{s.default}>")
    n = len(p.tags)
    joined = [u for j, u in enumerate(p.joined) if n + j in active]
    return p.lemma + "".join(tags) + "".join("+" + u for u in joined)


def _common_prefix(a: str, b: str) -> int:
    k = 0
    while k < min(len(a), len(b)) and a[k].lower() == b[k].lower():
        k += 1
    return k


def _common_suffix(a: str, b: str) -> int:
    k = 0
    while k < min(len(a), len(b)) and a[-1 - k].lower() == b[-1 - k].lower():
        k += 1
    return k


def affix(prev: str, cur: str) -> tuple[str, str] | None:
    """A prefix, infix or circumfix added from ``prev`` to ``cur``, as (ending, notation).

    ``ვ-`` before the word (წერ → ვწერ), ``-ვ-`` inside it, after a preverb (დაწერ → დავწერ),
    ``ვ- … -თ`` around it, ``-გ- → -მ-`` a replaced marker inside it (გაგიკეთებია → გამიკეთებია),
    ``-გ- → ∅`` a dropped one (გაგეკეთებინოს → გაეკეთებინოს), possibly with a suffix added
    (``-გ- → ∅ … -თ``). None when ``cur`` simply extends ``prev`` or nothing of ``prev`` is kept whole.
    """
    p, c = prev.lower(), cur.lower()
    if not prev or c.startswith(p):
        return None
    k = _common_prefix(prev, cur)
    lead = "-" if k else ""
    rest_p, rest_c = prev[k:], cur[k:]
    i = rest_c.lower().find(rest_p.lower()) if rest_p else -1
    if i > 0:
        before, after = rest_c[:i], rest_c[i + len(rest_p):]
        tail = f" … -{after}" if after else ""
        return f"{lead}{before}-{tail}", f"{before}-" + (f"…-{after}" if after else "")
    if not k:
        return None
    for t in range(min(4, len(rest_c))):           # also with a suffix added: გაგეკეთებინა → გაეკეთებინათ
        body, after = rest_c[: len(rest_c) - t], rest_c[len(rest_c) - t:]
        j = _common_suffix(rest_p, body)
        old, new = rest_p[: len(rest_p) - j], body[: len(body) - j]
        if j >= 2 and old:
            e, n = (f"-{old}- → -{new}-", f"±{new}-") if new else (f"-{old}- → ∅", "±∅")
            return (f"{e} … -{after}", f"{n}…-{after}") if after else (e, n)
    return None


def ending(prev: str, cur: str, strip: str = "", prefixes: bool = False) -> tuple[str, bool]:
    """Written ending added from ``prev`` to ``cur``; also whether ``strip`` was dropped.

    ``-ак`` when ``cur`` extends ``prev``, otherwise a replacement ``-k → -im``.
    ``strip`` is a default ending (Georgian nominative -ი) that the new ending replaces.
    With ``prefixes`` (Georgian verbs) a prefix or infix is shown as such: ``ვ-``, ``-ვ-``.
    """
    if prefixes and (a := affix(prev, cur)):
        return a[0], False
    stripped = False
    if strip and prev.lower().endswith(strip) and not cur.lower().startswith(prev.lower()):
        prev = prev[: -len(strip)]
        stripped = True
    if cur.lower().startswith(prev.lower()):
        return "-" + cur[len(prev):], stripped
    if len(cur) > len(prev) and cur.lower().endswith(prev.lower()):    # a prefix: hoz → elhoz
        return cur[: len(cur) - len(prev)] + "-", stripped
    k = _common_prefix(prev, cur)
    return f"-{prev[k:]} → -{cur[k:]}", stripped


def notation_ending(prev: str, cur: str, lang: Language, added: list[str], strip: str = "",
                    prefixes: bool = False) -> str:
    """The ending in learner notation, after the Greenlandic convention.

    ``+E`` the ending is simply added (also after a changed stem: /kéz +ek/ → kezek);
    ``-E`` it eats the stem's last consonant (or a default ending such as Georgian -ი);
    ``±E`` the ending itself changes (assimilation). Languages may show the original
    ending (``±val``). With ``prefixes`` (Georgian verbs) a prefix is shown as ``ვ-``.
    """
    if lang.underlying:
        n = lang.underlying(prev, cur, added)
        if n:
            return n
    if prefixes and (a := affix(prev, cur)):
        return a[1]
    p, c = prev.lower(), cur.lower()
    if c.startswith(p):
        return "+" + cur[len(prev):]
    if p and len(c) > len(p) and c.endswith(p):          # a prefix, shown before the base: /el+ hoz/
        return cur[: len(cur) - len(prev)] + "+"
    alt = lang.alternant(prev, cur) if lang.alternant else None
    if alt:                       # the ending is added as is; only the stem changed (kéz → kez+ek)
        return "+" + cur[len(alt):]
    cut = len(strip) if strip and p.endswith(strip) else (1 if p and p[-1] not in lang.vowels else 0)
    if cut and c.startswith(p[:-cut]):
        return "-" + cur[len(prev) - cut:]
    return "±" + cur[_common_prefix(prev, cur):]


def notation(steps: list[Step]) -> str:
    """``/ház +aim +ban/ → házaimban``: the base form, its endings, the word.

    A prefix (notation ``el+``) goes before the base: /el+ hoz +hat +om/ → elhozhatom.
    """
    if not steps:
        return ""
    rest = [s.notation for s in steps[1:] if s.notation]
    lead = [n for n in rest if n.endswith("+") and len(n) > 1]
    parts = lead + [steps[0].form.rstrip("-")] + [n for n in rest if n not in lead]
    return f"/{' '.join(parts)}/ → {steps[-1].form}"


def tag_gloss(tag: str, lang: Language) -> str:
    if not tag.startswith("<"):                       # joined unit, e.g. ში<post>, уу<qst>
        word = tag.split("<", 1)[0]
        if "<qst>" in tag:
            return f"question particle {word}"
        g = lang.postposition_glosses.get(word, "")
        return f"postposition -{word}" + (f": {g}" if g else "")
    return lang.gloss(tag) or tag.strip("<>")


def _default_choose(forms: list[str], prev: str, added: list[str]) -> tuple[str, str]:
    return forms[0], "generated"


def _base_from_candidates(p: Parsed, lang: Language, fst: Morphology) -> tuple[str, str] | None:
    """A base form for a lemma that does not generate one (kez → kéz), confirmed by the analyser."""
    if not lang.base_candidates:
        return None
    if any(parse(a, lang).head == p.head for a, _ in fst.analyse(p.lemma)):
        return None            # the lemma is a word itself (befejez, not *befejéz): keep its stem
    for cand in lang.base_candidates(p.lemma):
        for a, _ in fst.analyse(cand):
            pc = parse(a, lang)
            if pc.head == p.head and not pc.joined and not _endings(pc, lang)[0] and cand in fst.generate(a):
                return cand, a
    return None


def build_up(analysis: str, lang: Language, fst: Morphology, word: str | None = None,
             check: Callable[[str], bool] | None = None) -> list[Step]:
    """Steps from the base form to the full word, one ending (or a few merged) at a time.

    ``check`` is an optional spell checker; languages with a ``choose`` hook
    (Hungarian) use it to pick among the generator's forms. A language with its own
    ``build`` hook (Greenlandic) builds the steps itself.
    """
    if lang.build:
        return lang.build(analysis, fst, word)
    p = parse(analysis, lang)
    if lang.choose:
        def choose(forms, prev, added):
            return lang.choose(forms, prev, added, check)
    else:
        choose = _default_choose
    endings, anchors = _endings(p, lang)
    steps: list[Step] = []

    def pick(forms: list[str], prev: str, added: list[str], final: bool) -> tuple[str, str]:
        form, status = choose(forms, prev, added)
        if final and word and form.lower() != word.lower():
            # keep the input word when it is among the forms and passes the language's check
            same = [f for f in forms if f.lower() == word.lower()]
            if same:
                f2, s2 = choose(same, prev, added)
                if f2 == same[0] and s2 in ("generated", "verified"):
                    return f2, s2
        return form, status

    # base form: every slot at its default (a bare stem when that does not generate)
    base_analysis = _analysis(p, lang, set(), anchors_on=False)
    base_forms = fst.generate(base_analysis)
    if base_forms:
        form, status = pick(base_forms, "", [], final=not endings and not anchors)
        steps.append(Step(form, base_analysis, status=status))
    elif (found := _base_from_candidates(p, lang, fst)) is not None:
        form, a = found
        status = pick([form], "", [], final=not endings and not anchors)[1]
        steps.append(Step(form, a, status=status,
                          note=f"the dictionary files this word under {p.lemma}; its base form is {form}"))
    else:
        stem = p.lemma + ("-" if p.pos in lang.verbal else "")
        steps.append(Step(stem, p.lemma + "".join(p.head), kind="stem", status="lemma"))

    # anchors (a finite verb ending) come in with the first word; if that does not
    # generate on its own they join the first ending that does
    pending: list[str] = []
    if anchors:
        anchor_tags = [p.tags[i] for i in anchors]
        a = _analysis(p, lang, set(), anchors_on=True)
        forms = fst.generate(a)
        form, status = pick(forms, steps[-1].form, anchor_tags, final=not endings) if forms else ("", "")
        if form and form.lower() != steps[-1].form.lower():
            steps.append(Step(form, a, anchor_tags, status=status))
        else:
            pending = anchor_tags

    active: set[int] = set()
    for k, e in enumerate(endings):
        active.add(e.index)
        pending.append(e.tag)
        a = _analysis(p, lang, active, anchors_on=True)
        forms = fst.generate(a)
        if not forms:
            continue
        final = k == len(endings) - 1
        form, status = pick(forms, steps[-1].form, pending, final)
        if form.lower() == steps[-1].form.lower():
            if final and len(steps) > 1:      # a last tag with no visible ending
                steps[-1].tags_added += pending
                steps[-1].analysis = a
                pending = []
            continue
        steps.append(Step(form, a, pending, status=status))
        pending = []
    if pending and len(steps) > 1:
        steps[-1].tags_added += pending

    if lang.adjust:
        steps = lang.adjust(steps)
    if lang.derive:
        steps = lang.derive(steps, fst)

    # endings, glosses, notes
    prefixes = lang.prefixes and p.pos in lang.verbal
    for i, s in enumerate(steps):
        if i == 0:
            if s.kind == "word":
                for tag, e in lang.default_endings.items():
                    if f"<{tag}>" in s.analysis and e and s.form.lower().endswith(e):
                        s.note = f"stem {s.form[: -len(e)]}- + {tag} -{e}"
            continue
        prev = steps[i - 1]
        strip = next((e for tag, e in lang.default_endings.items() if f"<{tag}>" in prev.analysis), "")
        before, cur = prev.form.rstrip("-"), s.form.rstrip("-")
        s.ending, stripped = ending(before, cur, strip, prefixes)
        alt = lang.alternant(before, cur) if lang.alternant else None
        if alt:
            s.ending = "-" + cur[len(alt):]
        s.notation = s.notation or notation_ending(before, cur, lang, s.tags_added, strip, prefixes)
        s.gloss = "; ".join(tag_gloss(t, lang) for t in s.tags_added)
        notes = [s.note] if s.note else []
        if stripped:
            notes.append(f"replaces the default ending -{strip}")
        if lang.explain:
            n = lang.explain(before, cur, s.tags_added, base=i == 1)
            if n:
                notes.append(n)
        s.note = "; ".join(notes)
    last = steps[-1]
    if word and len(steps) > 1 and last.form.lower() != word.lower():
        extra = (f"you entered {word}, which the spell checker rejects"
                 if last.status in ("verified", "corrected")
                 else f"you entered {word}; the generator gives {last.form} for this analysis")
        last.note = f"{last.note}; {extra}" if last.note else extra
    return steps


def contrast(analysis: str, lang: Language, fst: Morphology) -> tuple[str, list[Step]] | None:
    """The opposite form for comparison (positive ↔ negative), built up like the word.

    The language's hook gives one analysis or candidates; the first that generates is used.
    """
    found = lang.contrast(analysis) if lang.contrast else None
    if not found:
        return None
    label, others = found
    for other in [others] if isinstance(others, str) else others:
        if fst.generate(other):
            return label, build_up(other, lang, fst)
    return None


def supported(analysis: str, lang: Language) -> bool:
    if lang.build or lang.pos_supported is None:
        return True
    return parse(analysis, lang).pos in lang.pos_supported
