"""Translation of every step, with fake Google and LLM translators."""
import inspect
import json
from types import SimpleNamespace

import pytest

from agg import translate as agt
from agg.build import Step
from agg.profiles import HUNGARIAN
from kal import translate as kal_translate


def steps(*forms):
    return [Step(f, f"{f}<n>") for f in forms]


class Recorder:
    def __init__(self, fn):
        self.fn = fn
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        return self.fn(*args)


def test_google_translates_every_step():
    s = steps("ház", "házak", "házaimban")
    google = Recorder(lambda texts: ["house", "houses", "in my houses"])
    assert agt.translate_steps(s, HUNGARIAN, "google", google=google) == []
    assert [x.translation for x in s] == ["house", "houses", "in my houses"]
    assert google.calls == [(["ház", "házak", "házaimban"],)]


def test_auto_asks_the_llm_only_for_empty_or_echoed_steps():
    s = steps("ház", "házaim", "házaimban")
    google = lambda texts: ["house", "házaim", ""]          # noqa: E731
    llm = Recorder(lambda st, lang: ["my houses", "in my houses"])
    assert agt.translate_steps(s, HUNGARIAN, "auto", google=google, llm=llm) == []
    assert [x.translation for x in s] == ["house", "my houses", "in my houses"]
    asked = llm.calls[0][0]
    assert [x.form for x in asked] == ["házaim", "házaimban"]


def test_auto_falls_back_to_the_llm_when_google_fails():
    def google(texts):
        raise RuntimeError("no credentials")
    s = steps("ház", "házak")
    msgs = agt.translate_steps(s, HUNGARIAN, "auto", google=google, llm=lambda st, lang: ["house", "houses"])
    assert [x.translation for x in s] == ["house", "houses"]
    assert any("Google Translate unavailable" in m for m in msgs)


def test_nothing_configured_leaves_translations_empty_with_messages():
    s = steps("ház")
    msgs = agt.translate_steps(s, HUNGARIAN, "auto")
    assert s[0].translation is None
    assert len(msgs) == 2


def test_bare_stem_is_sent_without_hyphen():
    s = [Step("яв-", "яв<v><iv>", kind="stem")]
    google = Recorder(lambda texts: ["go"])
    agt.translate_steps(s, HUNGARIAN, "google", google=google)
    assert google.calls == [(["яв"],)]


def test_llm_ids_map_back_to_steps():
    content = json.dumps({"translations": [{"step": 1, "english": "houses"}, {"step": 0, "english": "house"},
                                           {"step": 7, "english": "junk"}]})
    assert agt.parse_response(content, 2) == ["house", "houses"]


def test_openai_translator_sends_forms_and_schema():
    seen = {}

    def create(**kwargs):
        seen.update(kwargs)
        msg = SimpleNamespace(content=json.dumps({"translations": [{"step": 0, "english": "house"}]}),
                              refusal=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    out = agt.openai_translator(client, "m")([Step("ház", "ház<n><sg><nom>")], HUNGARIAN)
    assert out == ["house"]
    assert seen["model"] == "m"
    assert seen["response_format"]["json_schema"]["name"] == "step_translations"
    assert "Hungarian" in seen["messages"][0]["content"]
    assert json.loads(seen["messages"][1]["content"])["steps"][0]["form"] == "ház"


def test_unknown_method_is_rejected():
    with pytest.raises(ValueError):
        agt.translate_steps([], HUNGARIAN, "bing")


def test_greenlandic_default_source_is_unchanged():
    assert inspect.signature(kal_translate.translate).parameters["source"].default == "kl"
