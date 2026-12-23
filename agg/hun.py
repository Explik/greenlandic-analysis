"""Hungarian: explain assimilation and harmony, and pick verified forms.

Apertium's Hungarian dictionary stores assimilation inside its paradigms, and
many nouns use a paradigm written for another final consonant, so the
generator can return a wrong form next to the right one (``botkal`` and
``bottal``). :func:`choose` prefers forms the Hungarian Hunspell dictionary
accepts and, for the instrumental and translative, the form the
v-assimilation rule predicts.
"""
from __future__ import annotations

from typing import Callable

BACK = set("aáoóuú")
FRONT_ROUNDED = set("öőüű")
NEUTRAL = set("eéií")
VOWELS = BACK | FRONT_ROUNDED | NEUTRAL
DIGRAPHS = ("dzs", "cs", "dz", "gy", "ly", "ny", "sz", "ty", "zs")
LENGTHEN = {"a": "á", "e": "é"}

# ending families: tag -> variants (back, front[, front rounded])
FAMILIES = {
    "ine": ("ban", "ben"), "ela": ("ból", "ből"), "ill": ("ba", "be"), "ade": ("nál", "nél"),
    "abl": ("tól", "től"), "all": ("hoz", "hez", "höz"), "sub": ("ra", "re"), "del": ("ról", "ről"),
    "dat": ("nak", "nek"), "ins": ("val", "vel"), "tra": ("vá", "vé"),
}
# Lemmas apertium-hun files under the wrong paradigm, each with a donor that inflects as it should.
# kedd "Tuesday" is in a front-rounded one: it gives *keddöt*, reads keddig as instrumental and has
# no superessive. Inflected like tett "deed": keddet, kedden, keddel, keddek.
LIKE = {"kedd": "tett"}

# Preverbs (igekötők), written onto the verb: el + hoz → elhoz "bring away". Apertium lists only
# some prefixed verbs (elmegy, megír); the others are read as the preverb on the verb it has.
PREVERBS = {
    "el": "away, off", "meg": "completed action (perfective)", "fel": "up", "föl": "up",
    "le": "down", "ki": "out", "be": "in, into", "át": "across, over", "rá": "onto",
    "vissza": "back", "össze": "together", "szét": "apart", "haza": "home", "oda": "there",
    "ide": "here", "hozzá": "to it, in addition", "körül": "around", "végig": "all along, through",
    "keresztül": "across, through", "fölé": "above", "alá": "under", "elő": "forth, out",
    "hátra": "backwards", "előre": "forward", "tovább": "further, on", "abba": "stopping",
}
# Nouns that end like a compound but are not one (tan + ár is not tanár)
NOT_COMPOUND = {"szerelem", "vendég", "szakács"}
SHORT_TAILS = {"nő"}     # second words of two letters that do make compounds (barát + nő); others not
# Verbs that begin like a preverb on another verb but are not made that way (fel + ejt is not felejt)
NOT_PREVERB = {"felejt", "beszél", "felel", "kiabál", "kíván", "lehet", "rámol", "elemez"}

V_ENDINGS = {"ins": ("val", "vel"), "tra": ("vá", "vé")}


def harmony(word: str) -> str:
    """'back', 'front' or 'rounded' (front rounded) for choosing an ending variant."""
    vowels = [c for c in word.lower() if c in VOWELS]
    if not vowels:
        return "front"
    if any(v in BACK for v in vowels):
        last = vowels[-1]
        if last in BACK or last in NEUTRAL:
            return "back"
    return "rounded" if vowels[-1] in FRONT_ROUNDED else "front"


def final_consonant(word: str) -> str | None:
    """The word's final consonant letter (digraphs count as one), or None after a vowel."""
    w = word.lower()
    if not w or w[-1] in VOWELS:
        return None
    for d in DIGRAPHS:
        if w.endswith(d):
            return d
    return w[-1]


def doubled(cons: str) -> str:
    """Written long consonant: t → tt, sz → ssz, dzs → ddzs."""
    return cons[0] + cons


