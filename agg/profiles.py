"""Per-language settings for the endings builder.

Each part of speech has *slots* (number, case, possessor, …) in the order the
generator expects them. A slot's ``default`` is the value used before its
ending has been added (``<sg>``, ``<nom>``, present 3rd person …): a word is
built up by starting with every slot at its default and then switching the
slots to the word's own values one at a time, in ``surface`` order (the order
the endings appear in the written word).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import hun, kal, kat, khk

MODELS_DIR = Path(__file__).resolve().parent.parent / "models" / "apertium"


@dataclass(frozen=True)
class Slot:
    name: str
    tags: frozenset[str]
    default: str | None = None   # value before the ending is added; None = no ending
    anchor: bool = False         # taken from the word from the first step (finite verb ending)


def slot(name: str, tags: str, default: str | None = None, anchor: bool = False) -> Slot:
    return Slot(name, frozenset(tags.split()), default, anchor)


@dataclass
class Language:
    code: str
    name: str
    translate_code: str
    head_tags: frozenset[str]                       # POS and lexical tags (not endings)
    slots: dict[str, list[Slot]]                    # POS -> slots in generator order
    surface: dict[str, list[str]]                   # POS -> slot names in written order
    glosses: dict[str, str]                         # tag -> English meaning of its ending
    verbal: frozenset[str] = frozenset({"v", "vblex", "vbser", "vaux"})
    pos_supported: frozenset[str] | None = None     # None = all
    default_endings: dict[str, str] = field(default_factory=dict)  # default tag -> its written ending
    postposition_glosses: dict[str, str] = field(default_factory=dict)
    note: str = ""
    explain: Callable | None = None                 # (prev, cur, tags, base) -> note
    choose: Callable | None = None                  # language-specific form choice
    underlying: Callable | None = None              # (prev, cur, tags) -> "±val" notation or None
    vowels: frozenset[str] = frozenset()            # a "-" ending eats a final consonant only
    alternant: Callable | None = None               # (prev, cur) -> changed stem cur is built on
    base_candidates: Callable | None = None         # lemma -> possible base forms (kez → kéz)
    adjust: Callable | None = None                  # steps -> steps, before endings are computed
    derive: Callable | None = None                  # (steps, fst) -> steps: a derived stem's root first (нэр → нэрлэ-)
    contrast: Callable | None = None                # analysis -> (label, opposite analysis or candidates): явсан ↔ яваагүй
    contrast_help: str = ""                         # what the contrast toggle shows, for its help text
    prefixes: bool = False                          # endings may be prefixes or infixes (Georgian ვ-)
    build: Callable | None = None                   # (analysis, fst, word) -> steps: replaces the slot algorithm
    engine: str = "apertium"                        # "apertium" or "giella" (the GiellaLT Greenlandic transducers)
    summary: Callable | None = None                 # steps -> learner line, in place of build.notation
    like: dict[str, str] = field(default_factory=dict)  # lemma -> donor whose paradigm it follows (kedd -> tett)
    preverbs: tuple[str, ...] = ()                  # verb prefixes the analyser may lack on a verb (el-hoz)

    @property
    def model_dir(self) -> Path:
        return MODELS_DIR / self.code

    def slots_for(self, pos: str) -> list[Slot]:
        return self.slots.get(pos, [])

    def gloss(self, tag: str) -> str:
        return self.glosses.get(tag.strip("<>"), "")


# --------------------------------------------------------------------------
# Hungarian (apertium-hun)
# --------------------------------------------------------------------------

_HUN_CASES = "nom acc dat ins cau tra ter ess1 ess2 for ine sup ade ill sub all ela del abl tem"
_HUN_PX = "px1sg px2sg px3sg px1pl px2pl px3pl"

_hun_noun = [
    slot("number", "sg pl", "sg"),
    slot("case", _HUN_CASES, "nom"),
    slot("possessor", _HUN_PX),
]
_hun_adj = [slot("degree", "pos comp", "pos")] + _hun_noun
_hun_verb = [
    slot("potential", "pot"),
    slot("tense", "pri past cond subj imp inf", "pri"),
    slot("definite", "def"),
    slot("person", "p1 p2 p3", "p3"),
    slot("number", "sg pl", "sg"),
]

HUN_GLOSSES = {
    "pl": "plural", "acc": "accusative (object)", "dat": "dative: to, for", "ins": "instrumental: with",
    "cau": "causal: for, because of", "tra": "translative: into (becoming)", "ter": "terminative: up to",
    "ess1": "essive: as", "ess2": "essive: as", "for": "formal: as, like", "ine": "inessive: in",
    "sup": "superessive: on", "ade": "adessive: at, by", "ill": "illative: into", "sub": "sublative: onto",
    "all": "allative: to (towards)", "ela": "elative: out of", "del": "delative: off, about",
    "abl": "ablative: from (someone/somewhere)", "tem": "temporal: at (time)",
    "px1sg": "my", "px2sg": "your (sg.)", "px3sg": "his / her / its", "px1pl": "our",
    "px2pl": "your (pl.)", "px3pl": "their",
    "comp": "comparative: -er", "pot": "potential: can, may (-hat/-het)",
    "past": "past tense", "cond": "conditional: would", "subj": "subjunctive / imperative",
    "imp": "imperative", "inf": "infinitive: to …",
    "der_l": "verb-forming suffix: makes a verb of the noun (ebéd lunch → ebédel have lunch)",
    "cmp": "compound: a second word joined on (barát friend + nő woman → barátnő girlfriend)", "def": "definite conjugation (a definite object)",
    "p1": "1st person", "p2": "2nd person", "p3": "3rd person", "sg": "singular",
}

HUN_GLOSSES.update({f"prv_{p}": f"preverb {p}-: {m}" for p, m in hun.PREVERBS.items()})

HUNGARIAN = Language(
    code="hun",
    name="Hungarian",
    translate_code="hu",
    head_tags=frozenset("n np adj vblex vbser vaux adv num prn det post ij cnjcoo cnjadv".split()),
    slots={"n": _hun_noun, "np": _hun_noun, "adj": _hun_adj, "vblex": _hun_verb, "vbser": _hun_verb},
    surface={
        "n": ["number", "possessor", "case"],
        "np": ["number", "possessor", "case"],
        "adj": ["degree", "number", "possessor", "case"],
        "vblex": ["potential", "tense", "person", "number", "definite"],
        "vbser": ["potential", "tense", "person", "number", "definite"],
    },
    glosses=HUN_GLOSSES,
    explain=hun.explain,
    choose=hun.choose,
    underlying=hun.underlying,
    alternant=hun.alternant,
    base_candidates=hun.base_candidates,
    adjust=hun.adjust,
    derive=hun.derive,
    like=hun.LIKE,
    preverbs=tuple(hun.PREVERBS),
    vowels=frozenset(hun.VOWELS),
    note="Forms are checked with the Hungarian Hunspell dictionary; Apertium's Hungarian "
         "paradigms give some wrong forms (e.g. *botkal* for *bottal*).",
)

# --------------------------------------------------------------------------
# Khalkha Mongolian (apertium-khk)
# --------------------------------------------------------------------------

_KHK_CASES = "nom acc gen dat abl ins com dir"
_khk_noun = [
    slot("number", "pl"),
    slot("case", _KHK_CASES, "nom"),
    slot("possessor", "refl px px1sg px2sg px3sg px1pl px2pl px3pl"),
]
# The patched apertium-khk in vendor/apertium-khk has the passive (-гд-) and the cooperative
# (-цгаа-) as its voice suffixes: causative and reciprocal are not in the transducer. The
# intensive -чих- is its only other verb-to-verb suffix.
_khk_verb = [
    slot("pass", "pass"),
    slot("intens", "intens"),
    slot("coop", "coop"),
    slot("neg", "neg", anchor=True),     # fused with the past (яв +аагүй); the present-future is
                                         # split by khk.adjust: яв +ах +гүй
    slot("form", "past aor evid hab imp sug vol gna gna_cnd gna_imp gna_prf gna_until "
                 "ger ger_imp ger_prf ger_impf lik ifi infm", anchor=True),
    slot("case", _KHK_CASES, "nom"),
]

KHK_GLOSSES = {
    "pl": "plural", "acc": "accusative (object)", "gen": "genitive: of", "dat": "dative-locative: to, at, in",
    "abl": "ablative: from", "ins": "instrumental: with, by", "com": "comitative: together with",
    "dir": "directive: towards", "refl": "reflexive possessive: one's own", "px": "-х: the one of … (mine, yours)",
    "coop": "cooperative: (several) together", "pass": "passive -гд-: be done (хаа- close → хаагд- be closed)", "intens": "intensive -чих-: do completely, go ahead and do", "neg": "negation", "inf": "infinitive -х (present-future)",
    "past": "past tense", "past_def": "definite past: did (just now, for certain)", "aor": "present-future", "evid": "evidential past", "hab": "habitual",
    "imp": "imperative", "sug": "suggestive: why don't you", "vol": "voluntative: let's",
    "gna": "converb: and, -ing", "gna_cnd": "conditional converb: if", "gna_imp": "imperfective converb: while",
    "gna_prf": "perfective converb: having done", "der_la": "verb-forming suffix: makes a verb of the noun or adjective", "gna_until": "converb: until",
    "ger": "participle", "ger_imp": "habitual participle: (who) usually does", "ger_prf": "perfective participle: (who) did",
    "ger_impf": "imperfective verbal noun: (who) is doing",
    "lik": "-лгүй: likely to (be, do); without (being, doing)",
    "der_lt": "-лт: noun-forming suffix: makes a noun of the verb (ханга- provide → хангалт provision)",
    "priv": "-гүй: without, lacking (дур liking → дургүй unwilling)",
    "ifi": "witnessed past", "subst": "used as a noun",
    "pers": "personal pronoun", "p1": "1st person", "p2": "2nd person", "p3": "3rd person",
    "sg": "singular", "frm": "formal",
}

MONGOLIAN = Language(
    code="khk",
    name="Mongolian",
    translate_code="mn",
    head_tags=frozenset("n np adj v iv tv adv num prn det post cnjcoo m f top cog org subst attr "
                        "qst mod_ass".split()),
    slots={"n": _khk_noun, "np": _khk_noun, "adj": _khk_noun, "v": _khk_verb,
           "adv": [slot("case", "abl dir")]},      # place adverbs: энд +ээс, энд рүү
    surface={
        "n": ["number", "case", "possessor"],
        "np": ["number", "case", "possessor"],
        "adj": ["number", "case", "possessor"],
        "v": ["pass", "intens", "coop", "neg", "form", "case"],
        "adv": ["case"],
    },
    glosses=KHK_GLOSSES,
    vowels=frozenset("аэиоуөүыяеёюАЭИОУӨҮЫЯЕЁЮ"),
    adjust=khk.adjust,
    derive=khk.derive,
    contrast=khk.contrast,
    summary=khk.summary,
    contrast_help="For a past or present-future verb, also build up its negative (явсан → яваагүй) "
                  "or, for a negative, its positive (яваагүй → явсан).",
    note="Apertium's Mongolian dictionary, with about 5,000 stems added from Wiktionary and Mongolian "
         "Wikipedia, still misses some words. "
         "Of the voice suffixes only the cooperative -цгаа- is covered.",
)

# --------------------------------------------------------------------------
# Georgian (apertium-kat, patched: vendor/apertium-kat)
# --------------------------------------------------------------------------

_KAT_CASES = "nom erg dat gen ins advl voc"
_kat_noun = [slot("number", "pl"), slot("case", _KAT_CASES, "nom")]
# Verbs: the screeve (tense/aspect/mood) comes with the preverb and the stem in the first word,
# which is the bare 2nd person singular (დაწერ, დაწერე); person and number markers follow:
# დაწერ → დავწერ (ვ-) → დავწერთ (-თ). The patched transducer has subject agreement only.
_kat_verb = [
    slot("screeve", "pres impf fut cond aor opt perf plu", anchor=True),
    slot("mood", "ind sub", anchor=True),
    slot("person", "p1 p2 p3", "p2"),
    slot("number", "sg pl", "sg"),
]

KAT_GLOSSES = {
    "pl": "plural", "erg": "ergative (subject of a past action)", "dat": "dative: to (also object)",
    "gen": "genitive: of", "ins": "instrumental: with, by", "advl": "adverbial: as, -ly", "voc": "vocative: O …",
    "pres": "present", "impf": "imperfect: was doing, used to do", "fut": "future",
    "cond": "conditional: would do", "aor": "aorist: did (completed)", "opt": "optative: should do, let …",
    "perf": "perfect: has done (apparently)", "plu": "pluperfect: had done", "ind": "indicative",
    "sub": "subjunctive", "p1": "1st person", "p2": "2nd person", "p3": "3rd person",
}

GEORGIAN = Language(
    code="kat",
    name="Georgian",
    translate_code="ka",
    head_tags=frozenset("n np adj m f mf ant cog top al subst v tv iv".split()),
    slots={"n": _kat_noun, "np": _kat_noun, "adj": _kat_noun, "v": _kat_verb},
    surface={
        "n": ["number", "case"], "np": ["number", "case"], "adj": ["number", "case"],
        "v": ["screeve", "mood", "person", "number"],
    },
    glosses=KAT_GLOSSES,
    vowels=frozenset("აეიოუ"),
    pos_supported=frozenset({"n", "np", "adj", "v"}),
    default_endings={"nom": "ი"},
    postposition_glosses={
        "ში": "in, into", "ზე": "on, about", "თან": "at, with (someone)", "დან": "from",
        "კენ": "towards", "თვის": "for", "ით": "with, by", "ვით": "like", "მდე": "up to, until",
        "გან": "from, of", "ებრ": "like",
    },
    explain=kat.explain,
    adjust=kat.adjust,
    prefixes=True,
    note="Georgian verbs: 35 regular transitive verbs (such as დაწერა, გაკეთება, დახატვა, გაგზავნა), "
         "subject agreement only; other verbs are not in the Apertium dictionary.",
)

# --------------------------------------------------------------------------
# Greenlandic (giella-kal): steps from kal.breakdown, endings from kal.underlying
# --------------------------------------------------------------------------

GREENLANDIC = Language(
    code="kal",
    name="Greenlandic",
    translate_code="kl",
    head_tags=frozenset(),
    slots={},
    surface={},
    glosses={},
    build=kal.build,
    summary=kal.summary,
    contrast=kal.contrast,
    contrast_help="For a verb, also build up its negative with -NNGIT (Ajorpunga → Ajunngilanga) "
                  "or, for a negative, its positive (Ajunngilanga → Ajorpunga).",
    engine="giella",
    note="Greenlandic: derivational affixes (-QAR have, +TIP make, -SSA will …) are added one at a "
         "time, then the inflectional ending and any clitics. Endings are identified from the "
         "giella-kal lexicons: {+vuq} is an ending whose shape depends on the stem.",
)

LANGUAGES: dict[str, Language] = {lang.code: lang for lang in (GREENLANDIC, HUNGARIAN, MONGOLIAN, GEORGIAN)}
