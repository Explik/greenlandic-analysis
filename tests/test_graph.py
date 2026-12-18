"""Tests for the breakdown graph (spine + alternative endings)."""
import pytest

from kal.breakdown import Stage, breakdown
from kal.fst import ANALYSER_PATH, KalFST
from kal.graph import (ALT_W, CARD_H, DROP, ROW_H, SPINE_W, add_label, alternatives, build_graph,
                       card_svg, card_width, filled_slots, free_layout, readings_label,
                       to_pyvis_html)


def width(n, widths=None):
    return (widths or {}).get(n.id, ALT_W if n.kind == "alt" else SPINE_W)


def assert_no_overlap(g, widths=None):
    """Nodes on the same line never overlap horizontally."""
    lines = {}
    for n in g.nodes:
        lines.setdefault(n.y, []).append(n)
    for ns in lines.values():
        ns.sort(key=lambda n: n.x)
        for a, b in zip(ns, ns[1:]):
            assert a.x + width(a, widths) / 2 <= b.x - width(b, widths) / 2, (a.surface, b.surface)

def assert_no_card_overlap(g, widths=None):
    """No two cards overlap anywhere (for the free-form layout)."""
    for i, a in enumerate(g.nodes):
        for b in g.nodes[i + 1:]:
            apart_x = abs(a.x - b.x) >= (width(a, widths) + width(b, widths)) / 2
            apart_y = abs(a.y - b.y) >= CARD_H
            assert apart_x or apart_y, (a.surface, b.surface)


needs_models = pytest.mark.skipif(not ANALYSER_PATH.exists(), reason="models not downloaded")

TEACH = "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Sg+2PlO+LU"
TEACH_WORD = "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+V+Ind+1Sg+2PlO"


@pytest.fixture(scope="module")
def fst():
    return KalFST()


@pytest.fixture(scope="module")
def teach_graph(fst):
    stages = breakdown(TEACH, fst, word="Ilinniartissavassilu")
    return stages, build_graph(stages, fst, ["person", "obj", "clitics"], word="Ilinniartissavassilu")


@needs_models
def test_spine_is_the_breakdown(teach_graph):
    stages, g = teach_graph
    assert [n.surface for n in g.spine] == [s.surface for s in stages]
    adds = [e for e in g.edges if e.kind == "add"]
    assert [e.label for e in adds] == ["+Ind+1Sg+2PlO", "+SSA", "+LU"]


@needs_models
def test_person_alternative(fst):
    alts = alternatives(TEACH_WORD, fst, ["person"])
    third = [a for a in alts if a.new == "3Sg"]
    assert third and third[0].surface == "ilinniartippaasi" and third[0].label == "1Sg → 3Sg"
    assert all(a.slot == "person" for a in alts)


@needs_models
def test_alternatives_generate_and_differ(fst, teach_graph):
    _, g = teach_graph
    for e in g.edges:
        if e.kind == "replace":
            src, dst = g.node(e.src), g.node(e.dst)
            assert fst.generate(dst.analysis)
            assert dst.surface.lower() != src.surface.lower()


@needs_models
def test_branch_final_only(fst):
    stages = breakdown(TEACH, fst)
    g = build_graph(stages, fst, ["person", "obj"], branch_final_only=True)
    assert {e.src for e in g.edges if e.kind == "replace"} == {stages[-1].surface.lower()}


@needs_models
def test_noun_slots(fst):
    analysis = fst.analyse("illu")[0][0]
    assert "person" not in filled_slots(analysis)
    alts = alternatives(analysis, fst, filled_slots(analysis))
    assert "illut" in [a.surface for a in alts]


@needs_models
def test_inner_noun_varies_final_verb(fst):
    analysis = fst.analyse("Nuummiippunga")[0][0]
    alts = alternatives(analysis, fst, ["person"])
    assert "Nuummiippoq" in [a.surface for a in alts]


@needs_models
def test_layout_spine_vertical_alternatives_horizontal(teach_graph):
    _, g = teach_graph
    spine = g.spine
    assert all(n.x == 0 for n in spine)
    assert [n.y for n in spine] == sorted({n.y for n in spine})
    rows = {n.id: n.y for n in spine}
    for e in g.edges:
        if e.kind == "replace":
            dst = g.node(e.dst)
            assert dst.x != 0 and dst.y == rows[e.src] + DROP
    assert {n.x > 0 for n in g.nodes if n.kind == "alt"} == {True, False}   # both sides
    assert_no_overlap(g)


# -- no models needed -----------------------------------------------------------

class FakeFST:
    FORMS = {
        "illu+N+Abs+Sg": "illu",
        "illu+N+Abs+Pl": "illut",
        "illu+N+Lok+Sg": "illumi",
    }

    def generate(self, analysis):
        return [self.FORMS[analysis]] if analysis in self.FORMS else []