def ends_double(word: str) -> bool:
    """Already ends in a long consonant (toll, hossz)."""
    w = word.lower()
    for d in DIGRAPHS:
        if w.endswith(d[0] + d):
            return True
    return len(w) >= 2 and w[-1] == w[-2] and w[-1] not in VOWELS


def v_form(prev: str, tag: str) -> str | None:
    """The instrumental / translative of ``prev`` by the assimilation rule (bot → bottal)."""
    if tag not in V_ENDINGS or not prev:
        return None
    back, front = V_ENDINGS[tag]
    suffix = back if harmony(prev) == "back" else front
    cons = final_consonant(prev)
    if cons is None:
        last = prev[-1]
        return prev[:-1] + LENGTHEN.get(last, last) + suffix
    rest = suffix[1:]                                  # "al" / "el" / "á" / "é"
    if ends_double(prev):
        return prev + rest
    return prev[: -len(cons)] + doubled(cons) + rest


SHORTEN = {"á": "a", "é": "e", "í": "i", "ó": "o", "ő": "ö", "ú": "u", "ű": "ü"}


def lengthened(prev: str, cur: str) -> bool:
    """alma → almá…: final a/e lengthened before the ending."""
    p, c = prev.lower(), cur.lower()
    return (len(p) >= 1 and p[-1] in LENGTHEN and len(c) >= len(p)
            and c[: len(p) - 1] == p[:-1] and c[len(p) - 1] == LENGTHEN[p[-1]])


def shortened(prev: str, cur: str) -> bool:
    """kéz → kez…: one stem vowel shortened before the ending."""
    p, c = prev.lower(), cur.lower()
    if len(c) < len(p):
        return False
    diff = [i for i in range(len(p)) if c[i] != p[i]]
    return len(diff) == 1 and SHORTEN.get(p[diff[0]]) == c[diff[0]]


def _tags(added: list[str]) -> list[str]:
    return [t.strip("<>") for t in added if t.startswith("<")]


def choose(forms: list[str], prev: str, added: list[str],
           check: Callable[[str], bool] | None) -> tuple[str, str]:
    """Pick one of the generator's forms; returns (form, status)."""
    rule = next((v_form(prev, t) for t in _tags(added) if t in V_ENDINGS), None) if prev else None
    if check is None:
        if rule and rule in forms:
            return rule, "generated"
        return forms[0], "generated"
    if rule and rule in forms and check(rule):
        return rule, "verified"
    accepted = [f for f in forms if check(f)]
    if accepted:
        return accepted[0], "verified"
    if rule and check(rule):
        return rule, "corrected"
    return forms[0], "unverified"


