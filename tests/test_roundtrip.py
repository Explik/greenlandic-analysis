"""Round-trip tests: analyse -> parse -> assemble -> generate."""
import pytest

from kal.fst import KalFST, ANALYSER_PATH
from kal.tags import assemble, parse

pytestmark = pytest.mark.skipif(not ANALYSER_PATH.exists(), reason="models not downloaded")

WORDS = [
    "Ilinniartissavassilu", "illu", "illumi", "takuaa", "nerivoq", "neriniarpoq",
    "neritariaqarpoq", "nerinngilaq", "illuttaaq", "illunik", "Kalaallit",
    "illumiaasiit", "nerivorluunniimmi", "illulissaaq", "Nuummi", "qimmeq",
]


@pytest.fixture(scope="module")
def fst():
    return KalFST()


@pytest.mark.parametrize("word", WORDS)
def test_parse_assemble_roundtrip(fst, word):
    readings = fst.analyse(word)
    assert readings, f"no analysis for {word}"
    for analysis, _ in readings:
        assert assemble(parse(analysis)) == analysis


@pytest.mark.parametrize("word", WORDS)
def test_generation_recovers_word(fst, word):
    readings = fst.analyse(word)
    assert any(word.lower() in fst.generate(a) for a, _ in readings)


def test_example_from_oqaasileriffik(fst):
    readings = [a for a, _ in fst.analyse("Ilinniartissavassilu")]
    assert "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO+LU" in readings
    a = parse(readings[0])
    assert a.root.form == "ilinniar" and [d.form for d in a.derivations] == ["TIP", "SSA"]
    assert (a.pos, a.mood, a.person, a.obj, a.clitics) == ("V", "Ind", "1Pl", "2PlO", ["LU"])


def test_noun_case_change(fst):
    a = parse("illu+N+Lok+Sg")
    a.case = "Abl"
    assert "illumit" in fst.generate(assemble(a))