def test_fake_graph_and_html():
    stages = [Stage("word", "illu", "illu+N+Abs+Sg", ["illu", "N", "Abs", "Sg"])]
    g = build_graph(stages, FakeFST(), ["number", "case"])
    assert sorted(n.surface for n in g.nodes) == ["illu", "illumi", "illut"]
    left, spine, right = sorted(g.nodes, key=lambda n: n.x)
    assert spine.x == 0 and left.x < 0 < right.x
    subtitles = {"illu": "house", "illut": "houses"}
    html = to_pyvis_html(g, {"illu": "a tooltip"}, subtitles=subtitles)
    assert html.count("data:image/svg+xml;base64,") == 3 and "a tooltip" in html
    # the real card widths are used for the layout
    widths = {n.id: card_width(n, subtitles.get(n.id, "")) for n in g.nodes}
    assert_no_overlap(g, widths)


def test_card_has_word_on_top_and_translation_below():
    from kal.graph import Node
    n = Node("ilinniartippassi", "Ilinniartippassi", "a", "word", 0)
    svg = card_svg(n, "I teach you & more", card_width(n, "I teach you & more"))
    top = svg.index(">Ilinniartippassi</text>")
    bottom = svg.index(">I teach you &amp; more</text>")
    assert top < bottom
    long = card_svg(n, "x" * 300, card_width(n, "x" * 300))
    assert "…" in long and "x" * 300 not in long


@needs_models
def test_readings_overlap(fst):
    word = "Ilinniartissavassilu"
    readings = [a for a, _ in fst.analyse(word)]
    assert len(readings) > 1
    spines = [breakdown(a, fst, word=word) for a in readings]
    g = build_graph(spines[0], fst, ["person", "obj"], word=word, other_readings=spines[1:])

    surfaces = [n.surface.lower() for n in g.nodes]
    assert len(surfaces) == len(set(surfaces))           # every word appears once
    final = g.node(word.lower())
    assert final.readings == list(range(len(spines)))    # all readings end in the same node
    assert len(final.analyses) == len(set(readings))
    for r, spine in enumerate(spines):                    # each path follows its breakdown
        assert [n.surface.lower() for n in g.path(r)] == [s.surface.lower() for s in spine]

    # steps shared by readings are one edge, labelled with each reading's morphemes
    step = g.edge("ilinniartip-", "ilinniartippassi")
    assert step and "+Ind+1Pl+2PlO" in step.label and "+Ind+1Sg+2PlO" in step.label

    # words only other readings reach sit in columns right of the main spine and its
    # alternatives, and have alternatives of their own
    main_right = max(n.x + width(n) / 2 for n in g.nodes if n.column == 0)
    others = [n for n in g.nodes if n.column > 0]
    assert others and all(n.x - width(n) / 2 > main_right for n in others)
    assert all(0 not in n.readings for n in others if n.kind != "alt")
    assert all(n.y == n.row * ROW_H for n in others if n.kind != "alt")
    other_alts = [n for n in others if n.kind == "alt"]
    assert other_alts and all(g.node(n.source).column == n.column for n in other_alts)
    assert any(e.src == "ilinniarpassi" and e.kind == "replace" for e in g.edges)
    assert_no_overlap(g)


@needs_models
def test_variation_chains(fst, teach_graph):
    _, g = teach_graph
    chain = [g.node(k) for k in ("ilinniartippaasi", "ilinniartissavaasi", "ilinniartissavaasilu")]
    assert all(chain)
    assert g.edge(chain[0].id, chain[1].id).kind == "chain"
    assert g.edge(chain[0].id, chain[1].id).label == "+SSA"
    assert g.edge(chain[1].id, chain[2].id).label == "+LU"
    assert len({n.x for n in chain}) == 1                 # one vertical lane
    surfaces = [n.surface.lower() for n in g.nodes]
    assert len(surfaces) == len(set(surfaces))            # still each word once
    for e in g.edges:
        if e.kind == "chain":
            assert g.node(e.src).kind == "alt"
    assert_no_overlap(g)


@needs_models
def test_variation_chains_off(fst):
    stages = breakdown(TEACH, fst, word="Ilinniartissavassilu")
    g = build_graph(stages, fst, ["person"], word="Ilinniartissavassilu", link_variations=False)
    assert not any(e.kind == "chain" for e in g.edges)


def test_readings_label():
    assert readings_label([2]) == "Reading 2"
    assert readings_label([1, 2]) == "Readings 1, 2"
    assert readings_label([4, 1, 2, 3, 6]) == "Readings 1–4, 6"


def test_fake_readings_merge():
    # two readings of "illut" (fake): the second reaches the same word via another stem
    a = [Stage("word", "illu", "illu+N+Abs+Sg", ["illu", "N", "Abs", "Sg"]),
         Stage("word", "illut", "illu+N+Abs+Pl", ["Pl"])]
    b = [Stage("stem", "x-", "x", ["x"]),
         Stage("word", "illut", "x+N+Abs+Pl", ["N", "Abs", "Pl"])]
    g = build_graph(a, FakeFST(), [], other_readings=[b])
    assert sorted(n.surface for n in g.nodes) == ["illu", "illut", "x-"]
    assert g.node("illut").readings == [0, 1]
    assert g.node("illut").analyses == ["illu+N+Abs+Pl", "x+N+Abs+Pl"]
    assert g.node("x-").column == 1 and g.node("illut").column == 0


