"""Smoke tests on the real Apertium and giella-kal models (skipped until they are downloaded)."""
import pytest
from streamlit.testing.v1 import AppTest

from agg.att import ApertiumMorph
from agg.build import build_up, supported
from agg.profiles import LANGUAGES
from agg.speller import load_checker
from kal import underlying as U
from scripts import download_models as giella
from scripts.download_apertium import models_present

WORDS = {
    "hun": ["házaimban", "bottal", "kézzel", "könyvet", "könyveimet", "olvastam", "kezek", "lovat"],
    "khk": ["гэрээсээ", "номууд", "хүмүүс", "явсан", "байцгаана", "байцгаана уу", "явъя", "тоглоно"],
    "kat": ["სახლებში", "სახლისთვის", "კაცმა", "ქალაქიდან", "დავწერთ", "აკეთებს", "ვხატავდი", "გზავნიან",
            "დაწერეს", "გამიკეთებია", "გაეკეთებინათ", "გამოვიყენებთ"],
}

# stems from vendor/apertium-khk/extra.lexc: a hidden-н noun (Wiktionary's table), a cluster verb
# (-на takes a vowel), a verb whose cluster opens (амр- / амар-), a verb from the LLM
EXTRA_READINGS = [("автобусны", "автобус<n><gen>"), ("автобусаар", "автобус<n><ins>"),
                  ("гомдоно", "гомд<v><iv><aor>"), ("гомдсон", "гомд<v><iv><past>"),
                  ("амарна", "амар<v><iv><aor>"), ("амрах", "амар<v><iv><ger><nom>"),
                  ("бичнэ", "бич<v><tv><aor>"), ("судалгааны", "судалгаа<n><gen>")]
EXTRA_BUILDS = [("автобусны", "/автобус +ны/ → автобусны"), ("гомдоно", "/гомд +оно/ → гомдоно"),
                ("амарна", "/амар +на/ → амарна"), ("ашигласан", "/ашиг +ла +сан/ → ашигласан"),
                ("орчуулгын", "/орчуулга ±ын/ → орчуулгын"),
                # an irregular plural, listed as the noun's own plural (Ninfl-Pl)
                ("эмэгтэйчүүд", "/эмэгтэй +чүүд/ → эмэгтэйчүүд"),
                ("эмэгтэйчүүдийн", "/эмэгтэй +чүүд +ийн/ → эмэгтэйчүүдийн")]

_cache = {}


def morph(code):
    if code not in _cache:
        _cache[code] = ApertiumMorph.load(LANGUAGES[code].model_dir, LANGUAGES[code].like)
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


KAL_WORDS = [  # word, reading index, learner line
    ("ateqarpoq", 1, "/ateq -QAR {+vuq}/ → ateqarpoq"),
    ("illoqarfimmi", 0, "/illoq -QAR +VIK +MI/ → illoqarfimmi"),
    ("ilinniartippaatit", 0, "/ilinniar +TIP {+vaatit}/ → ilinniartippaatit"),
    ("Ilinniartissavassilu", 0, "/ilinniar +TIP -SSA {+vassi} +LU/ → Ilinniartissavassilu"),
    ("atermiumi", 0, "/ateq +MIU +MI/ → atermiumi"),
    ("nerivoq", 0, "/neri {+vuq}/ → nerivoq"),
]

needs_kal = pytest.mark.skipif(not (giella.models_present() and U.available()),
                               reason="giella-kal models or models/underlying.json not built")


@needs_kal
@pytest.mark.parametrize("word,reading,expected", KAL_WORDS)
def test_greenlandic_build_up(word, reading, expected):
    from agg.kal import summary
    from kal.fst import KalFST
    if "kal" not in _cache:
        _cache["kal"] = KalFST()
    m, lang = _cache["kal"], LANGUAGES["kal"]
    steps = build_up(m.analyse(word)[reading][0], lang, m, word=word)
    assert steps[-1].form == word
    assert all(s.status in ("verified", "lemma") for s in steps)
    for s in steps:
        if s.kind == "word":
            assert s.form.lower() in [f.lower() for f in m.generate(s.analysis)]
    assert summary(steps) == expected


