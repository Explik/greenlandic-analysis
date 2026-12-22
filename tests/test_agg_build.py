"""Build-up of words one ending at a time, with a fake generator."""
from agg.build import build_up, ending, notation, parse, supported
from agg.profiles import GEORGIAN, HUNGARIAN, MONGOLIAN


class FakeMorph:
    def __init__(self, table):
        self.table = table

    def generate(self, analysis):
        return self.table.get(analysis, [])

    def analyse(self, word):
        return []


def forms(steps):
    return [s.form for s in steps]


def test_parse_splits_head_tags_and_joined_units():
    p = parse("სახლი<n><pl><dat>+ში<post>", GEORGIAN)
    assert (p.lemma, p.head, p.tags, p.joined) == ("სახლი", ["<n>"], ["<pl>", "<dat>"], ["ში<post>"])
    p = parse("яв<v><iv><past>", MONGOLIAN)
    assert p.head == ["<v>", "<iv>"] and p.tags == ["<past>"]


def test_ending_extends_or_replaces():
    assert ending("гэр", "гэрээс") == ("-ээс", False)
    assert ending("házak", "házaim") == ("-k → -im", False)
    assert ending("სახლი", "სახლები", strip="ი") == ("-ები", True)
    assert ending("სახლი", "სახლის", strip="ი") == ("-ს", False)


def test_hungarian_endings_follow_written_order():
    # analysis order is pl, ine, px1sg; written order is pl, px1sg, ine
    gen = FakeMorph({
        "ház<n><sg><nom>": ["ház"],
        "ház<n><pl><nom>": ["házak"],
        "ház<n><pl><nom><px1sg>": ["házaim"],
        "ház<n><pl><ine><px1sg>": ["házaimban"],
    })
    steps = build_up("ház<n><pl><ine><px1sg>", HUNGARIAN, gen, word="házaimban")
    # plural + possessor are one Hungarian ending (the possessed plural -aim)
    assert forms(steps) == ["ház", "házaim", "házaimban"]
    assert [s.tags_added for s in steps] == [[], ["<pl>", "<px1sg>"], ["<ine>"]]
    assert [s.ending for s in steps] == ["", "-aim", "-ban"]
    assert steps[1].gloss == "plural; my" and steps[2].gloss == "inessive: in"


def test_tag_that_does_not_generate_joins_the_next_step():
    gen = FakeMorph({
        "гэр<n><nom>": ["гэр"],
        "гэр<n><abl><refl>": ["гэрээсээ"],
    })
    steps = build_up("гэр<n><abl><refl>", MONGOLIAN, gen)
    assert forms(steps) == ["гэр", "гэрээсээ"]
    assert steps[1].tags_added == ["<abl>", "<refl>"]


def test_invisible_last_tag_is_merged_into_the_last_step():
    gen = FakeMorph({
        "гэр<n><nom>": ["гэр"],
        "гэр<n><pl><nom>": ["гэрүүд"],
        "гэр<n><pl><abl>": ["гэрүүдээс"],
        "гэр<n><pl><abl><px>": ["гэрүүдээс"],     # same form: no visible ending
    })
    steps = build_up("гэр<n><pl><abl><px>", MONGOLIAN, gen, word="гэрүүдээс")
    assert forms(steps) == ["гэр", "гэрүүд", "гэрүүдээс"]
    assert steps[-1].tags_added == ["<abl>", "<px>"]


def test_stem_and_anchor_for_verbs():
    # the bare verb does not generate: a stem row, then the finite ending, then the case
    gen = FakeMorph({
        "яв<v><iv><ger_prf><nom>": ["явсан"],
        "яв<v><iv><ger_prf><abl>": ["явснаас"],
    })
    steps = build_up("яв<v><iv><ger_prf><abl>", MONGOLIAN, gen)
    assert forms(steps) == ["яв-", "явсан", "явснаас"]
    assert steps[0].kind == "stem"
    assert steps[1].tags_added == ["<ger_prf>"] and steps[2].tags_added == ["<abl>"]