def test_add_label():
    assert add_label(["SSA", "Der/vv"]) == "+SSA"
    assert add_label(["V", "Ind", "1Sg"]) == "+Ind+1Sg"
    assert add_label(["Gram/IV"]) == ""


@needs_models
@pytest.mark.parametrize("word", ["Ilinniartissavassilu", "illulugooq"])
def test_page_runs(word):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file("pages/2_Breakdown_map.py", default_timeout=120)
    at.query_params["lookup"] = word
    at.run()
    assert not at.exception
    assert at.multiselect[0].value
    # the forms table: one row per word on the map, ending in the word itself
    forms = at.dataframe[0].value
    assert len(forms) == forms["Form"].str.lower().nunique()
    assert forms.loc[forms["Role"] == "End", "Form"].str.lower().tolist() == [word.lower()]
    assert {"Stage", "Alternative"} <= set(forms["Role"])


# -- links between variations and the free-form layout ---------------------------

class FakeCaseFST(FakeFST):
    FORMS = {**FakeFST.FORMS, "illu+N+Ins+Sg": "illumik"}


def test_fake_mutation_links():
    stages = [Stage("word", "illu", "illu+N+Abs+Sg", ["illu", "N", "Abs", "Sg"])]
    g = build_graph(stages, FakeCaseFST(), ["number", "case"], link_mutations=True)
    links = [e for e in g.edges if e.kind == "link"]
    # illumi and illumik are both one case swap from illu, and one from each other;
    # illut (number) is two swaps from them, and mutations not on the map are dropped
    assert len(links) == 1 and {links[0].src, links[0].dst} == {"illumi", "illumik"}
    off = build_graph(stages, FakeCaseFST(), ["number", "case"])
    assert not any(e.kind == "link" for e in off.edges)


def test_fake_free_layout():
    a = [Stage("stem", "x-", "x", ["x"]),
         Stage("word", "illu", "illu+N+Abs+Sg", ["illu", "N", "Abs", "Sg"])]
    g = build_graph(a, FakeCaseFST(), ["number", "case"], link_mutations=True)
    assert g.starts == ["x-"] and g.ends == ["illu"]
    free_layout(g)
    start, end = g.node("x-"), g.node("illu")
    others = [n for n in g.nodes if n not in (start, end)]
    assert all(start.y < n.y < end.y for n in others)       # start on top, end at the bottom
    assert_no_card_overlap(g)
    html = to_pyvis_html(g, free=True)
    assert html.count("data:image/svg+xml;base64,") == len(g.nodes)


def test_start_and_end_marks():
    from kal.graph import Node
    n = Node("illu", "illu", "a", "word", 0)
    for mark, text in (("start", ">START<"), ("end", ">END<")):
        svg = card_svg(n, "house", card_width(n, "house", mark), mark)
        assert text in svg
    assert "START" not in card_svg(n, "house", card_width(n, "house"))
    assert card_width(n, "", "start") > card_width(n, "")


@needs_models
def test_mutation_links(fst):
    word = "Ilinniartissavassilu"
    stages = breakdown(TEACH, fst, word=word)
    g = build_graph(stages, fst, ["person", "obj"], word=word, link_mutations=True)
    links = [e for e in g.edges if e.kind == "link"]
    assert links
    pairs = [frozenset((e.src, e.dst)) for e in g.edges]
    assert len(pairs) == len(set(pairs))                  # each pair joined once
    for e in links:
        src, dst = g.node(e.src), g.node(e.dst)
        assert src.kind == "alt" and dst is not None       # only words already on the map
        assert dst.id in {a.surface.lower() for an in src.analyses
                          for a in alternatives(an, fst, ["person", "obj"])}
    # siblings of the same stage: object 3SgO <-> 3PlO
    assert g.edge("ilinniartippara", "ilinniartippakka").label == "3SgO → 3PlO"


@needs_models
def test_free_layout_real_word(fst):
    word = "Ilinniartissavassilu"
    readings = [a for a, _ in fst.analyse(word)]
    spines = [breakdown(a, fst, word=word) for a in readings]
    g = build_graph(spines[0], fst, ["person", "obj", "clitics"], word=word,
                    other_readings=spines[1:], link_mutations=True)
    free_layout(g)
    assert g.ends == [word.lower()]
    top = max(g.node(k).y for k in g.starts)
    bottom = g.node(word.lower()).y
    assert all(top < n.y < bottom for n in g.nodes if n.id not in g.starts + g.ends)
    assert_no_card_overlap(g)