def test_page_runs_for_each_language(monkeypatch):
    if not all(models_present(c) for c in WORDS) or not giella.models_present():
        pytest.skip("Apertium or giella-kal models not downloaded")
    import kal.rag

    def no_client():
        raise kal.rag.RagError("no OpenAI client in tests")
    monkeypatch.setattr(kal.rag, "get_client", no_client)   # LLM path without network
    at = AppTest.from_file("app.py", default_timeout=120)
    at.switch_page("pages/4_Endings_builder.py")
    at.session_state["eb-method"] = "llm"
    at.run()
    assert not at.exception
    for code in ("khk", "kat", "hun", "kal"):
        at.selectbox(key="eb-lang").select(code)
        at.run()
        assert not at.exception, at.exception
        assert any("LLM unavailable" in i.value for i in at.info)
        learner = next(m.value for m in at.markdown if "\n- " in m.value)
        assert learner.startswith("/") and "/ → " in learner.splitlines()[0]
        if code == "kal":
            assert "{+vuq}" in learner.splitlines()[0]


def test_georgian_verb_steps():
    if not models_present("kat"):
        pytest.skip("apertium-kat not downloaded")
    from agg.build import notation
    m, lang = morph("kat"), LANGUAGES["kat"]
    for word, expected in [("დავწერთ", "/დაწერ ვ- +თ/ → დავწერთ"), ("ვხატავდი", "/ხატავდი ვ-/ → ვხატავდი"),
                           ("გზავნიან", "/გზავნი +ან/ → გზავნიან"), ("დაწერა", "/დაწერე ±ა/ → დაწერა"),
                           ("გამიკეთებია", "/გაგიკეთებია ±მ-/ → გამიკეთებია")]:
        a = m.analyse(word)[0][0]
        assert supported(a, lang)
        assert notation(build_up(a, lang, m, word=word)) == expected


def test_georgian_patched_paradigm():
    if not models_present("kat"):
        pytest.skip("apertium-kat not downloaded")
    m = morph("kat")
    assert m.generate("გაგზავნა<v><tv><pres><ind><p3><pl>") == ["გზავნიან"]      # was გზავნიინ
    assert m.generate("დაწერა<v><tv><plu><p3><sg>") == ["დაეწერა"]               # no -ინ-
    assert m.generate("გაკეთება<v><tv><plu><p3><sg>") == ["გაეკეთებინა"]
    assert m.generate("აშენება<v><tv><aor><ind><p1><sg>") == ["ავაშენე"]          # upstream's verb
    assert not m.analyse("უყვარს")                                                # indirect verbs: not covered


