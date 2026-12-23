"""Khalkha Mongolian specifics for the endings builder."""
from __future__ import annotations

import re

COOP = "<coop>"
INTENS = "<intens>"
PASS = "<pass>"
_COOP_SUFFIX = re.compile(r"цг[аэоө]{2}")
# Suffixes that make a verb stem of a verb stem, shown as a stem of their own before the ending
_STEM_SUFFIXES = {PASS: re.compile(r"[аэоөи]?гд"), COOP: _COOP_SUFFIX, INTENS: re.compile(r"чих")}


def coop_stem(lemma: str, form: str, suffix: re.Pattern = _COOP_SUFFIX) -> str | None:
    """The cooperative (or intensive) stem inside ``form``: бай, байцгаана → байцгаа;
    бос, босчихов → босчих."""
    if form.lower().startswith(lemma.lower()):
        m = suffix.match(form, len(lemma))
        if m:
            return form[: m.end()]
    m = re.match(r".*?" + suffix.pattern, form)   # a stem that changed before the suffix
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


INF = "<inf>"     # not an Apertium tag: marks the infinitive step of a negative (мэдэх in мэдэхгүй)


DEF_PAST = "<past_def>"   # not an Apertium tag: the definite past -в, Apertium's <past><frm>


def adjust(steps: list) -> list:
    return _independent_genitive(_negative_on_infinitive(_definite_past(_coop_first(steps))))


def _definite_past(steps: list) -> list:
    """The definite past -в is one ending on the stem: ав- → авав (/ав +ав/), not built on авсан.

    Apertium tags it <past><frm>, so the past (-сан) is added first and -в looks like a change of
    it: /ав +сан ±ав/. The -сан step is taken out and the -в step takes its tags.
    """
    from .build import Step

    last = steps[-1] if steps else None
    if (len(steps) < 3 or not last.analysis.endswith("<past><frm>")
            or not steps[-2].analysis.endswith("<past>")):
        return steps
    tags = [DEF_PAST if t == "<past>" else t for t in steps[-2].tags_added + last.tags_added if t != "<frm>"]
    return steps[:-2] + [Step(last.form, last.analysis, tags, status=last.status, note=last.note)]


DER_LA = "<der_la>"   # not an Apertium tag: the verb-forming -лА of a stem such as нэрлэ-
_LA = re.compile(r"(?<=[^аэоөуүиыяеёю])л[аэоө]$")


DER_LT = "<der_lt>"   # not an Apertium tag: the noun-forming -лт of a noun such as хангалт
PRIV = "<priv>"       # not an Apertium tag: -гүй "without" of an adjective such as хангалтгүй
_VOWELS = "аэоөуүиыяеёю"


def _reading(fst, root: str, tags: tuple[str, ...]) -> str | None:
    """The analyser's reading of ``root`` as itself, the first of ``tags`` (in order) it ends in."""
    readings = [a for a, _ in fst.analyse(root) if a.split("<", 1)[0] == root]
    return next((a for tag in tags for a in readings if a.endswith(tag)), None)


def _verb_of_lt(fst, noun: str):
    """The verb stem of a noun in -лт: хангалт → ханга-, шидэлт → шид- (the linking vowel goes
    with the suffix: /шид +элт/). Returns (stem, analysis) or None."""
    if not noun.endswith("лт"):
        return None
    roots = [noun[:-2]]
    if len(noun) > 4 and noun[-3] in _VOWELS and noun[-4] not in _VOWELS:
        roots.append(noun[:-3])
    for root in roots:
        if len(root) < 2:
            continue
        reading = _reading(fst, root, ("<imp><infm>",))
        if reading and "<v>" in reading:
            head = "".join(re.findall(r"<(?:v|iv|tv)>", reading))
            return root, root + head
    return None


