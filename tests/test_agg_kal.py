"""Greenlandic in the endings builder: steps from kal.breakdown, endings from kal.underlying."""
import pytest

from agg import kal as K
from agg.build import Step, build_up, supported
from agg.profiles import GREENLANDIC, LANGUAGES
from agg.translate import source_text
from kal import underlying as U

FORMS = {
    "QAR+Der/nv": ["-qar", "+iqar"],
    "TIP+Der/vv": ["+tit", "-tit"],
    "SSA+Der/vv": ["-ssa"],
    "V+Ind+3Sg": ["+ivuq", "+vuq", "+puq"],
    "V+Ind+1Pl+2PlO": ["+vassi"],
    "N+Abs+Sg": ["", "+i"],
    "LU": ["=lu"],
}

GEN = {
    "ateq+N+Abs+Sg": ["ateq"],
    "ateq+QAR+Der/nv+Gram/IV+V+Ind+3Sg": ["ateqarpoq"],
    "ilinniar+Gram/IV+V+Ind+3Sg": ["ilinniarpoq"],
    "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+V+Ind+3Sg+3SgO": ["ilinniartippaa"],
    "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+V+Ind+1Pl+2PlO": ["ilinniartippassi"],
    "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO": ["ilinniartissavassi"],
    "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO+LU": ["ilinniartissavassilu"],
}


class FakeFst:
    def generate(self, analysis):
        return GEN.get(analysis, [])

    def analyse(self, word):
        return []


@pytest.fixture
def table(monkeypatch):
    monkeypatch.setattr(U, "table", lambda path=None: FORMS)


def test_greenlandic_is_registered():
    assert LANGUAGES["kal"] is GREENLANDIC
    assert GREENLANDIC.engine == "giella" and GREENLANDIC.translate_code == "kl"
    assert supported("anything+N+Abs+Sg", GREENLANDIC)


def test_root_step_then_derivation_then_ending(table):
    steps = build_up("ateq+QAR+Der/nv+Gram/IV+V+Ind+3Sg", GREENLANDIC, FakeFst(), word="ateqarpoq")
    assert [s.form for s in steps] == ["ateq", "ateqar-", "ateqarpoq"]
    assert [s.notation for s in steps] == ["", "-QAR", "{+vuq}"]
    assert [s.ending for s in steps] == ["", "-ar-", "-poq"]
    assert steps[0].status == "lemma"
    assert all(s.status == "verified" for s in steps[1:])
    assert steps[1].citation == "ateqarpoq" and steps[1].kind == "stem"
    assert "root" not in steps[1].gloss                  # the root has its own step
    assert K.summary(steps) == "/ateq -QAR {+vuq}/ → ateqarpoq"


def test_affix_before_an_earlier_ending_and_clitic(table):
    a = "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO+LU"
    steps = build_up(a, GREENLANDIC, FakeFst(), word="ilinniartissavassilu")
    assert [s.form for s in steps] == ["ilinniar-", "ilinniartip-", "ilinniartippassi",
                                       "ilinniartissavassi", "ilinniartissavassilu"]
    # -SSA goes in before {+vassi}: only the new morpheme is that step's ending
    assert [s.notation for s in steps] == ["", "+TIP", "{+vassi}", "-SSA", "+LU"]
    assert steps[0].citation == "ilinniarpoq"
    # the learner line follows the word's written order, not the order of the steps
    assert K.summary(steps) == "/ilinniar +TIP -SSA {+vassi} +LU/ → ilinniartissavassilu"


def test_without_the_table_the_steps_still_build(monkeypatch):
    monkeypatch.setattr(U, "table", lambda path=None: None)
    steps = build_up("ateq+QAR+Der/nv+Gram/IV+V+Ind+3Sg", GREENLANDIC, FakeFst(), word="ateqarpoq")
    assert [s.form for s in steps] == ["ateq", "ateqar-", "ateqarpoq"]
    assert all(s.notation == "" for s in steps)
    assert [s.status for s in steps[1:]] == ["generated", "generated"]
    assert K.summary(steps) == "/ateq/ → ateqarpoq"


def test_new_morphs_is_a_multiset_difference():
    m = lambda kind, tags, label: U.Morph(kind, tags, "+", "", label)
    root, ssa, infl = m("root", "", "x"), m("der", "SSA+Der/vv", "-SSA"), m("infl", "V+Ind", "{+vuq}")
    assert K._new_morphs([root, infl], [root, ssa, infl]) == [ssa]


def test_stems_are_translated_through_their_citation():
    assert source_text(Step("ateqar-", "a", citation="ateqarpoq")) == "ateqarpoq"
    assert source_text(Step("ateqar-", "a")) == "ateqar"


def test_root_step_matches_the_words_case(table):
    steps = build_up("ateq+QAR+Der/nv+Gram/IV+V+Ind+3Sg", GREENLANDIC, FakeFst(), word="Ateqarpoq")
    assert steps[0].form == "Ateq"


MIU_GEN = {
    "Ivittuut+Prop+N+Abs+Sg": ["Ivittuut"],
    "Ivittuut+Prop+MIU+Der/nn+N+Abs+Sg": ["Ivittoormiu"],
    "Ivittuut+Prop+MIU+Der/nn+U+Der/nv+Gram/IV+V+Ind+3Sg": ["Ivittoormiuuvoq"],
}


class MiuFst(FakeFst):
    def generate(self, analysis):
        return MIU_GEN.get(analysis, [])


def test_derived_stem_before_the_first_word_is_kept(monkeypatch):
    # Ivittoormiu- cannot take the verb ending, but it is still its own step
    monkeypatch.setattr(U, "table", lambda path=None: {**FORMS, "MIU+Der/nn": ["+miu"], "U+Der/nv": ["-u"]})
    a = "Ivittuut+Prop+MIU+Der/nn+U+Der/nv+Gram/IV+V+Ind+3Sg"
    steps = build_up(a, GREENLANDIC, MiuFst(), word="Ivittoormiuuvoq")
    assert [s.form for s in steps] == ["Ivittuut-", "Ivittoormiu-", "Ivittoormiuu-", "Ivittoormiuuvoq"]
    assert [s.notation for s in steps] == ["", "+MIU", "-U", "{+vuq}"]
