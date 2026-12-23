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


def test_plural_and_possessor_are_one_ending():
    from agg.build import notation
    gen = FakeMorph({
        "ház<n><sg><nom>": ["ház"],
        "ház<n><pl><nom>": ["házak"],
        "ház<n><pl><nom><px1sg>": ["házaim"],
        "ház<n><sg><nom><px1sg>": ["házam"],
    })
    steps = build_up("ház<n><pl><nom><px1sg>", HUNGARIAN, gen, word="házaim")
    assert notation(steps) == "/ház +aim/ → házaim"
    assert steps[1].tags_added == ["<pl>", "<px1sg>"]
    steps = build_up("ház<n><sg><nom><px1sg>", HUNGARIAN, gen, word="házam")
    assert notation(steps) == "/ház +am/ → házam"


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


@pytest.mark.parametrize("form,expected", [
    ("ültettem", "ültett"), ("ültettünk", "ültett"), ("ültette", "ültett"),
    ("olvastam", "olvast"), ("vártatok", "várt"), ("tanultak", "tanult"), ("ház", None),
])
def test_past_stem(form, expected):
    assert hun.past_stem(form) == expected


def test_past_tense_builds_on_the_past_stem_not_the_third_person():
    from agg.build import notation
    gen = FakeMorph({
        "ültet<vblex><pri><p3><sg>": ["ültet"],
        "ültet<vblex><past><p3><sg>": ["ültetett"],
        "ültet<vblex><past><p1><sg>": ["ültettem"],
    })
    steps = build_up("ültet<vblex><past><p1><sg>", HUNGARIAN, gen, word="ültettem")
    assert [s.form for s in steps] == ["ültet", "ültett-", "ültettem"]
    assert notation(steps) == "/ültet +t +em/ → ültettem"
    assert [s.ending for s in steps] == ["", "-t", "-em"]
    assert "the 3rd person singular is ültetett" in steps[1].note
    assert steps[2].tags_added == ["<p1>"]


def test_third_person_singular_past_keeps_its_linking_vowel():
    from agg.build import notation
    gen = FakeMorph({"ültet<vblex><pri><p3><sg>": ["ültet"], "ültet<vblex><past><p3><sg>": ["ültetett"]})
    steps = build_up("ültet<vblex><past><p3><sg>", HUNGARIAN, gen, word="ültetett")
    assert notation(steps) == "/ültet +ett/ → ültetett"


def test_present_tense_person_ending_is_one_step():
    from agg.build import notation
    gen = FakeMorph({
        "olvas<vblex><pri><p3><sg>": ["olvas"],
        "olvas<vblex><pri><p1><sg>": ["olvasok"],
        "olvas<vblex><pri><def><p1><sg>": ["olvasom"],
    })
    steps = build_up("olvas<vblex><pri><def><p1><sg>", HUNGARIAN, gen, word="olvasom")
    assert [s.form for s in steps] == ["olvas", "olvasom"]
    assert notation(steps) == "/olvas +om/ → olvasom"
    assert steps[1].tags_added == ["<p1>", "<def>"]
    assert steps[1].ending == "-om"


def test_verb_base_is_the_lemma_when_the_generator_gives_another_form():
    from agg.build import notation
    gen = FakeMorph({                                  # Apertium: megy → men
        "megy<vblex><pri><p3><sg>": ["men"],
        "megy<vblex><pri><p1><pl>": ["megyünk"],
    })
    steps = build_up("megy<vblex><pri><p1><pl>", HUNGARIAN, gen, word="megyünk")
    assert [s.form for s in steps] == ["megy", "megyünk"]
    assert notation(steps) == "/megy +ünk/ → megyünk"
    assert steps[1].note == ""


def test_person_steps_after_a_derivation_are_merged_but_the_derivation_stays():
    from agg.build import notation
    gen = FakeMorph({
        "olvas<vblex><pri><p3><sg>": ["olvas"],
        "olvas<vblex><pot><pri><p3><sg>": ["olvashat"],
        "olvas<vblex><pot><pri><p1><sg>": ["olvashatok"],
        "olvas<vblex><pot><pri><p1><pl>": ["olvashatunk"],
    })
    steps = build_up("olvas<vblex><pot><pri><p1><pl>", HUNGARIAN, gen, word="olvashatunk")
    assert notation(steps) == "/olvas +hat +unk/ → olvashatunk"


@pytest.mark.parametrize("prev,cur,expected", [
    ("olvas", "olvasson", "±jon"),
    ("olvas", "olvassunk", "±junk"),
    ("olvas", "olvassuk", "±juk"),
    ("olvas", "olvass", "±j"),
    ("vár", "várjon", "+jon"),          # j written: a plain plus
    ("ültet", "ültessen", "±jen"),      # t + j → ss
    ("tanít", "tanítson", "±jon"),      # t + j → ts
    ("néz", "nézzen", "±jen"),
])
def test_j_mood_notation(prev, cur, expected):
    assert hun.underlying(prev, cur, ["<subj>"]) == expected
    assert hun.underlying(prev, cur, ["<imp>"]) == expected


