"""Tag inventory, glosses and a structured model of giella-kal analyses.

An analysis such as::

    ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO+LU

is parsed into a root morpheme, a chain of derivational morphemes, a final
part-of-speech tag, the inflectional slots (mood / case / number / person /
object / possessor) and trailing clitics. ``assemble()`` turns the structure
back into a tag string in the order the generator expects.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

# --------------------------------------------------------------------------
# Inflectional inventories (value -> English label)
# --------------------------------------------------------------------------

POS = {
    "V": "verb",
    "N": "noun",
    "Pron": "pronoun",
    "Adv": "adverb / particle",
    "Conj": "conjunction",
    "Interj": "interjection",
    "Num": "numeral",
    "Prop": "proper noun",
    "Symbol": "symbol",
    "PUNCT": "punctuation",
}

MOODS = {
    "Ind": "indicative",
    "Int": "interrogative",
    "Imp": "imperative",
    "Opt": "optative",
    "Cau": "causative (because / when – past)",
    "Con": "conditional (if / when – future)",
    "IteCau": "iterative (whenever)",
    "Par": "participial",
    "Cont": "contemporative (infinitive)",
    "ContNeg": "negated contemporative",
}

CASES = {
    "Abs": "absolutive",
    "Rel": "relative (ergative / genitive)",
    "Ins": "instrumental",
    "Abl": "ablative (from)",
    "Lok": "locative (in / at)",
    "Trm": "terminalis (to)",
    "Via": "vialis (through / via)",
    "Aeq": "equalis (like / as)",
    "Nom": "nominative",
    "Akk": "accusative",
}

NUMBERS = {"Sg": "singular", "Pl": "plural", "Du": "dual"}

_PERSON_WORDS = {
    "1Sg": ("I", "me", "my"),
    "2Sg": ("you (sg.)", "you (sg.)", "your (sg.)"),
    "3Sg": ("he / she / it", "him / her / it", "his / her / its"),
    "4Sg": ("4th sg. (he/she, coreferent)", "4th sg. (him/her, coreferent)", "his/her own"),
    "1Pl": ("we", "us", "our"),
    "2Pl": ("you (pl.)", "you (pl.)", "your (pl.)"),
    "3Pl": ("they", "them", "their"),
    "4Pl": ("4th pl. (they, coreferent)", "4th pl. (them, coreferent)", "their own"),
}
PERSONS = {k: v[0] for k, v in _PERSON_WORDS.items()}
PERSONS["1Du"] = "we two"
OBJECTS = {f"{k}O": v[1] for k, v in _PERSON_WORDS.items()}
POSSESSORS = {f"{k}Poss": v[2] for k, v in _PERSON_WORDS.items()}

# Clitic chains offered in the generator UI (as on Oqaasileriffik's lookdown).
CLITICS = {
    "LU": "-lu 'and'",
    "LU+GUUQ": "-lugooq 'and, it is said'",
    "LU+MI": "-lumi 'and then'",
    "LI": "-li 'but / and'",
    "LI+GUUQ": "-ligooq 'but, it is said'",
    "LUUNNIIT": "-luunniit 'or / even'",
    "LUUNNIIT+MI": "-luunniimmi 'or even'",
    "UNA": "-una 'it is because'",
    "GUUQ": "-gooq 'it is said'",
    "GUUQ+UNA": "-gooruna 'it is said that it is because'",
    "AASIIT": "-aasiit 'as usual'",
    "AASIIT+GUUQ": "-aasiinngooq 'as usual, it is said'",
    "MI": "-mi 'and then / you know'",
    "MI+AASIIT": "-miaasiit",
    "MI+AASIIT+GUUQ": "-miaasiinngooq",
    "MI+GUUQ": "-migooq",
    "TTAAQ": "-ttaaq 'also'",
}
CLITIC_MORPHS = {"LU", "LI", "MI", "UNA", "GUUQ", "AASIIT", "LUUNNIIT", "TTAAQ", "TAAVA", "TAAMA", "UKU", "UKUA"}

DER_TYPES = {
    "Der/vv": "verb → verb",
    "Der/vn": "verb → noun",
    "Der/nv": "noun → verb",
    "Der/nn": "noun → noun",
    "Der/xx": "any → any",
}

# Approximate English glosses for common derivational affixes.
AFFIX_GLOSSES = {
    "TIP": "-tippaa: causative 'make / let (someone) do'",
    "IP": "-(i)ip-: 'be in / at' (after locative)",
    "SSA": "-ssaaq: future 'will, shall'",
    "NIAR": "-niarpoq: 'try to, intend to, will'",
    "TARIAQ": "-tariaq: 'necessity'",
    "TARIAQAR": "-tariaqarpoq: 'must, have to'",
    "TAR": "-Tarpoq: habitual 'usually, regularly'",
    "SAR": "-sarpoq: habitual 'usually'",
    "NNGIT": "-nngilaq: negation 'not'",
    "SINNAA": "-sinnaavoq: 'can, be able to'",
    "SIMA": "-simavoq: perfect 'has done / apparently'",
    "QQU": "-qquaa: 'tell / ask someone to'",
    "GALUAR": "-galuarpoq: 'but, although, in vain'",
    "LIR": "-lerpoq: inchoative 'begin to'",
    "LLAQQIP": "-llaqqippoq: 'be good at'",
    "GUNAR": "-gunarpoq: 'probably, it seems'",
    "SUR": "-suppaa: 'think that'",
    "NIRAR": "-neraa: 'say that'",
    "NNGUR": "-nnguaq/-nngorpoq: 'become'",
    "QAR": "-qarpoq: 'have, there is'",
    "U": "-u-: 'be'",
    "LIUR": "-liorpoq: 'make, produce'",
    "SIUR": "-siorpoq: 'look for, be engaged with'",
    "TUQ": "-toq: participial nominaliser 'one who …'",
    "NIQ": "-neq: nominaliser 'the act of …'",
    "VIK": "-vik: 'place / time of …'",
    "UTE": "-ut: 'means / instrument for …'",
    "NNGUAQ": "-nnguaq: diminutive 'little, dear'",
    "SUAQ": "-ssuaq: augmentative 'big'",
    "KASIK": "-kasik: 'bad, poor'",
    "TSIAQ": "-tsiaq: 'fairly, quite a nice'",
    "MIU": "-miu: 'inhabitant of'",
    "QATE": "-qat: 'fellow, co-'",
    "LLUINNAR": "-lluinnarpoq: 'completely, totally'",
    "RUJUK": "-rujuk: 'big, awful'",
    "LIK": "-lik: 'one having / provided with'",
    "TAQ": "-taq: passive participle 'one that is …-ed'",
    "IR": "-erpaa: privative 'remove'",
    "SI": "-sivoq: 'acquire, get'",
    "TE": "-T- (stem formation)",
    "GE": "-ge-: 'have as …'",
    "QE": "-qe-: 'have / be with'",
    "TARE": "-tarvoq: 'regard as'",
    "NNGIR": "-nngerpoq: 'stop, cease'",
    "NIKUU": "-nikuuvoq: 'has (once) done'",
    "SSAQ": "-ssaq: 'future / intended …'",
    "KKAAR": "-kkaarpoq: 'first, beforehand'",
    "JUMAAR": "-jumaarpoq: 'will (soon)'",
}

# Morpheme-level tag categories (value prefix -> label).
TAG_PREFIXES = {
    "Gram/": "grammatical class",
    "Sem/": "semantic class",
    "Orth/": "orthography",
    "Use/": "usage",
    "OLang/": "original language",
    "Der/": "derivation",
}

GRAM_GLOSSES = {
    "Gram/IV": "intransitive",
    "Gram/TV": "transitive",
    "Gram/HV": "half-transitive (antipassive)",
    "Gram/Db": "double (ambi-) transitive",
    "Gram/Refl": "reflexive",
    "Gram/Pass": "passive",
    "Gram/Reci": "reciprocal",
    "Gram/Exclm": "exclamation",
    "Gram/Dem": "demonstrative",
    "Gram/Pers": "personal",
    "Gram/Int": "interrogative",
    "Gram/Indef": "indefinite",
}

# Tokens that are tags but not derivational affixes (excluded from affix list).
NON_AFFIX_TOKENS = set(POS) | set(MOODS) | set(CASES) | set(NUMBERS) | set(PERSONS) | set(OBJECTS) | set(POSSESSORS) | {
    "LEFT", "RIGHT", "MIDDLE", "CLB", "encl", "A", "N", "O", "R", "T", "U", "b", "e", "z", "0", "2",
}


def is_morpheme_tag(tok: str) -> bool:
    """Tags such as Gram/IV, Sem/Hum, Orth/Arch which annotate a morpheme."""
    return "/" in tok and not tok.startswith("Der/")


def gloss(tok: str) -> str:
    """Return a short English description for any tag token."""
    for table in (POS, MOODS, CASES, NUMBERS, PERSONS):
        if tok in table:
            return table[tok]
    if tok in OBJECTS:
        return f"object: {OBJECTS[tok]}"
    if tok in POSSESSORS:
        return f"possessor: {POSSESSORS[tok]}"
    if tok in DER_TYPES:
        return f"derivation {DER_TYPES[tok]}"
    if tok in GRAM_GLOSSES:
        return GRAM_GLOSSES[tok]
    if tok in AFFIX_GLOSSES:
        return AFFIX_GLOSSES[tok]
    if tok in CLITICS:
        return CLITICS[tok]
    if tok == "encl":
        return "enclitic boundary"
    for prefix, label in TAG_PREFIXES.items():
        if tok.startswith(prefix):
            return f"{label}: {tok[len(prefix):]}"
    return ""


def tag_kind(tok: str) -> str:
    if tok in POS:
        return "part of speech"
    if tok in MOODS:
        return "mood"
    if tok in CASES:
        return "case"
    if tok in NUMBERS:
        return "number"
    if tok in PERSONS:
        return "subject person"
    if tok in OBJECTS:
        return "object person"
    if tok in POSSESSORS:
        return "possessor"
    if tok in CLITIC_MORPHS:
        return "clitic"
    for prefix, label in TAG_PREFIXES.items():
        if tok.startswith(prefix):
            return label
    if tok == "encl":
        return "clitic"
    return "affix"


# --------------------------------------------------------------------------
# Structured analysis
# --------------------------------------------------------------------------

@dataclass
class Morpheme:
    form: str                       # root lemma or affix name, e.g. "ilinniar", "TIP"
    der: str | None = None          # Der/vv etc. (None for the root)
    tags: list[str] = field(default_factory=list)  # Gram/…, Sem/… following it


@dataclass
class Analysis:
    root: Morpheme
    derivations: list[Morpheme] = field(default_factory=list)
    pos: str | None = None
    mood: str | None = None
    case: str | None = None
    number: str | None = None
    person: str | None = None
    possessor: str | None = None
    obj: str | None = None
    clitics: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)   # anything after inflection we don't model

    @property
    def clitic_chain(self) -> str | None:
        return "+".join(self.clitics) or None


def parse(analysis: str) -> Analysis:
    toks = analysis.split("+")
    # Lemmas may themselves contain '+' only in odd cases (e.g. "+" symbol); keep first token as root.
    result = Analysis(root=Morpheme(toks[0]))
    current = result.root
    in_inflection = False
    for tok in toks[1:]:
        if not in_inflection:
            if tok in POS:
                result.pos = tok
                in_inflection = True
            elif tok.startswith("Der/"):
                current.der = tok
            elif is_morpheme_tag(tok):
                current.tags.append(tok)
            else:
                current = Morpheme(tok)
                result.derivations.append(current)
            continue

        # Inflectional part
        if tok in MOODS and result.mood is None:
            result.mood = tok
        elif tok in CASES and result.case is None:
            result.case = tok
        elif tok in NUMBERS and result.number is None:
            result.number = tok
        elif tok in PERSONS and result.person is None:
            result.person = tok
        elif tok in OBJECTS and result.obj is None:
            result.obj = tok
        elif tok in POSSESSORS and result.possessor is None:
            result.possessor = tok
        elif tok in CLITIC_MORPHS and not result.extra:
            result.clitics.append(tok)
        else:
            result.extra.append(tok)
    return result


def assemble(a: Analysis) -> str:
    parts: list[str] = [a.root.form, *a.root.tags]
    for d in a.derivations:
        parts.append(d.form)
        if d.der:
            parts.append(d.der)
        parts.extend(d.tags)
    if a.pos:
        parts.append(a.pos)
    for slot in (a.mood, a.case, a.number, a.person, a.possessor, a.obj):
        if slot:
            parts.append(slot)
    parts.extend(a.clitics)
    parts.extend(a.extra)
    return "+".join(parts)


def morpheme_rows(analysis: str) -> list[dict]:
    """Flatten an analysis into rows for a morpheme table."""
    a = parse(analysis)
    rows: list[dict] = []

    def add(token: str, kind: str, meaning: str = "", morph: int | None = None):
        rows.append({"morpheme": morph, "tag": token, "type": kind, "meaning": meaning})

    add(a.root.form, "root (lemma)", "", 0)
    for t in a.root.tags:
        add(t, tag_kind(t), gloss(t), 0)
    for i, d in enumerate(a.derivations, start=1):
        add(d.form, "derivational affix", gloss(d.form), i)
        if d.der:
            add(d.der, "derivation", DER_TYPES.get(d.der, ""), i)
        for t in d.tags:
            add(t, tag_kind(t), gloss(t), i)
    n = len(a.derivations) + 1
    if a.pos:
        add(a.pos, "part of speech", POS[a.pos], n)
    for slot in (a.mood, a.case, a.number, a.person, a.possessor, a.obj):
        if slot:
            add(slot, tag_kind(slot), gloss(slot), n)
    for c in a.clitics:
        add(c, "clitic", CLITICS.get(c, ""), n + 1)
    for t in a.extra:
        add(t, tag_kind(t), gloss(t), n + 1)
    return rows


def affix_inventory(symbols: Iterable[str]) -> list[str]:
    """Pick derivational-affix symbols (all-caps tokens) out of an FST alphabet."""
    out = set()
    for s in symbols:
        if not s.startswith("+") or s.startswith("+@"):
            continue
        name = s[1:]
        if not name or "/" in name or name in NON_AFFIX_TOKENS or name in CLITIC_MORPHS:
            continue
        if name.replace("_", "").isalpha() and name.isupper() and len(name) > 1:
            out.add(name)
    out.add("U")  # 'be' – a real affix, but single-letter so filtered above
    return sorted(out)