def test_mongolian_cooperative_comes_before_the_tense_ending():
    # the anchor brings the tense in first (байна); the cooperative stem is shown before it instead
    gen = FakeMorph({
        "бай<v><iv><aor>": ["байна"],
        "бай<v><iv><coop><aor>": ["байцгаана"],
        "бай<v><iv><coop><aor>+уу<qst>": ["байцгаана уу"],
    })
    steps = build_up("бай<v><iv><coop><aor>+уу<qst>", MONGOLIAN, gen, word="байцгаана уу")
    assert forms(steps) == ["бай-", "байцгаа-", "байцгаана", "байцгаана уу"]
    assert steps[1].kind == "stem" and steps[1].tags_added == ["<coop>"]
    assert steps[2].tags_added == ["<aor>"]
    assert notation(steps) == "/бай +цгаа +на + уу/ → байцгаана уу"
    assert steps[3].gloss == "question particle уу"


def test_mongolian_cooperative_with_a_case_ending():
    gen = FakeMorph({
        "яв<v><iv><ger><nom>": ["явах"],
        "яв<v><iv><coop><ger><nom>": ["явцгаах"],
        "яв<v><iv><coop><ger><dat>": ["явцгаахад"],
    })
    steps = build_up("яв<v><iv><coop><ger><dat>", MONGOLIAN, gen)
    assert forms(steps) == ["яв-", "явцгаа-", "явцгаах", "явцгаахад"]
    assert [s.notation for s in steps[1:]] == ["+цгаа", "+х", "+ад"]


def test_georgian_default_ending_and_postposition():
    gen = FakeMorph({
        "სახლი<n><nom>": ["სახლი"],
        "სახლი<n><pl><nom>": ["სახლები"],
        "სახლი<n><pl><dat>": ["სახლებს"],
        "სახლი<n><pl><dat>+ში<post>": ["სახლებში"],
    })
    steps = build_up("სახლი<n><pl><dat>+ში<post>", GEORGIAN, gen, word="სახლებში")
    assert forms(steps) == ["სახლი", "სახლები", "სახლებს", "სახლებში"]
    assert steps[0].note == "stem სახლ- + nom -ი"
    assert steps[1].ending == "-ები" and "replaces the default ending -ი" in steps[1].note
    assert steps[2].ending == "-ს"
    assert steps[3].ending == "-ს → -ში"
    assert steps[3].gloss == "postposition -ში: in, into"


def test_georgian_supports_nouns_and_verbs():
    assert supported("სახლი<n><nom>", GEORGIAN)
    assert supported("დაწერა<v><tv><pres><ind><p3><sg>", GEORGIAN)
    assert not supported("5<num>", GEORGIAN)
    assert supported("яв<v><iv><past>", MONGOLIAN)


def test_affix_prefix_infix_and_replaced_marker():
    from agg.build import affix
    assert affix("წერ", "ვწერ") == ("ვ-", "ვ-")
    assert affix("დაწერ", "დავწერ") == ("-ვ-", "ვ-")                           # after the preverb
    assert affix("დაწერ", "დავწერთ") == ("-ვ- … -თ", "ვ-…-თ")
    assert affix("გაგიკეთებია", "გამიკეთებია") == ("-გ- → -მ-", "±მ-")
    assert affix("დაგეწეროს", "დაეწეროს") == ("-გ- → ∅", "±∅")
    assert affix("გაგეკეთებინა", "გაეკეთებინათ") == ("-გ- → ∅ … -თ", "±∅…-თ")
    assert affix("დაწერ", "დაწერს") is None                                     # a plain suffix
    assert affix("დაწერე", "დაწერა") is None                                    # a replaced ending


_WRITE = {
    "დაწერა<v><tv><fut><ind><p2><sg>": ["დაწერ"],
    "დაწერა<v><tv><fut><ind><p1><sg>": ["დავწერ"],
    "დაწერა<v><tv><fut><ind><p1><pl>": ["დავწერთ"],
    "დაწერა<v><tv><fut><ind><p3><sg>": ["დაწერს"],
    "დაწერა<v><tv><fut><ind><p3><pl>": ["დაწერენ"],
}


