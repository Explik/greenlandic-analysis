"""Tests for the Breakdown RAG module and page (no network: the OpenAI client is faked)."""
import json
from types import SimpleNamespace

import pytest

from kal import rag
from kal.fst import ANALYSER_PATH

needs_models = pytest.mark.skipif(not ANALYSER_PATH.exists(), reason="models not downloaded")


class FakeGen:
    def __init__(self, table):
        self.table = table

    def generate(self, analysis):
        return self.table.get(analysis, [])

    def analyse(self, word):
        return []


def cand(i, form, word_index=0, reading=0, kind="stage"):
    return rag.Candidate(f"w{word_index}.c{i}", word_index, reading, kind, form, "", "", form)


# --------------------------------------------------------------------------
# Unit tests
# --------------------------------------------------------------------------

def test_tokenize_strips_punctuation_and_numbers():
    assert rag.tokenize("Biileqarnanga. Ilinniartissavassilu, 2 Nuummi!") == [
        "Biileqarnanga", "Ilinniartissavassilu", "Nuummi"]


def test_dropped_affix_removes_affix_with_its_tags():
    analysis = "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Sg"
    gen = FakeGen({
        analysis: ["ilinniartissavunga"],
        "ilinniar+Gram/IV+SSA+Der/vv+V+Ind+1Sg": ["ilinniassaanga"],
        "ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+V+Ind+1Sg": ["ilinniartippunga"],
    })
    assert rag.dropped_affix_variants(analysis, gen) == [
        ("ilinniar+Gram/IV+SSA+Der/vv+V+Ind+1Sg", "ilinniassaanga", "TIP"),
        ("ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+V+Ind+1Sg", "ilinniartippunga", "SSA"),
    ]


def test_distinct_readings_skips_spelling_variants():
    readings = [("biili+QAR+V+Ind+1Sg", 0.0), ("biili+Orth/Alt+QAR+V+Ind+1Sg", 0.0), ("x+N+Abs+Sg", 1.0)]
    assert rag.distinct_readings(readings) == ["biili+QAR+V+Ind+1Sg", "x+N+Abs+Sg"]


def test_resolve_uses_candidate_forms_and_drops_unknown_ids():
    cands = [cand(0, "biili"), cand(1, "biileqar-"), cand(2, "biileqarnanga"),
             cand(3, "biileqarpunga", kind="alternative")]
    result = {"words": [{"word": "biileqarnanga", "reading": 0, "steps": [
        {"candidate_id": "w0.c0", "meaning": "car", "contrast": False},
        {"candidate_id": "w0.c9", "meaning": "made up", "contrast": False},
        {"candidate_id": "w0.c2", "meaning": "I don't have a car", "contrast": False},
        {"candidate_id": "w0.c3", "meaning": "I have a car", "contrast": True},
    ]}], "sentence_meaning": "I don't have a car"}
    breakdowns, warnings = rag.resolve(result, cands, ["biileqarnanga"])
    assert [s.candidate.form for s in breakdowns[0].steps] == ["biili", "biileqarnanga", "biileqarpunga"]
    assert len(warnings) == 1 and "w0.c9" in warnings[0]


def test_to_markdown_format():
    wb = rag.WordBreakdown("biileqarnanga", 0, [
        rag.Step(cand(0, "biili"), "car"),
        rag.Step(cand(1, "biileqar-"), "have a car"),
        rag.Step(cand(2, "biileqarnanga"), "I don't have a car"),
        rag.Step(cand(3, "biileqarpunga"), "I have a car", contrast=True),
    ])
    assert rag.to_markdown([wb]) == (
        "- biili = car\n- biileqar- = have a car\n- biileqarnanga = I don't have a car\n"
        "- biileqarpunga = I have a car *(contrast)*")
    two = rag.to_markdown([wb, rag.WordBreakdown("x", 0, [rag.Step(cand(0, "x", 1), "x")])], "Sentence.")
    assert two.startswith("#### biileqarnanga\n") and two.endswith("**Sentence:** Sentence.")


def test_select_parses_structured_output():
    payload = {"words": [], "sentence_meaning": "hi"}
    calls = {}

    def create(**kwargs):
        calls.update(kwargs)
        msg = SimpleNamespace(content=json.dumps(payload), refusal=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert rag.select(client, "m", [{"role": "user", "content": "x"}]) == payload
    assert calls["response_format"]["type"] == "json_schema"


def test_build_messages_groups_candidates_by_word():
    msgs = rag.build_messages("a b", ["a", "b"], [cand(0, "a"), cand(0, "b", word_index=1)],
                              include_contrasts=False)
    assert "Do not add contrasting forms" in msgs[0]["content"]
    user = json.loads(msgs[1]["content"])
    assert [[c["form"] for c in w["candidates"]] for w in user["words"]] == [["a"], ["b"]]


def test_get_client_without_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(rag.RagError, match="OPENAI_API_KEY"):
        rag.get_client()


# --------------------------------------------------------------------------
# With the giella-kal models
# --------------------------------------------------------------------------

@needs_models
def test_candidates_for_biileqarnanga():
    from kal.fst import KalFST
    forms = [c.form for c in rag.gather_candidates("biileqarnanga", 0, KalFST())]
    for f in ("biili", "biileqar-", "biileqarnanga", "biileqarpunga"):
        assert f in forms
    assert "biileq" not in forms   # the Orth/Alt reading is skipped


@needs_models
def test_page_renders_breakdown(monkeypatch):
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    import kal.ui

    def fake_select(client, model, messages):
        words = json.loads(messages[1]["content"])["words"]
        ids = {c["form"]: c["id"] for c in words[0]["candidates"]}
        steps = [("biili", "car", False), ("biileqar-", "have a car", False),
                 ("biileqarnanga", "I don't have a car", False), ("biileqarpunga", "I have a car", True)]
        return {"words": [{"word": "biileqarnanga", "reading": 0, "steps": [
            {"candidate_id": ids[f], "meaning": m, "contrast": c} for f, m, c in steps]}],
            "sentence_meaning": "I don't have a car"}

    monkeypatch.setattr(rag, "select", fake_select)
    monkeypatch.setattr(rag, "get_client", lambda: None)
    monkeypatch.setattr(kal.ui, "translations_for", lambda texts, target: (None, None))
    st.cache_data.clear()

    at = AppTest.from_file("pages/3_Breakdown_RAG.py", default_timeout=60)
    at.query_params["lookup"] = "biileqarnanga"
    at.run()
    assert not at.exception
    text = "\n".join(m.value for m in at.markdown)
    assert "- biili = car\n- biileqar- = have a car\n- biileqarnanga = I don't have a car" in text
    assert "- biileqarpunga = I have a car *(contrast)*" in text
