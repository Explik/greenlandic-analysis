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


def underlying(prev: str, cur: str, added: list[str]) -> str | None:
    """Notation for a step whose original ending the surface hides, else None.

    -val/-vel and -vá/-vé are shown as written before assimilation (/bot ±val/ → bottal);
    Changed stems are handled by :func:`alternant`.
    """
    tags = _tags(added)
    p, c = prev.lower(), cur.lower()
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
