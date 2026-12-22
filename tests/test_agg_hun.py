"""Hungarian assimilation notes and form choice (fake spell checker)."""
import pytest

from agg import hun
from agg.build import build_up
from agg.profiles import HUNGARIAN


@pytest.mark.parametrize("prev,tag,expected", [
    ("bot", "ins", "bottal"),
    ("kéz", "ins", "kézzel"),
    ("rész", "ins", "résszel"),
    ("toll", "ins", "tollal"),
    ("alma", "ins", "almával"),
    ("papír", "ins", "papírral"),
    ("bot", "tra", "bottá"),
    ("kéz", "tra", "kézzé"),
    ("bot", "ine", None),
])
def test_v_form(prev, tag, expected):
    assert hun.v_form(prev, tag) == expected


@pytest.mark.parametrize("prev,cur,tags,expected", [
    ("bot", "bottal", ["<ins>"], "v assimilates to the final t (written tt); back vowels → -val"),
    ("kéz", "kézzel", ["<ins>"], "v assimilates to the final z (written zz); front vowels → -vel"),
    ("rész", "résszel", ["<ins>"], "v assimilates to the final sz (written ssz)"),
    ("toll", "tollal", ["<ins>"], "already ends in a long l"),
    ("alma", "almával", ["<ins>"], "final a lengthens to á"),
    ("ház", "házban", ["<ine>"], "-ban/-ben: back vowels → -ban"),
    ("kéz", "kézben", ["<ine>"], "-ban/-ben: front vowels → -ben"),
    ("kéz", "kezek", ["<pl>"], "stem vowel shortens: kéz → kez-"),
])
def test_explain(prev, cur, tags, expected):
    assert expected in hun.explain(prev, cur, tags, base=True)


def test_no_stem_note_when_one_ending_replaces_another():
    assert hun.explain("házak", "házaim", ["<px1sg>"], base=False) == ""
    assert "stem" not in hun.explain("rész", "résszel", ["<ins>"], base=True)


SPELLER = {"bot", "bottal", "szem", "szemmel", "szemkel"}.__contains__


def test_choose_prefers_the_rule_form_among_accepted():
    # szemkel is accepted too (compound szem + kel), but the rule picks szemmel
    assert hun.choose(["szemkel", "szemmel"], "szem", ["<ins>"], SPELLER) == ("szemmel", "verified")


def test_choose_corrects_a_rejected_form():
    assert hun.choose(["botkal"], "bot", ["<ins>"], SPELLER) == ("bottal", "corrected")


def test_choose_marks_unverified_forms():
    assert hun.choose(["xyz"], "bot", ["<pl>"], SPELLER) == ("xyz", "unverified")
    assert hun.choose(["xyz"], "bot", ["<pl>"], None) == ("xyz", "generated")


class FakeMorph:
    def __init__(self, table):
        self.table = table

    def generate(self, analysis):
        return self.table.get(analysis, [])

    def analyse(self, word):
        return []


def test_build_up_replaces_a_bad_generator_form():
    gen = FakeMorph({"bot<n><sg><nom>": ["bot"], "bot<n><sg><ins>": ["botkal", "bottal"]})
    steps = build_up("bot<n><sg><ins>", HUNGARIAN, gen, word="botkal", check=SPELLER)
    assert [s.form for s in steps] == ["bot", "bottal"]
    assert steps[1].status == "verified"
    assert "you entered botkal, which the spell checker rejects" in steps[1].note
    assert "v assimilates to the final t" in steps[1].note


@pytest.mark.parametrize("prev,cur,tags,expected", [
    ("ház", "házzal", ["<ins>"], "±val"),
    ("toll", "tollal", ["<ins>"], "±val"),
    ("alma", "almával", ["<ins>"], "±val"),
    ("bot", "bottá", ["<tra>"], "±vá"),
    ("alma", "almák", ["<pl>"], None),                 # a changed stem: see alternant()
    ("ház", "házban", ["<ine>"], None),
    ("ház", "házammal", ["<px1sg>", "<ins>"], None),   # merged step: no single original ending
])
def test_underlying(prev, cur, tags, expected):
    assert hun.underlying(prev, cur, tags) == expected


@pytest.mark.parametrize("prev,cur,expected", [
    ("kéz", "kezek", "kez"),        # vowel shortens
    ("madár", "madarak", "madar"),
    ("ló", "lovat", "lov"),         # v-stems
    ("tó", "tavak", "tav"),
    ("kő", "kövek", "köv"),
    ("majom", "majmok", "majm"),    # vowel drops
    ("lélek", "lelkek", "lelk"),    # both
    ("alma", "almák", "almá"),      # final vowel lengthens
    ("ház", "házak", None),         # plain addition
    ("házak", "házaim", None),      # one ending replacing another
    ("olvasok", "olvasom", None),
])
def test_alternant(prev, cur, expected):
    assert hun.alternant(prev, cur) == expected


@pytest.mark.parametrize("prev,cur,expected", [
    ("ló", "lovat", "v-stem: ló → lov-"),
    ("majom", "majmok", "the last stem vowel drops: majom → majm-"),
    ("lélek", "lelkek", "a stem vowel shortens and the last one drops: lélek → lelk-"),
])
def test_explain_stem_changes(prev, cur, expected):
    assert expected in hun.explain(prev, cur, ["<pl>"], base=True)


def test_base_candidates():
    assert hun.base_candidates("kez") == ["kéz"]
    assert hun.base_candidates("madar") == ["madár", "mádar"]


def test_build_up_recovers_the_base_form_and_the_changed_stem():
    class Morph(FakeMorph):
        def analyse(self, word):
            return [("kéz<n><sg><nom>", 0.0)] if word == "kéz" else []
    gen = Morph({"kéz<n><sg><nom>": ["kéz"], "kez<n><pl><nom>": ["kezek"]})
    steps = build_up("kez<n><pl><nom>", HUNGARIAN, gen, word="kezek")
    assert [s.form for s in steps] == ["kéz", "kezek"]
    assert "files this word under kez" in steps[0].note
    assert steps[1].ending == "-ek" and steps[1].notation == "+ek"
    assert "stem vowel shortens: kéz → kez-" in steps[1].note
