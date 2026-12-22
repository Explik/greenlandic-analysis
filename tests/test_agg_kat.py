"""Georgian verb hooks for the endings builder."""
from agg.build import Step
from agg.kat import adjust, explain, screeve


def test_screeve_names():
    assert screeve("დაწერა<v><tv><fut><ind><p2><sg>") == "future"
    assert screeve("დაწერა<v><tv><pres><sub><p1><pl>") == "present subjunctive"
    assert screeve("დაწერა<v><tv><plu><p3><sg>") == "pluperfect"


def test_adjust_drops_the_masdar_and_notes_inversion():
    steps = [
        Step("დაწერა-", "დაწერა<v><tv>", kind="stem", status="lemma"),
        Step("დაგიწერია", "დაწერა<v><tv><perf><ind><p2><sg>", ["<perf>", "<ind>"]),
        Step("დამიწერია", "დაწერა<v><tv><perf><ind><p1><sg>", ["<p1>"]),
    ]
    out = adjust(steps)
    assert [s.form for s in out] == ["დაგიწერია", "დამიწერია"]
    assert out[0].note.startswith("perfect of დაწერა (dictionary form)")
    assert "marked like an object" in out[0].note


def test_adjust_merges_third_plural():
    steps = [
        Step("აკეთებ", "გაკეთება<v><tv><pres><ind><p2><sg>"),
        Step("აკეთებს", "გაკეთება<v><tv><pres><ind><p3><sg>", ["<p3>"]),
        Step("აკეთებენ", "გაკეთება<v><tv><pres><ind><p3><pl>", ["<pl>"]),
    ]
    out = adjust(steps)
    assert [s.form for s in out] == ["აკეთებ", "აკეთებენ"]
    assert out[1].tags_added == ["<p3>", "<pl>"]
    assert out[1].analysis.endswith("<p3><pl>")


def test_adjust_leaves_nouns_alone():
    steps = [Step("სახლი", "სახლი<n><nom>"), Step("სახლები", "სახლი<n><pl><nom>", ["<pl>"])]
    assert adjust(steps) == steps


def test_explain_preverb():
    assert explain("დაწერ", "დავწერ", ["<p1>"]) == "the person prefix ვ- goes after the preverb და-"
    assert explain("აკეთებ", "ვაკეთებ", ["<p1>"]) == ""          # no preverb in the present
    assert explain("დაწერ", "დაწერთ", ["<pl>"]) == ""
