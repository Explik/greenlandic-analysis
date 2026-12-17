"""Headless UI tests using Streamlit's AppTest."""
import pytest
from streamlit.testing.v1 import AppTest

from kal.fst import ANALYSER_PATH

pytestmark = pytest.mark.skipif(not ANALYSER_PATH.exists(), reason="models not downloaded")


def run(word=None):
    at = AppTest.from_file("app.py", default_timeout=60)
    if word:
        at.query_params["lookup"] = word
    return at.run()


def build_string(at):
    # the build string is the first code block containing the edited stem after section 3
    return [c.value for c in at.code if "\n" not in c.value][-1]


def result_words(at):
    return [m.value for m in at.markdown if m.value.startswith("### ")]


def test_default_word_roundtrip():
    at = run()
    assert not at.exception
    assert any("matches the input word" in s.value for s in at.success)
    assert result_words(at)[0].startswith("### ilinniartissavassilu")
    assert len(at.radio[0].options) == 6


def test_change_mood_and_person():
    at = run()
    at.selectbox(key="gen:Ilinniartissavassilu:0:mood").select("Int").run()
    at.selectbox(key="gen:Ilinniartissavassilu:0:person").select("2Sg").run()
    at.selectbox(key="gen:Ilinniartissavassilu:0:obj").select("1SgO").run()
    assert not at.exception
    build = build_string(at)
    assert build == "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Int+2Sg+1SgO+LU"
    assert result_words(at), "expected a generated form"


def test_noun_case_change():
    at = run("illumi")
    assert not at.exception
    at.radio[0].set_value(1).run()   # illu+N+Lok+Sg
    at.selectbox(key="gen:illumi:1:case").select("Abl").run()
    assert "### illumit" in result_words(at)


def test_remove_and_add_affix():
    at = run()
    at.button(key="gen:Ilinniartissavassilu:0:rm:0").click().run()   # drop TIP
    assert not at.exception
    assert build_string(at).startswith("ilinniar+Gram/IV+SSA+Der/vv")
    add = next(b for b in at.button if "Add affix" in b.label)
    add.click().run()
    assert not at.exception
    assert "+NIAR+Der/vv+" in build_string(at)


def test_unknown_word():
    at = run("xyzzyq")
    assert not at.exception
    assert at.warning