def _suffix_derivations(steps: list, fst) -> list:
    """Nouns in -лт and adjectives in -гүй start from their root:
    ханга- → хангалт (+лт) → хангалтгүй (+гүй); ашигла- → ашиглалт; дур → дургүй.

    The dictionary lists such words whole (хангалтгүй<adj>). The root goes in front when the
    analyser reads it: a noun, adjective or adverb before -гүй, a verb before -лт. A root in -лт
    that the dictionary lacks (хангалт) is put in as a step of its own, marked unverified, when its
    verb is known. Nouns such as бүсгүй "girl" are not touched: only adjectives and adverbs.
    """
    from .build import Step

    first = steps[0] if steps else None
    if first is None or first.kind != "word":
        return steps
    form, head = first.form, first.analysis
    if head.startswith(form) and re.match(r"<(adj|adv)>", head[len(form):]) and form.endswith("гүй") \
            and len(form) > 4:
        root = form[:-3]
        reading = _reading(fst, root, ("<n><nom>", "<adj>", "<adv>"))
        if reading:
            before = [Step(root, reading, [], status="lemma")]
        elif (verb := _verb_of_lt(fst, root)) is not None:
            before = [Step(verb[0] + "-", verb[1], [], kind="stem", status="lemma"),
                      Step(root, root + "<n><nom>", [DER_LT], status="unverified",
                           note=f"{root} is not in the dictionary; built from {verb[0]}- with -лт")]
        else:
            return steps
        return before + [Step(form, first.analysis, [PRIV] + first.tags_added, status=first.status,
                              note=first.note)] + steps[1:]
    if head.startswith(form) and head[len(form):].startswith("<n>") and form.endswith("лт"):
        verb = _verb_of_lt(fst, form)
        if verb is not None:
            return [Step(verb[0] + "-", verb[1], [], kind="stem", status="lemma"),
                    Step(form, first.analysis, [DER_LT] + first.tags_added, status=first.status,
                         note=first.note)] + steps[1:]
    return steps


def derive(steps: list, fst) -> list:
    """A verb made from a noun or adjective with -лА starts from that word: нэр → нэрлэ- → нэрлэдэг.

    Apertium lists such verbs as stems of their own (нэрлэ<v><tv>), so the root, the stem without
    -лА, is put in front when the analyser reads it as a noun or an adjective (нэр, хэрэг, ажил).
    A verb in -л whose vowel opens a cluster (тусал-, туслах) is read the same way: тус → тусал-,
    /тус +л/. Before that, nouns in -лт and adjectives in -гүй get their root (see _suffix_derivations), so
    ашиглалт builds up as ашиг → ашигла- → ашиглалт.
    """
    from .build import Step

    steps = _suffix_derivations(steps, fst)
    first = steps[0] if steps else None
    if first is None or first.kind != "stem" or "<v>" not in first.analysis:
        return steps
    stem = first.form.rstrip("-")
    notation = ""
    if _LA.search(stem) and len(stem) >= 4:
        root = stem[:-2]
    elif _fleeting_l(stem, first.analysis, fst):
        root, notation = stem[:-2], "+л"   # тусал-: the vowel before л opens a cluster (туслах)
    else:
        return steps
    reading = _reading(fst, root, ("<n><nom>", "<adj>"))
    if reading is None:
        return steps
    stem_step = Step(first.form, first.analysis, [DER_LA], kind="stem", status=first.status,
                     notation=notation)
    return [Step(root, reading, [], status="lemma")] + [stem_step] + steps[1:]


_FLEETING_L = re.compile(r"(?<=[^аэоөуүиыяеёю])[аэоө]л$")


def _fleeting_l(stem: str, analysis: str, fst) -> bool:
    """A verb in -л whose vowel before л comes only before a consonant: тусал- (тусална, тусалж)
    but туслах. Such a verb is a word plus -л(А): тус → тусал-, shown /тус +л/."""
    if not _FLEETING_L.search(stem) or len(stem) < 5:
        return False
    head = analysis.split("<", 1)[1] if "<" in analysis else ""
    infinitive = fst.generate(f"{stem}<{head}<ger><nom>")
    return any(f.startswith(stem[:-2] + "л") for f in infinitive)


def _is_pronoun_genitive(step) -> bool:
    return "<prn><pers>" in step.analysis and step.analysis.endswith("<gen>")