def explain(prev: str, cur: str, added: list[str], base: bool = False) -> str:
    """Name the ending family and the sound rule that shaped this step.

    ``base``: ``prev`` is the base form, so a change before the ending is a stem change
    (later on it is one ending replacing another, which the ending column shows).
    """
    notes: list[str] = []
    assimilated = False
    tags = _tags(added)
    p, c = prev.lower(), cur.lower()
    is_lengthened = lengthened(prev, cur)
    for t in tags:
        if t in V_ENDINGS:
            back, front = V_ENDINGS[t]
            family = f"-{back}/-{front}"
            chosen = back if harmony(prev) == "back" else front
            cons = final_consonant(prev)
            if cons is None:
                notes.append(f"{family} after a vowel: -{chosen}")
            elif ends_double(prev):
                notes.append(f"{family}: v assimilates, but {prev} already ends in a long {cons}, "
                             f"so it is not written three times")
            elif c.startswith(p[: -len(cons)] + doubled(cons)):
                assimilated = True
                notes.append(f"{family}: v assimilates to the final {cons} (written {doubled(cons)})"
                             f"; {harmony(prev)} vowels → -{chosen}")
        elif t in J_MOODS:
            stem = j_stem(prev, cur)
            if stem:
                assimilated = True
                joined = stem[len(p) - 1:] if stem.lower().startswith(p[:-1]) else stem
                notes.append(f"-j- assimilates to the stem's final {p[-1]} (written {joined[-2:]})")
        elif t in FAMILIES:
            variants = FAMILIES[t]
            hit = next((v for v in variants if c.endswith(v)), None)
            if hit:
                notes.append(f"{'/'.join('-' + v for v in variants)}: {harmony(prev)} vowels → -{hit}")
    if is_lengthened:
        notes.append(f"final {p[-1]} lengthens to {LENGTHEN[p[-1]]} before the ending")
    elif base and not assimilated and not c.startswith(p):
        alt = alternant(prev, cur)
        if alt and shortened(prev, alt) and len(alt) == len(prev):
            notes.append(f"stem vowel shortens: {prev} → {alt}-")
        elif alt and alt.lower().endswith("v") and p[-1] in VOWELS:
            notes.append(f"v-stem: {prev} → {alt}-")
        elif alt and len(alt) < len(prev):
            plain = _drop_last_vowel(p) == alt.lower()
            what = "the last stem vowel drops" if plain else "a stem vowel shortens and the last one drops"
            notes.append(f"{what}: {prev} → {alt}-")
        elif alt:
            notes.append(f"the stem changes: {prev} → {alt}-")
        else:
            notes.append(f"the stem changes before this ending ({prev} → {cur})")
    return "; ".join(notes)


J_MOODS = {"subj", "imp"}      # Apertium tags the -j- mood (subjunctive / imperative) either way


def j_stem(prev: str, cur: str) -> str | None:
    """The stem as written before the assimilated -j- ending, or None if j is written.

    olvas + jon → olvas|son (s doubled), néz + zen → néz|zen, ültet + jen → ültes|sen,
    tanít + jon → tanít|son. Returns the part of ``cur`` that replaces ``prev`` + j.
    """
    p, c = prev.lower(), cur.lower()
    if c.startswith(p + "j"):
        return None
    cons = final_consonant(p)
    if cons and c.startswith(p[: -len(cons)] + doubled(cons)):
        return cur[: len(p) + 1]                       # olvass, nézz
    if p.endswith("t"):
        for alt in (p[:-1] + "ss", p + "s"):           # ültet → ültess, tanít → taníts
            if c.startswith(alt):
                return cur[: len(alt)]
    return None


def j_ending(prev: str, cur: str) -> str | None:
    """Notation for a -j- mood step: +jon when j is written, ±jon when it assimilates."""
    p, c = prev.lower(), cur.lower()
    if c.startswith(p + "j"):
        return "+" + cur[len(prev):]
    stem = j_stem(prev, cur)
    if stem:
        return "±j" + cur[len(stem):]
    return None


def underlying(prev: str, cur: str, added: list[str]) -> str | None:
    """Notation for a step whose original ending the surface hides, else None.

    -val/-vel and -vá/-vé are shown as written before assimilation (/bot ±val/ → bottal),
    and so is the -j- of the subjunctive (/olvas ±jon/ → olvasson);
    Changed stems are handled by :func:`alternant`.
    """
    tags = _tags(added)
    p, c = prev.lower(), cur.lower()
    if J_MOODS & set(tags):
        j = j_ending(prev, cur)
        if j:
            return j
    if len(tags) == 1 and len(added) == 1 and tags[0] in V_ENDINGS:
        back, front = V_ENDINGS[tags[0]]
        e = back if harmony(prev) == "back" else front
        if c == p + e:
            return "+" + e
        return "±" + e
    return None


LONG = {v: k for k, v in SHORTEN.items()}


def _drop_last_vowel(stem: str) -> str | None:
    """majom → majm, bokor → bokr: the last vowel between two final consonants drops."""
    if len(stem) >= 3 and stem[-1] not in VOWELS and stem[-2] in VOWELS and stem[-3] not in VOWELS:
        return stem[:-2] + stem[-1]
    return None


