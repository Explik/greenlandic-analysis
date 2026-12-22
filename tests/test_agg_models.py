"""Smoke tests on the real Apertium models (skipped until scripts/download_apertium.py has run)."""
import pytest
from streamlit.testing.v1 import AppTest

from agg.att import ApertiumMorph
from agg.build import build_up, supported
from agg.profiles import LANGUAGES
from agg.speller import load_checker
from scripts.download_apertium import models_present

WORDS = {
    "hun": ["házaimban", "bottal", "kézzel", "könyvet", "könyveimet", "olvastam", "kezek", "lovat"],
    "khk": ["гэрээсээ", "номууд", "хүмүүс", "явсан", "байцгаана", "байцгаана уу", "явъя", "тоглоно"],
    "kat": ["სახლებში", "სახლისთვის", "კაცმა", "ქალაქიდან"],
}

_cache = {}


def morph(code):
    if code not in _cache:
        _cache[code] = ApertiumMorph.load(LANGUAGES[code].model_dir)
    return _cache[code]


@pytest.mark.parametrize("code,word", [(c, w) for c, ws in WORDS.items() for w in ws])
def test_build_up_ends_with_the_word_and_every_step_generates(code, word):
    if not models_present(code):
        pytest.skip(f"apertium-{code} not downloaded")
    m, lang = morph(code), LANGUAGES[code]
    check = load_checker(lang.model_dir / "hu_HU") if code == "hun" else None
    analysis = m.analyse(word)[0][0]
    steps = build_up(analysis, lang, m, word=word, check=check)
    assert steps[-1].form.lower() == word.lower()
    for s in steps:
        if s.kind == "word":
            assert s.form in m.generate(s.analysis) or s.status == "corrected"
    if code == "hun":
        assert all(s.status in ("verified", "lemma") for s in steps)


def test_georgian_steps():
    if not models_present("kat"):
        pytest.skip("apertium-kat not downloaded")
    m = morph("kat")
    a = m.analyse("სახლებში")[0][0]
    assert [s.form for s in build_up(a, LANGUAGES["kat"], m, word="სახლებში")] == \
        ["სახლი", "სახლები", "სახლებს", "სახლებში"]


def test_hungarian_bad_paradigm_is_corrected():
    if not models_present("hun"):
        pytest.skip("apertium-hun not downloaded")
    m, lang = morph("hun"), LANGUAGES["hun"]
    assert set(m.generate("bot<n><sg><ins>")) == {"botkal", "bottal"}   # the Apertium data problem
    steps = build_up("bot<n><sg><ins>", lang, m, word="bottal", check=load_checker(lang.model_dir / "hu_HU"))
    assert steps[-1].form == "bottal"


def test_page_runs_for_each_language(monkeypatch):
    if not all(models_present(c) for c in WORDS):
        pytest.skip("Apertium models not downloaded")
    import kal.rag

    def no_client():
        raise kal.rag.RagError("no OpenAI client in tests")
    monkeypatch.setattr(kal.rag, "get_client", no_client)   # LLM path without network
    at = AppTest.from_file("app.py", default_timeout=120)
    at.switch_page("pages/4_Endings_builder.py")
    at.session_state["eb-method"] = "llm"
    at.run()
    assert not at.exception
    for code in ("khk", "kat", "hun"):
        at.selectbox(key="eb-lang").select(code)
        at.run()
        assert not at.exception, at.exception
        assert any("LLM unavailable" in i.value for i in at.info)
        learner = next(m.value for m in at.markdown if "\n- " in m.value)
        assert learner.startswith("/") and "/ → " in learner.splitlines()[0]


def test_georgian_verb_shows_nouns_only_note():
    if not models_present("kat"):
        pytest.skip("apertium-kat not downloaded")
    assert not supported("წერა<v><tv><pres><p3><sg>", LANGUAGES["kat"])


def test_hungarian_stem_changes_in_notation():
    if not models_present("hun"):
        pytest.skip("apertium-hun not downloaded")
    from agg.build import notation
    m, lang = morph("hun"), LANGUAGES["hun"]
    check = load_checker(lang.model_dir / "hu_HU")
    for word, expected in [("kezek", "/kéz +ek/ → kezek"), ("lovat", "/ló +at/ → lovat"),
                           ("majmok", "/majom +ok/ → majmok"), ("házaimban", "/ház +aim +ban/ → házaimban"),
                           ("könyveimet", "/könyv +eim +et/ → könyveimet"), ("házakban", "/ház +ak +ban/ → házakban"),
                           ("ültettem", "/ültet +t +em/ → ültettem"), ("olvastam", "/olvas +t +am/ → olvastam"),
                           ("olvasom", "/olvas +om/ → olvasom"), ("ültetem", "/ültet +em/ → ültetem"),
                           ("olvasunk", "/olvas +unk/ → olvasunk"), ("olvasson", "/olvas ±jon/ → olvasson"),
                           ("olvassunk", "/olvas ±junk/ → olvassunk"), ("várjon", "/vár +jon/ → várjon"),
                           ("olvasnék", "/olvas +nék/ → olvasnék")]:
        steps = build_up(m.analyse(word)[0][0], lang, m, word=word, check=check)
        assert notation(steps) == expected


def test_mongolian_patched_forms():
    """The patched apertium-khk (vendor/apertium-khk): cooperative, voluntative, harmony, particles."""
    if not models_present("khk"):
        pytest.skip("apertium-khk not installed")
    from agg.build import notation
    m, lang = morph("khk"), LANGUAGES["khk"]
    for word, expected in [("байцгаана", "/бай +цгаа +на/ → байцгаана"),
                           ("орцгооно", "/ор +цгоо +но/ → орцгооно"),
                           ("ирцгээгээрэй", "/ир +цгээ +гээрэй/ → ирцгээгээрэй"),
                           ("байцгаана уу", "/бай +цгаа +на + уу/ → байцгаана уу"),
                           ("гэнэ үү", "/гэ +нэ + үү/ → гэнэ үү"),
                           ("үзье", "/үз +ье/ → үзье"), ("тоглоё", "/тогло +ё/ → тоглоё"),
                           ("өгнө", "/өг +нө/ → өгнө"), ("суугаарай", "/суу +гаарай/ → суугаарай")]:
        steps = build_up(m.analyse(word)[0][0], lang, m, word=word)
        assert notation(steps) == expected
    assert "уу<qst>" in [a for a, _ in m.analyse("уу")]
    assert m.generate("бол<v><iv><aor>") == ["болно"]      # unpatched: болна


def test_vendored_mongolian_replaces_an_older_copy(tmp_path):
    from scripts.download_apertium import VENDORED, download_models
    old = tmp_path / "khk"
    old.mkdir()
    for name in ("analyser.att.gz", "generator.att.gz"):
        (old / name).write_bytes(b"old")
    (old / "VERSION").write_text("apertium-khk 0.1.0 nightly\n")
    assert not models_present("khk", tmp_path)
    download_models(["khk"], tmp_path, log=lambda *_: None)
    assert models_present("khk", tmp_path)
    assert (old / "analyser.att.gz").read_bytes() == (VENDORED["khk"] / "analyser.att.gz").read_bytes()