def _independent_genitive(steps: list) -> list:
    """A pronoun's -х form is its genitive plus -х: чи → чиний → чинийх (/чиний +х/).

    Apertium generates it in one piece (чи<prn><pers><p2><sg><px>), so the genitive, the same
    form without -х, is put in as a step of its own.
    """
    from .build import Step

    last = steps[-1] if steps else None
    if (len(steps) < 2 or "<prn>" not in last.analysis or not last.analysis.endswith("<px>")
            or not last.form.lower().endswith("х")):
        return steps
    genitive = last.form[:-1]
    if genitive.lower() == steps[-2].form.rstrip("-").lower():
        return steps
    analysis = last.analysis[: -len("<px>")] + "<gen>"
    gen_tags = [t for t in last.tags_added if t != "<px>"] + ["<gen>"]
    return steps[:-1] + [Step(genitive, analysis, gen_tags, status=last.status),
                         Step(last.form, last.analysis, ["<px>"], status=last.status, note=last.note)]


def summary(steps: list) -> str:
    """The learner line. A personal pronoun's genitive is irregular (би → миний), so a form built
    on it starts from it: /чиний +х/ → чинийх, not /чи +ний +х/."""
    from .build import notation

    i = next((k for k, s in enumerate(steps[:-1]) if _is_pronoun_genitive(s)), None)
    if i is None:
        return notation(steps)
    parts = [steps[i].form] + [s.notation for s in steps[i + 1:] if s.notation]
    return f"/{' '.join(parts)}/ → {steps[-1].form}"


def _negative_on_infinitive(steps: list) -> list:
    """The negative present-future is the infinitive plus -гүй: мэд- → мэдэх (+эх) → мэдэхгүй (+гүй).

    Apertium generates it in one piece (мэд<v><tv><aor><neg>), so the infinitive, the same form
    without -гүй, is put in as a step of its own (analysis мэд<v><tv><ger><nom>).
    """
    from .build import Step

    last = steps[-1] if steps else None
    if (len(steps) < 2 or not last.analysis.endswith("<aor><neg>")
            or not last.form.lower().endswith("гүй") or "<neg>" not in last.tags_added):
        return steps
    infinitive = last.form[: -len("гүй")]
    if infinitive.lower() == steps[-2].form.rstrip("-").lower():
        return steps
    analysis = last.analysis[: -len("<aor><neg>")] + "<ger><nom>"
    inf_tags = [INF if t == "<aor>" else t for t in last.tags_added if t != "<neg>"] or [INF]
    return steps[:-1] + [Step(infinitive, analysis, inf_tags, status=last.status),
                         Step(last.form, last.analysis, ["<neg>"], status=last.status, note=last.note)]


def _coop_first(steps: list) -> list:
    """Verbs: the passive -гд-, the cooperative -цгаа- and the intensive -чих- come before the
    tense ending.

    The finite ending is an anchor, so it is added first (бай- → байна → байцгаана), which
    would read /бай +на ±цгаана/. The cooperative stem is shown instead:
    бай- → байцгаа- (+цгаа) → байцгаана (+на); likewise бос- → босчих- (+чих) → босчихов (+ов)
    and хаа- → хаагд- (+гд) → хаагдсан (+сан).
    """
    from .build import Step   # build imports profiles, which imports this module

    i, tag = next(((k, t) for k, s in enumerate(steps) for t in _STEM_SUFFIXES if t in s.tags_added),
                  (None, None))
    if not i:
        return steps
    step = steps[i]
    lemma = step.analysis.split("<", 1)[0]
    stem = coop_stem(lemma, step.form, _STEM_SUFFIXES[tag])
    if not stem or stem.lower() == step.form.lower():
        return steps
    head = "".join(re.findall(r"<(?:v|iv|tv)>", step.analysis))
    coop = Step(stem + "-", lemma + head + tag, [tag], kind="stem", status="lemma")
    rest = [t for t in step.tags_added if t != tag]
    prev = steps[i - 1]
    if prev.kind == "word" and i > 1:     # the anchor's own form (байна): built on the new stem instead
        rest = prev.tags_added + rest
        before = steps[: i - 1]
    else:
        before = steps[:i]
    return before + [coop, Step(step.form, step.analysis, rest, status=step.status, note=step.note)] + steps[i + 1:]