def alternant(prev: str, cur: str) -> str | None:
    """The changed stem ``cur`` is built on, when it is not ``prev`` itself.

    kéz → kez|ek (vowel shortens), ló → lov|at, tó → tav|ak (v-stems), majom → majm|ok
    (vowel drops), lélek → lelk|ek (both), alma → almá|k (final vowel lengthens).
    Returns the stem as written in ``cur``, or None.
    """
    p, c = prev.lower(), cur.lower()
    if not p or c.startswith(p):
        return None
    cands: list[str] = []
    if p[-1] in LENGTHEN:
        cands.append(p[:-1] + LENGTHEN[p[-1]])
    shortened_stems = [p[:i] + SHORTEN[p[i]] + p[i + 1:] for i in reversed(range(len(p))) if p[i] in SHORTEN]
    cands += shortened_stems
    for stem in [p] + shortened_stems:
        dropped = _drop_last_vowel(stem)
        if dropped:
            cands.append(dropped)
    if p[-1] in SHORTEN:                                   # v-stems: ló → lov, kő → köv, tó → tav
        cands += [p[:-1] + SHORTEN[p[-1]] + "v", p[:-1] + "av", p[:-1] + "ev"]
    hits = [x for x in cands if c.startswith(x) and len(c) > len(x)]
    if not hits:
        return None
    best = max(hits, key=len)
    return cur[: len(best)]


def base_candidates(lemma: str) -> list[str]:
    """Possible base forms when the dictionary files a word under a shortened stem (kez → kéz)."""
    out = []
    for i in reversed(range(len(lemma))):
        if lemma[i] in LONG:
            out.append(lemma[:i] + LONG[lemma[i]] + lemma[i + 1:])
    return out


# person endings after the past -t- (indefinite and definite), longest first
PAST_PERSON_ENDINGS = sorted(
    "am em ál él ad ed a e unk ünk uk ük atok etek otok ötök átok étek ak ek ák ék".split(),
    key=len, reverse=True)


def past_stem(form: str) -> str | None:
    """ültettem → ültett, olvastam → olvast: the form up to the past -t-."""
    for e in PAST_PERSON_ENDINGS:
        if form.lower().endswith(e) and form[: -len(e)].lower().endswith("t"):
            return form[: -len(e)]
    return None


PERSON_TAGS = {"<p1>", "<p2>", "<p3>", "<sg>", "<pl>", "<def>"}


def adjust(steps: list) -> list:
    """Verbs: add the person ending in one step, on the right stem.

    A Hungarian person ending carries person, number and definiteness at once, so
    building it up tag by tag gives wrong segments: olvas + ok - m (olvasom built on
    the indefinite olvasok). The person steps are merged into one: /olvas +om/.

    Nouns: the plural and the possessor are one ending (/ház +aim/ → házaim).

    The conditional and the subjunctive are added together with the person ending
    (/olvas +nék/, /olvas ±juk/ → olvassuk), not built on their 3rd person form.

    In the past tense the 3rd person singular adds a linking vowel (ültetett) that
    the other persons do not have, so building on it would give ültet + ett + em.
    The past stem is shown instead: ültet → ültett- (+t) → ültettem (+em).
    """
    from .build import Step   # build imports profiles, which imports this module

    steps = _verb_base_is_lemma(steps)
    steps = _verb_px_is_person(steps)
    steps = _merge_plural_possessor(steps, Step)
    steps = _merge_person_steps(steps, Step)
    mood = next((i for i, s in enumerate(steps) if {"<cond>", "<subj>", "<imp>"} & set(s.tags_added)), None)
    if mood is not None and mood < len(steps) - 1:     # olvasna + ék → one ending: /olvas +nék/
        final = steps[-1]
        tags = [t for s in steps[mood:] for t in s.tags_added]
        steps = steps[:mood] + [Step(final.form, final.analysis, tags, status=final.status)]
    idx = next((i for i, s in enumerate(steps) if "<past>" in s.tags_added), None)
    if idx is None or idx == len(steps) - 1:
        return steps                                   # no past, or plain 3rd person singular
    final = steps[-1]
    stem = past_stem(final.form)
    if not stem:
        return steps
    past = steps[idx]
    rest = [t for s in steps[idx + 1:] for t in s.tags_added]
    note = f"past stem; the 3rd person singular is {past.form}" if past.form.lower() != stem.lower() else ""
    return steps[:idx] + [
        Step(stem + "-", past.analysis, past.tags_added, kind="stem", status="lemma", note=note),
        Step(final.form, final.analysis, rest, status=final.status),
    ]