def test_hungarian_lemma_inflected_like_a_donor():
    if not models_present("hun"):
        pytest.skip("apertium-hun not downloaded")
    m = morph("hun")
    assert m.analyse("kedden") == [("kedd<n><sg><ses>", 0.0)]    # upstream: no analysis
    assert m.generate("kedd<n><sg><acc>") == ["keddet"]          # upstream: keddöt
    assert m.analyse("tetten") == [("tett<n><sg><ses>", 0.0)]    # the donor is unchanged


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
                           ("olvasnék", "/olvas +nék/ → olvasnék"),
                           ("kedden", "/kedd +en/ → kedden"), ("keddet", "/kedd +et/ → keddet"),
                           ("keddel", "/kedd ±vel/ → keddel")]:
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
                           ("өгнө", "/өг +нө/ → өгнө"), ("суугаарай", "/суу +гаарай/ → суугаарай"),
                           # the negative is one ending with the tense, not built on -сан / -на
                           ("яваагүй", "/яв +аагүй/ → яваагүй"), ("байхгүй", "/бай +х +гүй/ → байхгүй"),
                           # the negative present-future is built on the infinitive
                           ("мэдэхгүй", "/мэд +эх +гүй/ → мэдэхгүй"),
                           # a pronoun's -х form is built on its genitive
                           ("чинийх", "/чиний +х/ → чинийх"), ("минийх", "/миний +х/ → минийх"),
                           # a verb made from a noun with -лА starts from the noun
                           ("нэрлэдэг", "/нэр +лэ +дэг/ → нэрлэдэг"), ("ажиллана", "/ажил +ла +на/ → ажиллана"),
                           ("тоглоно", "/тогло +но/ → тоглоно"),
                           # a place adverb takes case endings
                           ("эндээс", "/энд +ээс/ → эндээс"), ("тэндээс", "/тэнд +ээс/ → тэндээс"),
                           ("энд рүү", "/энд + рүү/ → энд рүү"),
                           # the comitative -тай/-тэй/-той, and its reflexive
                           ("хүүхдүүдтэй", "/хүүхэд ±дүүд +тэй/ → хүүхдүүдтэй"), ("номтой", "/ном +той/ → номтой"),
                           ("хүүхдүүдтэйгээ", "/хүүхэд ±дүүд +тэй +гээ/ → хүүхдүүдтэйгээ"),
                           # the instrumental -аар/-ээр/-оор; a hidden-н noun takes it without н
                           ("автобусаар", "/автобус +аар/ → автобусаар"), ("номоор", "/ном +оор/ → номоор"),
                           # the definite past -в is one ending on the stem, not built on -сан
                           ("авав", "/ав +ав/ → авав"), ("болов", "/бол +ов/ → болов"), ("байв", "/бай +в/ → байв"),
                           ("байцгаав", "/бай +цгаа +в/ → байцгаав"),
                           # the likelihood -лгүй takes the place of the infinitive's -х (байх → байлгүй)
                           ("байлгүй", "/бай +лгүй/ → байлгүй"), ("явалгүй", "/яв +алгүй/ → явалгүй"),
                           ("идэлгүй", "/ид +элгүй/ → идэлгүй"), ("байцгаалгүй", "/бай +цгаа +лгүй/ → байцгаалгүй"),
                           # the intensive -чих- is a stem before the ending, like the cooperative; its и
                           # is transparent to harmony (бос → босчихов, ид → идчихэв)
                           ("босчихов", "/бос +чих +ов/ → босчихов"), ("идчихэв", "/ид +чих +эв/ → идчихэв"),
                           ("явчихсан", "/яв +чих +сан/ → явчихсан"), ("байчихна", "/бай +чих +на/ → байчихна"),
                           ("явчихъя", "/яв +чих +ъя/ → явчихъя"), ("явчихаагүй", "/яв +чих +аагүй/ → явчихаагүй"),
                           ("мэдчихэхгүй", "/мэд +чих +эх +гүй/ → мэдчихэхгүй"),
                           ("байцгаахгүй", "/бай +цгаа +х +гүй/ → байцгаахгүй"),
                           ("байцгаагаагүй", "/бай +цгаа +гаагүй/ → байцгаагаагүй"),
                           ("явна", "/яв +на/ → явна"), ("ярина", "/ярь -ина/ → ярина")]:
        steps = build_up(m.analyse(word)[0][0], lang, m, word=word)
        assert lang.summary(steps) == expected
    # the imperfective verbal noun -аа (linking г after a long vowel), read as such though ирээ and
    # гараа are also nouns with the reflexive ("one's blade", "one's hand")
    for word, expected in [("ирээ", "/ир +ээ/ → ирээ"), ("гараа", "/гар +аа/ → гараа"),
                           ("байгаа", "/бай +гаа/ → байгаа"), ("яваагаас", "/яв +аа +гаас/ → яваагаас")]:
        analysis = next(a for a, _ in m.analyse(word) if "<ger_impf>" in a)
        assert lang.summary(build_up(analysis, lang, m, word=word)) == expected
    assert [a for a, _ in m.analyse("ирээд")] == ["ир<v><iv><gna_prf>"]   # no dative of ирээ
    steps = build_up(m.analyse("чинийх")[0][0], lang, m, word="чинийх")
    assert [s.form for s in steps] == ["чи", "чиний", "чинийх"]
    steps = build_up(m.analyse("нэрлэдэг")[0][0], lang, m, word="нэрлэдэг")
    assert [s.form for s in steps] == ["нэр", "нэрлэ-", "нэрлэдэг"]
    assert steps[0].analysis == "нэр<n><nom>" and "verb-forming" in steps[1].gloss
    steps = build_up(m.analyse("авав")[0][0], lang, m, word="авав")
    assert [s.form for s in steps] == ["ав-", "авав"] and "definite past" in steps[1].gloss
    steps = build_up(m.analyse("байлгүй")[0][0], lang, m, word="байлгүй")
    assert [s.form for s in steps] == ["бай-", "байлгүй"] and "likely to" in steps[1].gloss and "without" in steps[1].gloss
    steps = build_up(m.analyse("босчихов")[0][0], lang, m, word="босчихов")
    assert [s.form for s in steps] == ["бос-", "босчих-", "босчихов"]
    assert "intensive" in steps[1].gloss and "definite past" in steps[2].gloss
    for analysis, form in [("өг<v><tv><intens><past>", "өгчихсөн"), ("бол<v><iv><intens><ifi>", "болчихлоо"),
                           ("үз<v><tv><intens><vol>", "үзчихье"), ("тогло<v><iv><intens><past>", "тоглочихсон")]:
        assert m.generate(analysis) == [form]
    # nouns in -лт and adjectives in -гүй start from their root; хангалт is not in the dictionary
    for word, expected in [("хангалтгүй", "/ханга +лт +гүй/ → хангалтгүй"), ("дургүй", "/дур +гүй/ → дургүй"),
                           ("амжилтгүй", "/амжилт +гүй/ → амжилтгүй"), ("шалгалт", "/шалга +лт/ → шалгалт"),
                           ("авалт", "/ав +алт/ → авалт"), ("ашиглалт", "/ашиг +ла +лт/ → ашиглалт"),
                           ("бүсгүй", "/бүсгүй/ → бүсгүй")]:     # "girl", a noun: not "beltless"
        assert lang.summary(build_up(m.analyse(word)[0][0], lang, m, word=word)) == expected
    steps = build_up(m.analyse("хангалтгүй")[0][0], lang, m, word="хангалтгүй")
    assert [s.form for s in steps] == ["ханга-", "хангалт", "хангалтгүй"] and steps[1].status == "unverified"
    assert "noun-forming" in steps[1].gloss and "without" in steps[2].gloss
    # the converb -ж/-ч of a stem whose cluster opens goes on the open spelling after л and р
    # (тусалж, амарч), on the cluster otherwise (дамнаж); a verb in -л from a noun starts from it
    for word, expected in [("тусалж", "/тус +л +ж/ → тусалж"), ("тусална", "/тус +л +на/ → тусална"),
                           ("судалж", "/судал +ж/ → судалж"), ("амарч", "/амар +ч/ → амарч")]:
        assert lang.summary(build_up(m.analyse(word)[0][0], lang, m, word=word)) == expected
    steps = build_up(m.analyse("тусалж")[0][0], lang, m, word="тусалж")
    assert [s.form for s in steps] == ["тус", "тусал-", "тусалж"] and "verb-forming" in steps[1].gloss
    assert m.analyse("туслаж") == [] and m.generate("даман<v><iv><gna>") == ["дамнаж"]
    assert m.generate("ихэс<v><iv><gna>") == ["ихсэж"] and m.generate("ал<v><tv><gna>") == ["алж"]
    # the passive -гд- of a transitive verb is a stem before the ending, like the cooperative
    for word, expected in [("хаагдсан", "/хаа +гд +сан/ → хаагдсан"), ("хаагдана", "/хаа +гд +ана/ → хаагдана"),
                           ("бичигдсэн", "/бич +игд +сэн/ → бичигдсэн"), ("идэгдсэн", "/ид +эгд +сэн/ → идэгдсэн"),
                           ("авагдсан", "/ав +агд +сан/ → авагдсан"), ("хаагдаагүй", "/хаа +гд +аагүй/ → хаагдаагүй"),
                           ("ашиглагдсан", "/ашиг +ла +гд +сан/ → ашиглагдсан")]:
        analysis = next(a for a, _ in m.analyse(word) if "<pass>" in a)
        assert lang.summary(build_up(analysis, lang, m, word=word)) == expected
    steps = build_up(next(a for a, _ in m.analyse("хаагдсан") if a.endswith("<past>")), lang, m, word="хаагдсан")
    assert [s.form for s in steps] == ["хаа-", "хаагд-", "хаагдсан"] and "passive" in steps[1].gloss
    for analysis, form in [("барь<v><tv><pass><past>", "баригдсан"), ("үз<v><tv><pass><past>", "үзэгдсэн"),
                           ("хаа<v><tv><pass><ger><nom>", "хаагдах"), ("мэд<v><tv><pass><aor>", "мэдэгдэнэ")]:
        assert m.generate(analysis) == [form]
    assert m.generate("яв<v><iv><pass><past>") == []     # intransitive verbs have no passive
    # the directive written together with its noun is read, and built up in the standard spelling
    for word, analysis in [("ажилруу", "ажил<n><dir>"), ("гэрлүү", "гэр<n><dir>"), ("эндрүү", "энд<adv><dir>")]:
        assert [a for a, _ in m.analyse(word)] == [analysis]
    assert m.analyse("ажилрүү") == [] and m.generate("ажил<n><dir>") == ["ажил руу"]
    assert "уу<qst>" in [a for a, _ in m.analyse("уу")]
    assert m.generate("бол<v><iv><aor>") == ["болно"]      # unpatched: болна
    assert m.generate("нар<n><ins>") == ["нараар"]         # hidden н: unpatched нарнаар
    assert m.generate("яв<v><iv><ger><abl>") == ["явахаас"]  # unpatched явхаас
    # the comitative: ө takes -тэй, a fleeting vowel stays before т, no hidden н
    for analysis, form in [("өдөр<n><com>", "өдөртэй"), ("хүүхэд<n><com>", "хүүхэдтэй"), ("ах<n><com>", "ахтай"),
                           ("машин<n><com>", "машинтай"), ("бичиг<n><com>", "бичигтэй"), ("нар<n><com>", "нартай")]:
        assert m.generate(analysis) == [form]
    # a verb whose cluster opens before a consonant: амьдр- / амьдар-, эхл- / эхэл-
    assert m.generate("амьдар<v><iv><aor>") == ["амьдарна"]
    assert m.generate("амьдар<v><iv><ger><nom>") == ["амьдрах"]
    assert m.generate("эхэл<v><iv><ger><nom>") == ["эхлэх"]
    assert m.generate("эхэл<v><iv><past>") == ["эхэлсэн"]


