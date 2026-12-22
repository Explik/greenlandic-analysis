"""Tests for the underlying-form notation (ateq-QAR{+vuq} ⟹ ateqarpoq) and its lexc builder."""
import json

import pytest

from kal import underlying as U
from kal.fst import ANALYSER_PATH, KalFST
from scripts.build_underlying import build_table, join_pieces, normalise_lower, parse_lexc

needs_data = pytest.mark.skipif(not (ANALYSER_PATH.exists() and U.UNDERLYING_PATH.exists()),
                                reason="models or underlying.json not built")

# --------------------------------------------------------------------------
# Builder (lexc -> table), on inline snippets
# --------------------------------------------------------------------------

LEXC = r"""
LEXICON nouns_ateq
+QAR+Der/nv:^T%>qar intransitive_inflections ; ! truncative
+MIU+Der/nn:miu tp ;
+U+Der/nv+Err/Sub:%>uu intransitive_inflections ; ! error form: skipped

LEXICON tp
< "@U.Num.Sg@" > tp_infl ;

LEXICON tp_infl
+N+Abs+Sg: K ;
+N+Lok+Sg:^T%<mi K ;

LEXICON intransitive_inflections
< "@D.negation.ON@" > Ind_itr ;

LEXICON Ind_itr
+V+Ind:%<v2u verb_itr_pers_num ;

LEXICON verb_itr_pers_num
+1Sg:%<nga K ;
+3Sg:%<q K ;

LEXICON K
 # ;
+LU:^CLITlu # ;
+GUUQ:^CLITg2ooq # ;
"""


def test_parse_lexc_entries_and_comments():
    lex = parse_lexc(LEXC)
    assert lex["nouns_ateq"][0].upper == "+QAR+Der/nv"
    assert lex["nouns_ateq"][0].lower == "^T%>qar"
    assert lex["nouns_ateq"][0].cont == "intransitive_inflections"
    assert lex["tp"][0].cont == "tp_infl" and lex["tp"][0].upper == ""     # < regex > = epsilon
    assert lex["K"][0].cont == "#"


def test_normalise_lower_boundaries_and_spelling():
    assert normalise_lower("^T%>qar") == ("-", "qar")
    assert normalise_lower("miu") == ("+", "miu")
    assert normalise_lower("^CLITg2ooq") == ("=", "guuq")
    assert normalise_lower("^VT%<ujunga") == ("÷", "ujuŋa")
    assert normalise_lower("%<c2mat") == ("+", "mmat")
    assert normalise_lower("^T%>ler") == ("-", "lir")


def test_join_pieces_merges_one_ending():
    assert join_pieces(["%<v2u", "%<q"]) == ("+", "vuq")
    assert join_pieces(["%<v2u", "%<nga"]) == ("+", "vuŋa")


def test_build_table_walks_continuations():
    table = build_table({"x.lexc": LEXC})
    assert table["QAR+Der/nv"] == ["-qar"]
    assert table["MIU+Der/nn"] == ["+miu"]
    assert table["V+Ind+3Sg"] == ["+vuq"]
    assert table["V+Ind+1Sg"] == ["+vuŋa"]
    assert table["N+Lok+Sg"] == ["-mi"]
    assert table["N+Abs+Sg"] == [""]
    assert table["LU"] == ["=lu"]
    assert "U+Der/nv" not in table                      # Err/ entries are left out


# --------------------------------------------------------------------------
# Runtime, on a small table
# --------------------------------------------------------------------------

@pytest.fixture()
def small_table(tmp_path):
    path = tmp_path / "underlying.json"
    path.write_text(json.dumps({"forms": {
        "QAR+Der/nv": ["-qar", "+iqar"],
        "U+Der/nv": ["-u"],
        "MIU+Der/nn": ["+miu"],
        "V+Ind+3Sg": ["+ivuq", "+vuq", "+puq"],
        "V+Ind+3Sg+3SgO": ["+vaa", "÷uaa"],
        "N+Abs+Sg": ["", "+i"],
        "N+Lok+Sg": ["+mi", "-mi"],
        "LU": ["=lu"],
    }}, ensure_ascii=False), encoding="utf8")
    return path


def test_phonemic_spelling():
    assert U.phonemic("ateq") == "atiq"
    assert U.phonemic("Ilinniartippoq") == "ilinniartippuq"
    assert U.phonemic("nerinngilaq") == "niriŋŋilaq"
    assert U.phonemic("ateqar-") == "atiqar"


def test_attach_applies_boundaries():
    assert U.attach("atiq", "-", "qar") == "atiqar"
    assert U.attach("atiq", "+", "miu") == "atiqmiu"
    assert U.attach("atiqmiu", "-", "mi") == "atiqmiumi"
    assert U.attach("kalaaliq", "÷", "lit") == "kalaallit"


def test_morpheme_groups_drop_annotation_tags():
    root, groups = U.morpheme_groups("ateq+QAR+Der/nv+Gram/IV+Gram/IV+V+Ind+3Sg+LU")
    assert root == "ateq"
    assert groups == [["QAR", "Der/nv"], ["V", "Ind", "3Sg"], ["LU"]]


