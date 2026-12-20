"""Tests for the stage-by-stage breakdown and the translation client."""
from unittest import mock

import pytest

from kal import translate as tr
from kal.breakdown import breakdown, describe, verb_stem_from_citation
from kal.fst import ANALYSER_PATH, KalFST

needs_models = pytest.mark.skipif(not ANALYSER_PATH.exists(), reason="models not downloaded")

TEACH = "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Sg+2PlO+LU"


@pytest.fixture(scope="module")
def fst():
    return KalFST()


def surfaces(stages):
    return [s.surface for s in stages]


@needs_models
def test_user_example(fst):
    stages = breakdown(TEACH, fst, word="Ilinniartissavassilu")
    assert surfaces(stages) == ["Ilinniartip-", "Ilinniartippassi", "Ilinniartissavassi", "Ilinniartissavassilu"]
    assert [s.kind for s in stages] == ["stem", "word", "word", "clitic"]
    assert stages[0].citation == "ilinniartippaa"
    assert "TIP" in stages[0].added and "SSA" in stages[2].added and stages[3].added == ["LU"]
    assert stages[-1].analysis == TEACH


@needs_models
def test_show_all_stems_includes_root(fst):
    stages = breakdown(TEACH, fst, word="ilinniartissavassilu", show_all_stems=True)
    assert surfaces(stages)[:2] == ["ilinniar-", "ilinniartip-"]


@needs_models
@pytest.mark.parametrize("word, expected", [
    ("sulisinnaanngilaq", ["suli-", "sulivoq", "sulisinnaavoq", "sulisinnaanngilaq"]),
    ("illulugooq", ["illu", "illulu", "illulugooq"]),
    ("Nuummiippunga", ["Nuummi", "Nuummiippunga"]),
    ("illu", ["illu"]),
    ("najugaqarpunga", ["najor-", "najorpunga", "najugaq-", "najugaqar-", "najugaqarpunga"]),
])
def test_other_words(fst, word, expected):
    analysis = fst.analyse(word)[0][0]
    assert surfaces(breakdown(analysis, fst, word=word)) == expected


@needs_models
@pytest.mark.parametrize("word", ["Ilinniartissavassilu", "neritariaqarpoq", "illuttaaq", "angerlarsimavoq",
                                  "illuliorpoq", "takuaa", "Kalaallit"])
def test_last_stage_is_the_word(fst, word):
    for analysis, _ in fst.analyse(word):
        stages = breakdown(analysis, fst, word=word)
        assert stages and stages[-1].surface.lower() == word.lower()


def test_verb_stem_rules():
    assert verb_stem_from_citation("ilinniartippaa") == "ilinniartip"
    assert verb_stem_from_citation("nerivoq") == "neri"
    assert verb_stem_from_citation("nerinngilaq") == "nerinngit"
    assert verb_stem_from_citation("ilinniartissaaq") == "ilinniartissa"
    assert verb_stem_from_citation("illu") is None


def test_describe():
    d = describe(["V", "Ind", "1Sg", "2PlO"])
    assert "subject I" in d and "object you (pl.)" in d
    assert describe(["LU"]).startswith("LU:")


# -- translation client -------------------------------------------------------

def _resp(ok=True, payload=None, status=200):
    r = mock.Mock(ok=ok, status_code=status)
    r.json.return_value = payload or {}
    return r


def test_translate_request_shape():
    payload = {"data": {"translations": [{"translatedText": "I teach you"}, {"translatedText": "and &amp; more"}]}}
    session = mock.Mock()
    session.post.return_value = _resp(payload=payload)
    out = tr.translate(["ilinniartippassi", "x"], session, target="en")
    assert out == ["I teach you", "and & more"]
    args, kwargs = session.post.call_args
    assert args == (tr.API_URL,)
    assert kwargs["json"] == {"q": ["ilinniartippassi", "x"], "source": "kl", "target": "en", "format": "text"}


def test_translate_error_raises():
    session = mock.Mock()
    session.post.return_value = _resp(ok=False, payload={"error": {"message": "Bad language pair"}}, status=400)
    with pytest.raises(tr.TranslationError, match="Bad language pair"):
        tr.translate(["x"], session)


def test_missing_adc_raises_translation_error():
    from google.auth.exceptions import DefaultCredentialsError

    with mock.patch.object(tr.google.auth, "default", side_effect=DefaultCredentialsError("none")):
        with pytest.raises(tr.TranslationError, match="application-default login"):
            tr.get_session()
