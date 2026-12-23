"""Sentence analyser: tokenising, reading choice and the learner Markdown."""
import pytest
from streamlit.testing.v1 import AppTest

from agg import sentence as S
from agg.profiles import GEORGIAN, GREENLANDIC, HUNGARIAN, LANGUAGES, MONGOLIAN
from agg.translate import translate_sentence
from scripts import download_models as giella
from scripts.download_apertium import models_present


class FakeMorph:
    def __init__(self, analyses, table):
        self.analyses, self.table = analyses, table

    def analyse(self, word):
        return [(a, 0.0) for a in self.analyses.get(word, [])]

    def generate(self, analysis):
        return self.table.get(analysis, [])


def test_tokenize_strips_punctuation():
    assert S.tokenize("Holnap a barátommal, moziba megyünk!") == ["Holnap", "a", "barátommal", "moziba", "megyünk"]
    assert S.tokenize("Сайн байцгаана уу? Би явсан.") == ["Сайн", "байцгаана", "уу", "Би", "явсан"]


def test_tokenize_joins_words_the_analyser_reads_as_one_unit():
    m = FakeMorph({"байцгаана уу": ["бай<v><iv><coop><aor>+уу<qst>"], "уу явсан": ["уу<qst>"]}, {})
    assert S.tokenize("Сайн байцгаана уу? Би явсан.", MONGOLIAN, m) == ["Сайн", "байцгаана уу", "Би", "явсан"]
    # not across punctuation
    assert S.tokenize("байцгаана, уу", MONGOLIAN, m) == ["байцгаана", "уу"]
    # Greenlandic is never joined
    assert S.tokenize("байцгаана уу", GREENLANDIC, m) == ["байцгаана", "уу"]


def test_default_reading_rebuilds_the_word():
    m = FakeMorph({"და": ["და<n><voc>", "და<n><nom>"]},
                  {"და<n><nom>": ["და"], "და<n><voc>": ["დავ"]})
    w = S.analyse_word("და", GEORGIAN, m)
    assert w.reading == 1 and w.final.form == "და"
    assert S.analyse_word("და", GEORGIAN, m, reading=0).final.form == "დავ"


def test_unknown_and_unsupported_words_are_single_steps():
    m = FakeMorph({"და": ["და<cnjcoo>"]}, {})
    w = S.analyse_word("მე", GEORGIAN, m)
    assert w.status == S.STATUS_UNKNOWN and [s.form for s in w.steps] == ["მე"]
    w = S.analyse_word("და", GEORGIAN, m)
    assert w.status == S.STATUS_UNSUPPORTED and w.pos == "cnjcoo" and w.analysis == "და<cnjcoo>"


def test_markdown_lists_every_word():
    m = FakeMorph({"házban": ["ház<n><sg><ine>"]}, {"ház<n><sg><nom>": ["ház"], "ház<n><sg><ine>": ["házban"]})
    words = [S.analyse_word("házban", HUNGARIAN, m), S.analyse_word("xyz", HUNGARIAN, m)]
    words[0].steps[1].translation = "in the house"
    words[1].steps[0].translation = "xyz!"
    md = S.to_markdown(S.SentenceResult("házban xyz", words, "in the house xyz"), HUNGARIAN)
    assert md.splitlines()[:3] == ["**házban xyz**", "", "*in the house xyz*"]
    assert md.splitlines()[4] == "/ház +ban/ → **házban**"   # no heading per word, the word bold
    assert "\n#" not in md and "**1." not in md
    assert "- házban = in the house" in md
    assert "xyz: not in the Hungarian dictionary (xyz!)" in md
    # an edited table overrides the translations
    assert "- házban = inside" in S.to_markdown(S.SentenceResult("házban", words[:1]), HUNGARIAN, [["", "inside"]])


def test_markdown_word_without_breakdown_has_no_slashes():
    assert S.bold_word("/szeret +nél/ → szeretnél") == "/szeret +nél/ → **szeretnél**"
    assert S.bold_word("/együtt/ → együtt") == "**együtt**"
    assert S.bold_word("/ateq/ → ateqarpoq") == "/ateq/ → **ateqarpoq**"   # the stem still says something
    assert S.bold_word("/бай +цгаа +на + уу/ → байцгаана уу") == "/бай +цгаа +на + уу/ → **байцгаана уу**"


def test_translate_sentence_falls_back_to_the_llm():
    echo = lambda texts: list(texts)   # noqa: E731 - Google copying the input
    llm = lambda s, lang: "Tomorrow we go to the cinema"   # noqa: E731
    assert translate_sentence("Holnap moziba megyünk", HUNGARIAN, "auto", echo, llm)[0] == \
        "Tomorrow we go to the cinema"
    assert translate_sentence("x", HUNGARIAN, "google", lambda t: ["y"], llm) == ("y", [])
    out, msgs = translate_sentence("x", HUNGARIAN, "llm", None, lambda s, lang: 1 / 0)
    assert out is None and "LLM unavailable" in msgs[0]


def test_page_runs_for_each_language(monkeypatch):
    if not all(models_present(c) for c in ("hun", "khk", "kat")) or not giella.models_present():
        pytest.skip("Apertium or giella-kal models not downloaded")
    import kal.rag

    def no_client():
        raise kal.rag.RagError("no OpenAI client in tests")
    monkeypatch.setattr(kal.rag, "get_client", no_client)
    at = AppTest.from_file("app.py", default_timeout=180)
    at.switch_page("pages/5_Sentence_analyser.py")
    at.session_state["sa-method"] = "llm"
    at.run()
    expected = {
        "kal": {"Kalaallisut", "oqalussinnaavunga"},
        "hun": {"Holnap", "a", "barátommal", "moziba", "megyünk"},
        "khk": {"Сайн", "байцгаана уу", "Би", "гэрээсээ", "явсан"},
        "kat": {"სახლებში", "დავწერთ"},
    }
    for code in LANGUAGES:
        at.selectbox(key="sa-lang").select(code).run()
        assert not at.exception, at.exception
        overview = at.dataframe[0].value
        assert set(overview["Word"]) == expected[code]
        md = at.code[-1].value
        assert md.startswith("**") and "/ → **" in md
    assert "/бай +цгаа +на + уу/ → **байцгаана уу**" not in at.code[-1].value   # Georgian now
    at.selectbox(key="sa-lang").select("khk").run()
    assert "/бай +цгаа +на + уу/ → **байцгаана уу**" in at.code[-1].value
    assert "Positive, for contrast" in at.code[-1].value or "Negative, for contrast" in at.code[-1].value


def test_page_marks_unknown_words_and_switches_readings(monkeypatch):
    if not models_present("kat"):
        pytest.skip("apertium-kat not downloaded")
    import kal.rag
    monkeypatch.setattr(kal.rag, "get_client", lambda: (_ for _ in ()).throw(kal.rag.RagError("no client")))
    at = AppTest.from_file("app.py", default_timeout=180)
    at.switch_page("pages/5_Sentence_analyser.py")
    at.session_state["sa-method"] = "llm"
    at.session_state["sa-lang"] = "kat"
    at.session_state["sa-text:kat"] = "ბავშვები და სახლებში"
    at.run()
    assert not at.exception
    assert any("ბავშვები" in w.value for w in at.warning)
    radio = at.radio(key="sa-reading:kat:1:და")
    assert radio.value == 1                       # the nominative, which rebuilds და
    radio.set_value(0).run()
    assert not at.exception
    assert "/და +ვ/ → **დავ**" in at.code[-1].value
