"""Build-up of words one ending at a time, with a fake generator."""
from agg.build import build_up, ending, parse, supported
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
    assert forms(steps) == ["ház", "házak", "házaim", "házaimban"]
    assert [s.tags_added for s in steps] == [[], ["<pl>"], ["<px1sg>"], ["<ine>"]]
    assert [s.ending for s in steps] == ["", "-ak", "-k → -im", "-ban"]
    assert steps[1].gloss == "plural" and steps[3].gloss == "inessive: in"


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
        "olvas<vblex><pri><p3><sg>": ["olvas"],
        "olvas<vblex><past><p3><sg>": ["olvasott"],
        "olvas<vblex><past><p1><sg>": ["olvastam"],
        "olvas<vblex><past><def><p1><sg>": ["olvastam"],
    })
    steps = build_up("olvas<vblex><past><def><p1><sg>", HUNGARIAN, gen, word="olvastam")
    assert forms(steps) == ["olvas", "olvasott", "olvastam"]
    assert steps[-1].tags_added == ["<p1>", "<def>"]


def test_stem_and_anchor_for_verbs():
    # the bare verb does not generate: a stem row, then the finite ending, then derivations
    gen = FakeMorph({
        "яв<v><iv><past>": ["явсан"],
        "яв<v><iv><caus><past>": ["явуулсан"],
    })
    steps = build_up("яв<v><iv><caus><past>", MONGOLIAN, gen)
    assert forms(steps) == ["яв-", "явсан", "явуулсан"]
    assert steps[0].kind == "stem"
    assert steps[1].tags_added == ["<past>"] and steps[2].tags_added == ["<caus>"]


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


def test_georgian_supports_nouns_only():
    assert supported("სახლი<n><nom>", GEORGIAN)
    assert not supported("წერა<v><tv><pres><p3><sg>", GEORGIAN)
    assert supported("яв<v><iv><past>", MONGOLIAN)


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
    assert notation(steps) == "/ház +ak -im +ban/ → házaimban"