def test_j_mood_note():
    assert "-j- assimilates to the stem's final s (written ss)" in hun.explain("olvas", "olvasson", ["<subj>"], base=True)
    note = hun.explain("ültet", "ültessen", ["<imp>"], base=True)
    assert note == "-j- assimilates to the stem's final t (written ss)"     # no stem-change note


def test_mood_and_person_ending_are_one_step():
    from agg.build import notation
    gen = FakeMorph({
        "olvas<vblex><pri><p3><sg>": ["olvas"],
        "olvas<vblex><subj><p3><sg>": ["olvasson"],
        "olvas<vblex><subj><p1><pl>": ["olvassunk"],
        "olvas<vblex><subj><def><p1><pl>": ["olvassuk"],
        "olvas<vblex><cond><p3><sg>": ["olvasna"],
        "olvas<vblex><cond><p1><sg>": ["olvasnék"],
    })
    steps = build_up("olvas<vblex><subj><def><p1><pl>", HUNGARIAN, gen, word="olvassuk")
    assert [s.form for s in steps] == ["olvas", "olvassuk"]
    assert notation(steps) == "/olvas ±juk/ → olvassuk"
    assert steps[1].tags_added == ["<subj>", "<p1>", "<pl>", "<def>"]
    steps = build_up("olvas<vblex><cond><p1><sg>", HUNGARIAN, gen, word="olvasnék")
    assert notation(steps) == "/olvas +nék/ → olvasnék"


class NounMorph(FakeMorph):
    def __init__(self, table, nouns):
        super().__init__(table)
        self.nouns = nouns

    def analyse(self, word):
        return [(f"{word}<n><sg><nom>", 0.0)] if word in self.nouns else []


def test_verb_in_l_starts_from_its_noun():
    from agg.build import notation
    gen = NounMorph({"ebédel<vblex><inf>": ["ebédelni"]}, {"ebéd"})
    steps = build_up("ebédel<vblex><inf>", HUNGARIAN, gen, word="ebédelni")
    assert notation(steps) == "/ebéd +el +ni/ → ebédelni"
    assert [s.form for s in steps] == ["ebéd", "ebédel-", "ebédelni"]
    assert steps[1].tags_added == ["<der_l>"] and steps[1].kind == "stem"
    assert "verb-forming" in steps[1].gloss


def test_verb_in_l_untouched_without_a_noun_or_with_the_wrong_linking_vowel():
    from agg.build import notation
    gen = NounMorph({"figyel<vblex><inf>": ["figyelni"], "számel<vblex><inf>": ["számelni"]}, {"szám"})
    assert notation(build_up("figyel<vblex><inf>", HUNGARIAN, gen, word="figyelni")) == "/figyel +ni/ → figyelni"
    assert notation(build_up("számel<vblex><inf>", HUNGARIAN, gen, word="számelni")) == "/számel +ni/ → számelni"


class WordMorph(FakeMorph):
    """Generates from a table and reads each listed word as the given analysis."""
    def __init__(self, table, words):
        super().__init__(table)
        self.words = words

    def analyse(self, word):
        return [(self.words[word], 0.0)] if word in self.words else []


def test_preverb_verb_starts_from_the_bare_verb():
    from agg.build import notation
    gen = WordMorph({
        "elhoz<vblex><pri><p3><sg>": ["elhoz"],
        "elhoz<vblex><pot>": ["elhozhat"],
        "elhoz<vblex><pot><px1sg>": ["elhozhatom"],
    }, {"hoz": "hoz<vblex><pri><p3><sg>"})
    steps = build_up("elhoz<vblex><pot><px1sg>", HUNGARIAN, gen, word="elhozhatom")
    assert [s.form for s in steps] == ["hoz-", "elhoz-", "elhozhat", "elhozhatom"]
    assert notation(steps) == "/el+ hoz +hat +om/ → elhozhatom"
    assert steps[1].ending == "el-" and steps[1].gloss == "preverb el-: away, off"
    assert steps[3].tags_added == ["<p1>", "<sg>", "<def>"]      # not "my"


def test_not_a_preverb_verb():
    from agg.build import notation
    gen = WordMorph({"felejt<vblex><pri><p3><sg>": ["felejt"]}, {"ejt": "ejt<vblex><pri><p3><sg>"})
    assert notation(build_up("felejt<vblex><pri><p3><sg>", HUNGARIAN, gen, word="felejt")) == "/felejt/ → felejt"


def test_compound_noun_starts_from_its_first_word():
    from agg.build import notation
    nouns = {w: f"{w}<n><sg><nom>" for w in ("barát", "nő", "tan", "ár", "szer", "elem")}
    gen = WordMorph({f"{w}<n><sg><nom>": [w] for w in ("barátnő", "tanár", "szerelem")}, nouns)
    steps = build_up("barátnő<n><sg><nom>", HUNGARIAN, gen, word="barátnő")
    assert notation(steps) == "/barát +nő/ → barátnő"
    assert steps[1].tags_added == ["<cmp>"]
    assert notation(build_up("tanár<n><sg><nom>", HUNGARIAN, gen, word="tanár")) == "/tanár/ → tanár"
    assert notation(build_up("szerelem<n><sg><nom>", HUNGARIAN, gen, word="szerelem")) == "/szerelem/ → szerelem"