VERB_PX = {f"<px{p}{n}>": [f"<p{p}>", f"<{n}>", "<def>"] for p in "123" for n in ("sg", "pl")}


def _verb_px_is_person(steps: list) -> list:
    """Apertium tags the potential's person ending as a possessive: hozhatom is hoz<vblex><pot><px1sg>.
    On a verb it is the definite person ending (1st person singular, definite), not "my"."""
    for s in steps:
        if "<vblex>" in s.analysis and any(t in VERB_PX for t in s.tags_added):
            s.tags_added = [u for t in s.tags_added for u in VERB_PX.get(t, [t])]
    return steps


def _verb_base_is_lemma(steps: list) -> list:
    """A verb's base form is its dictionary form, the 3rd person singular present.

    Apertium generates *men* for megy<vblex><pri><p3><sg> (and reads *megy* as 2nd
    person), which would give /men -gyünk/ → megyünk; with the lemma it is /megy +ünk/.
    """
    if not steps:
        return steps
    base = steps[0]
    lemma = base.analysis.split("<", 1)[0]
    if (base.kind == "word" and "<vblex>" in base.analysis
            and all(t in base.analysis for t in ("<pri>", "<p3>", "<sg>")) and "<def>" not in base.analysis
            and lemma and base.form.lower() != lemma.lower()):
        base.form = lemma
    return steps


def _merge_plural_possessor(steps: list, Step) -> list:
    """Nouns: plural + possessor is one ending, the possessed plural -ai-/-ei-/-i-.

    ház → házak → házaim would read /ház +ak -im/; merged it is /ház +aim/.
    """
    for i in range(1, len(steps) - 1):
        cur, nxt = steps[i], steps[i + 1]
        if "<pl>" in cur.tags_added and any(t.startswith("<px") for t in nxt.tags_added):
            merged = Step(nxt.form, nxt.analysis, cur.tags_added + nxt.tags_added, status=nxt.status)
            return steps[:i] + [merged] + steps[i + 2:]
    return steps


def _merge_person_steps(steps: list, Step) -> list:
    """Merge the trailing steps that only add person / number / definiteness."""
    j = len(steps)
    while j - 1 >= 1 and steps[j - 1].tags_added and set(steps[j - 1].tags_added) <= PERSON_TAGS:
        j -= 1
    if len(steps) - j < 2:
        return steps
    final = steps[-1]
    tags = [t for s in steps[j:] for t in s.tags_added]
    return steps[:j] + [Step(final.form, final.analysis, tags, status=final.status)]


DER_L = "<der_l>"   # not an Apertium tag: the verb-forming -l (-el/-ol/-öl) of a verb such as ebédel
_LINKING = {"back": "o", "front": "e", "rounded": "ö"}


def _noun_reading(fst, root: str) -> str | None:
    """The analyser's reading of ``root`` as a noun or adjective in the nominative singular."""
    readings = [a for a, _ in fst.analyse(root) if a.split("<", 1)[0] == root]
    return next((a for a in readings if a.endswith("<n><sg><nom>") or a == f"{root}<adj>"
                 or a.endswith("<adj><sg><nom>")), None)