def test_mongolian_extra_stems():
    """Stems from vendor/apertium-khk/extra.lexc, with the class the corpus chose."""
    if not models_present("khk"):
        pytest.skip("apertium-khk not installed")
    from agg.build import notation
    m, lang = morph("khk"), LANGUAGES["khk"]
    for word, analysis in EXTRA_READINGS:
        assert analysis in [a for a, _ in m.analyse(word)], word
    for word, expected in EXTRA_BUILDS:
        steps = build_up(m.analyse(word)[0][0], lang, m, word=word)
        assert notation(steps) == expected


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


def test_mongolian_positive_negative_contrast():
    if not models_present("khk"):
        pytest.skip("apertium-khk not installed")
    from agg.build import contrast, notation
    m, lang = morph("khk"), LANGUAGES["khk"]
    for word, expected in [("яваагүй", "Positive: /яв +сан/ → явсан"),
                           ("явсан", "Negative: /яв +аагүй/ → яваагүй"),
                           ("явна", "Negative: /яв +ах +гүй/ → явахгүй"),
                           ("байцгаагаагүй", "Positive: /бай +цгаа +сан/ → байцгаасан")]:
        label, steps = contrast(m.analyse(word)[0][0], lang, m)
        assert f"{label}: {notation(steps)}" == expected
    assert contrast(m.analyse("явъя")[0][0], lang, m) is None


def test_contrast_toggle_on_the_page(monkeypatch):
    if not models_present("khk"):
        pytest.skip("apertium-khk not installed")
    import kal.rag

    def no_client():
        raise kal.rag.RagError("no OpenAI client in tests")
    monkeypatch.setattr(kal.rag, "get_client", no_client)
    at = AppTest.from_file("app.py", default_timeout=120)
    at.switch_page("pages/4_Endings_builder.py")
    at.session_state["eb-method"] = "llm"
    at.session_state["eb-lang"] = "khk"
    at.session_state["eb-word:khk"] = "яваагүй"
    at.run()
    assert not at.exception
    learner = lambda: next(m.value for m in at.markdown if m.value.startswith("/"))
    assert "Positive, for contrast: /яв +сан/ → явсан" in learner()
    at.toggle(key="eb-contrast").set_value(False).run()
    assert not at.exception
    assert "for contrast" not in learner()
    at.selectbox(key="eb-lang").select("kat").run()       # no contrast for Georgian: no toggle
    assert not [t for t in at.toggle if t.key == "eb-contrast"]