def test_georgian_verb_starts_from_the_bare_form():
    steps = build_up("დაწერა<v><tv><fut><ind><p1><pl>", GEORGIAN, FakeMorph(_WRITE), word="დავწერთ")
    assert forms(steps) == ["დაწერ", "დავწერ", "დავწერთ"]
    assert steps[0].note.startswith("future of დაწერა (dictionary form)")
    assert [s.ending for s in steps[1:]] == ["-ვ-", "-თ"]
    assert [s.gloss for s in steps[1:]] == ["1st person", "plural"]
    assert steps[1].note == "the person prefix ვ- goes after the preverb და-"
    assert notation(steps) == "/დაწერ ვ- +თ/ → დავწერთ"


def test_georgian_third_plural_is_one_ending():
    steps = build_up("დაწერა<v><tv><fut><ind><p3><pl>", GEORGIAN, FakeMorph(_WRITE), word="დაწერენ")
    assert forms(steps) == ["დაწერ", "დაწერენ"]
    assert steps[1].tags_added == ["<p3>", "<pl>"] and steps[1].ending == "-ენ"


def test_georgian_nouns_keep_suffix_endings():
    # the noun steps must not be read as infixes (სახლი → სახლები is not -ებ-)
    gen = FakeMorph({"სახლი<n><nom>": ["სახლი"], "სახლი<n><pl><nom>": ["სახლები"]})
    steps = build_up("სახლი<n><pl><nom>", GEORGIAN, gen)
    assert steps[1].ending == "-ები" and steps[1].notation == "-ები"


def test_final_form_prefers_the_input_word():
    gen = FakeMorph({"x<n><sg><nom>": ["x"], "x<n><pl><nom>": ["xa", "xb"]})
    steps = build_up("x<n><pl><nom>", HUNGARIAN, gen, word="xb")
    assert steps[-1].form == "xb"


def test_notation_plus_minus_and_plus_minus():
    from agg.build import notation, notation_ending
    assert notation_ending("ház", "házak", HUNGARIAN, ["<pl>"]) == "+ak"
    assert notation_ending("házak", "házaim", HUNGARIAN, ["<px1sg>"]) == "-im"      # eats the k
    assert notation_ending("bot", "bottal", HUNGARIAN, ["<ins>"]) == "±val"         # assimilation
    assert notation_ending("ház", "házzal", HUNGARIAN, ["<ins>"]) == "±val"
    assert notation_ending("kéz", "kézzel", HUNGARIAN, ["<ins>"]) == "±vel"
    assert notation_ending("alma", "almák", HUNGARIAN, ["<pl>"]) == "+k"            # lengthening
    assert notation_ending("kéz", "kezek", HUNGARIAN, ["<pl>"]) == "+ek"            # shortening
    assert notation_ending("ló", "lovat", HUNGARIAN, ["<acc>"]) == "+at"            # v-stem
    assert notation_ending("სახლი", "სახლები", GEORGIAN, ["<pl>"], strip="ი") == "-ები"
    assert notation_ending("гэр", "гэрээс", MONGOLIAN, ["<abl>"]) == "+ээс"
    gen = FakeMorph({
        "ház<n><sg><nom>": ["ház"],
        "ház<n><pl><nom>": ["házak"],
        "ház<n><pl><nom><px1sg>": ["házaim"],
        "ház<n><pl><ine><px1sg>": ["házaimban"],
    })
    steps = build_up("ház<n><pl><ine><px1sg>", HUNGARIAN, gen, word="házaimban")
    assert notation(steps) == "/ház +aim +ban/ → házaimban"


def test_mongolian_contrast_flips_polarity():
    from agg.khk import contrast
    assert contrast("яв<v><iv><past><neg>") == ("Positive", "яв<v><iv><past>")
    assert contrast("яв<v><iv><past>") == ("Negative", "яв<v><iv><past><neg>")
    assert contrast("яв<v><iv><ger_prf><nom>") == ("Negative", "яв<v><iv><past><neg>")   # явсан
    assert contrast("бай<v><iv><coop><aor>") == ("Negative", "бай<v><iv><coop><aor><neg>")
    assert contrast("яв<v><iv><vol>") is None                  # no negative voluntative
    assert contrast("гэр<n><abl>") is None
    assert contrast("бай<v><iv><aor>+уу<qst>") is None