def derive(steps: list, fst) -> list:
    """A verb made from a noun with -l starts from that noun: ebéd → ebédel → ebédelni.

    Before that a verb with a preverb starts from the bare verb (hoz → elhoz) and a compound noun
    from its first word (barát → barátnő): see _preverb_split and _compound_split.

    Apertium lists such verbs whole (ebédel<vblex>), so the noun goes in front when the verb is
    the noun plus a linking vowel that follows its harmony and -l (ebéd +el, szám +ol, ének +el)
    and the analyser reads that noun. The verb's step then adds the suffix.
    """
    from .build import Step   # build imports profiles, which imports this module

    if not steps:
        return steps
    steps = _compound_split(_preverb_split(steps, fst), fst)
    first = steps[0]
    if "<vblex>" not in first.analysis:
        return steps
    stem = first.form.rstrip("-")
    lemma = first.analysis.split("<", 1)[0]
    if stem.lower() != lemma.lower() or len(stem) < 5 or not stem.endswith("l"):
        return steps
    root = stem[:-2]
    if stem[-2] != _LINKING[harmony(root)] or final_consonant(root) is None:
        return steps
    reading = _noun_reading(fst, root)
    if reading is None:
        return steps
    verb = Step(first.form, first.analysis, [DER_L] + first.tags_added, kind=first.kind,
                status=first.status, note=first.note)
    return [Step(root, reading, [], status="lemma"), verb] + steps[1:]


PRV = "<prv_{}>"    # not an Apertium tag: a preverb written onto the verb, <prv_el> for el-
CMP = "<cmp>"       # not an Apertium tag: the second word of a compound (barát + nő)


def _verb_reading(fst, verb: str) -> str | None:
    readings = [a for a, _ in fst.analyse(verb) if a.split("<", 1)[0] == verb and "<vblex>" in a]
    return next((a for a in readings if a.endswith("<pri><p3><sg>")), readings[0] if readings else None)


def _preverb_split(steps: list, fst) -> list:
    """A verb with a preverb starts from the bare verb: hoz → elhoz (el+) → elhozhat → elhozhatom."""
    from .build import Step

    first = steps[0]
    lemma = first.analysis.split("<", 1)[0]
    if "<vblex>" not in first.analysis or lemma.lower() in NOT_PREVERB:
        return steps
    for p in sorted(PREVERBS, key=len, reverse=True):
        verb = lemma[len(p):]
        if not lemma.startswith(p) or len(verb) < 2 or not first.form.startswith(p):
            continue
        if _verb_reading(fst, verb) is None:
            continue
        head = first.analysis[len(lemma):]
        base = Step(first.form[len(p):], verb + head, [], kind=first.kind, status="lemma")
        prefixed = Step(first.form, first.analysis, [PRV.format(p)] + first.tags_added, kind=first.kind,
                        status=first.status, note=first.note)
        return [base, prefixed] + steps[1:]
    return steps


def _compound_split(steps: list, fst) -> list:
    """A compound noun starts from its first word: barát → barátnő (+nő).

    Both words must be read by the analyser as nouns (the first may be an adjective): the first
    of at least three letters, the second too unless it is in SHORT_TAILS (nő). The longest first
    word is tried first; NOT_COMPOUND lists nouns that only look like compounds (szer + elem).
    """
    from .build import Step

    first = steps[0]
    lemma = first.analysis.split("<", 1)[0]
    if (first.kind != "word" or not first.analysis.startswith(lemma + "<n>") or first.form != lemma
            or lemma.lower() in NOT_COMPOUND):
        return steps
    for i in range(len(lemma) - 2, 2, -1):
        head, tail = lemma[:i], lemma[i:]
        if head[-1] == tail[0] and len(head) > 1 and head[-2] == head[-1]:
            continue                                   # a long consonant is not split
        if len(tail) < 3 and tail not in SHORT_TAILS:
            continue
        if _noun_reading(fst, tail) is None or not tail.isalpha():
            continue
        reading = _noun_reading(fst, head)
        if reading is None:
            continue
        compound = Step(first.form, first.analysis, [CMP] + first.tags_added, status=first.status,
                        note=f"compound: {head} + {tail}")
        return [Step(head, reading, [], status="lemma"), compound] + steps[1:]
    return steps