def test_allomorph_closest_to_word_and_assimilation_forgiven(small_table):
    u = U.underlying("ateq+QAR+Der/nv+Gram/IV+V+Ind+3Sg", "ateqarpoq", path=small_table)
    assert u.text == "ateq-QAR{+vuq} ⟹ ateqarpoq"        # +vuq beats +puq: v ~ p is assimilation
    assert u.verified


def test_derivation_sign_is_its_most_frequent_form():
    # the table lists forms most frequent first; clitic "=" counts as additive
    assert U.morpheme_sign(["-qar", "+iqar"]) == "-"
    assert U.morpheme_sign(["=lu", "+lu"]) == "+"
    assert U.morpheme_sign(None) == "?"


def test_v_deletion_keeps_canonical_ending(small_table):
    u = U.underlying("taku+Gram/TV+V+Ind+3Sg+3SgO", "takuaa", path=small_table)
    assert u.notation == "taku{+vaa}"


def test_ending_decided_by_stem_gets_plus_minus(small_table):
    u = U.underlying("ateq+MIU+Der/nn+N+Lok+Sg", "atermiumi", path=small_table)
    assert u.text == "ateq+MIU{±mi} ⟹ atermiumi"


def test_zero_ending_and_bare_word_class_left_out(small_table):
    assert U.underlying("ateq+MIU+Der/nn+N+Abs+Sg", "atermiu", path=small_table).notation == "ateq+MIU"
    assert U.underlying("Qaqortoq+Prop+MIU+Der/nn+N+Abs+Sg", "Qaqortormiu",
                        path=small_table).notation == "Qaqortoq+MIU"


def test_clitic_written_as_signed_tag(small_table):
    u = U.underlying("ateq+QAR+Der/nv+Gram/IV+V+Ind+3Sg+LU", "ateqarporlu", path=small_table)
    assert u.notation == "ateq-QAR{+vuq}+LU"


def test_unknown_morpheme_is_marked_and_unverified(small_table):
    u = U.underlying("ateq+NIAR+Der/vv+V+Ind+3Sg", "ateniarpoq", path=small_table)
    assert "?NIAR" in u.notation
    assert not u.verified


def test_stem_notation(small_table):
    u = U.underlying("ateq+QAR+Der/nv+Gram/IV", "ateqar-", stem=True, path=small_table)
    assert u.text == "ateq-QAR ⟹ ateqar-"


def test_missing_table_gives_none(tmp_path):
    assert U.underlying("ateq+N+Abs+Sg", "ateq", path=tmp_path / "missing.json") is None


# --------------------------------------------------------------------------
# The real table (giella-kal lexicons) and transducers
# --------------------------------------------------------------------------

GOLDEN = [  # the learner-grammar examples for ateq 'name'
    ("atermiu", "ateq+MIU+Der/nn+N+Abs+Sg", "ateq+MIU ⟹ atermiu"),
    ("atermiumi", "ateq+MIU+Der/nn+N+Lok+Sg", "ateq+MIU{±mi} ⟹ atermiumi"),
    ("atermiumik", "ateq+MIU+Der/nn+N+Ins+Sg", "ateq+MIU{±mik} ⟹ atermiumik"),
    ("ateqarpunga", "ateq+QAR+Der/nv+Gram/IV+Gram/IV+V+Ind+1Sg", "ateq-QAR{+vuŋa} ⟹ ateqarpunga"),
    ("ateqarpoq", "ateq+QAR+Der/nv+Gram/IV+Gram/IV+V+Ind+3Sg", "ateq-QAR{+vuq} ⟹ ateqarpoq"),
    ("atiuvunga", "ateq+U+Der/nv+Gram/IV+V+Ind+1Sg", "ateq-U{+vuŋa} ⟹ atiuvunga"),
    ("atiuvoq", "ateq+U+Der/nv+Gram/IV+V+Ind+3Sg", "ateq-U{+vuq} ⟹ atiuvoq"),
    ("Qaqortormiu", "Qaqortoq+Prop+MIU+Der/nn+N+Abs+Sg", "Qaqortoq+MIU ⟹ Qaqortormiu"),
    ("Qaqortuuvoq", "Qaqortoq+Prop+U+Der/nv+Gram/IV+V+Ind+3Sg", "Qaqortoq-U{+vuq} ⟹ Qaqortuuvoq"),
]


@pytest.fixture(scope="module")
def fst():
    return KalFST()


@needs_data
@pytest.mark.parametrize("word,analysis,expected", GOLDEN)
def test_golden_examples(fst, word, analysis, expected):
    assert word in fst.generate(analysis)
    u = U.underlying(analysis, word)
    assert u.text == expected
    assert u.verified


@needs_data
def test_breakdown_stages_are_verified(fst):
    from kal.breakdown import breakdown
    analysis = "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO+LU"
    texts = [U.underlying(s.analysis, s.surface, stem=s.kind == "stem")
             for s in breakdown(analysis, fst, word="Ilinniartissavassilu")]
    assert all(t.verified for t in texts)
    assert texts[-1].notation == "ilinniar+TIP-SSA{+vassi}+LU"
