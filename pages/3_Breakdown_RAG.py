"""Breakdown RAG page: an LLM picks the steps a learner needs from FST-verified forms."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kal import rag  # noqa: E402
from kal.graph import SLOTS  # noqa: E402
from kal.ui import analyse, get_fst, initial_word, load_fst_or_stop, translations_for  # noqa: E402

st.set_page_config(page_title="Breakdown RAG", page_icon="🧭", layout="wide")


@st.cache_data(show_spinner=False, max_entries=2000)
def candidates_for(word: str, index: int, slots: tuple[str, ...]) -> list[rag.Candidate]:
    return rag.gather_candidates(word, index, get_fst(), list(slots))


@st.cache_data(show_spinner=False, max_entries=500)
def ask_model(model: str, messages_json: str) -> dict:
    return rag.select(rag.get_client(), model, json.loads(messages_json))


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------

st.title("Breakdown RAG")
st.caption(
    "The giella-kal transducers retrieve every verified stage and variation of each word; "
    "an OpenAI model then picks the steps that matter to a learner and glosses them. "
    "Every Greenlandic form shown comes from the generator, never from the model."
)

fst = load_fst_or_stop()

with st.sidebar:
    default = rag.default_model()
    models = rag.MODELS if default in rag.MODELS else [default, *rag.MODELS]
    model = st.selectbox("OpenAI model", models, index=models.index(default))

query_word = initial_word()
with st.form("rag"):
    c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
    sentence = c1.text_input("Greenlandic sentence or word", value=query_word)
    c2.form_submit_button("Break down", type="primary", use_container_width=True)
sentence = sentence.strip()
if not sentence:
    st.stop()
if sentence != query_word:
    st.query_params["lookup"] = sentence
st.session_state["word"] = sentence

o1, o2, o3 = st.columns([1, 1, 2])
contrasts = o1.checkbox("Suggest contrasting forms", value=True,
                        help="Let the model add a related form when the contrast teaches something "
                             "(e.g. biileqarpunga 'I have a car' next to biileqarnanga 'I don't have a car').")
use_hints = o2.checkbox("Google Translate hints", value=True,
                        help="Send machine translations of each candidate to the model as hints.")
slots = o3.multiselect("Alternatives may change", list(SLOTS), default=list(SLOTS),
                       format_func=lambda s: SLOTS[s][0])

words = rag.tokenize(sentence)
if not words:
    st.warning("No Greenlandic words found in the input.")
    st.stop()

unknown = [w for w in words if not analyse(w)]
if unknown:
    st.warning("No analysis found for: " + ", ".join(f"**{w}**" for w in unknown))
words = [w for w in words if w not in unknown]
if not words:
    st.stop()

with st.spinner("Retrieving forms from the transducers …"):
    cands = [c for i, w in enumerate(words) for c in candidates_for(w, i, tuple(slots))]
# cached objects are shared between runs: copy before attaching hints
cands = [rag.Candidate(**vars(c)) for c in cands]

if use_hints:
    def translate(texts: list[str]) -> list[str] | None:
        translations, message = translations_for(texts, "en")
        if message:
            st.caption(message.replace(" Showing grammatical descriptions instead.", " Continuing without hints."))
        return translations
    rag.attach_hints(cands, translate)

messages = rag.build_messages(sentence, words, cands, include_contrasts=contrasts)

result: dict | None = None
breakdowns: list[rag.WordBreakdown] = []
try:
    with st.spinner(f"Asking {model} …"):
        result = ask_model(model, json.dumps(messages, ensure_ascii=False))
except rag.RagError as exc:
    st.error(f"{exc}\n\nShowing the retrieved candidates only.")

if result is not None:
    breakdowns, warnings = rag.resolve(result, cands, words)
    for w in warnings:
        st.caption(f"⚠️ {w}")
    md = rag.to_markdown(breakdowns, result.get("sentence_meaning", ""))
    st.subheader("Breakdown")
    if md:
        st.markdown(md)
        st.download_button("Download Markdown", md.encode("utf-8"),
                           file_name=f"breakdown-{'-'.join(words)[:60]}.md", mime="text/markdown")
    else:
        st.info("The model selected no steps.")

chosen = {s.candidate.id: ("contrast" if s.contrast else "step") for wb in breakdowns for s in wb.steps}
df = pd.DataFrame({
    "Word": [words[c.word_index] for c in cands],
    "Selected": [chosen.get(c.id, "") for c in cands],
    "Form": [c.form for c in cands],
    "Kind": [c.kind for c in cands],
    "Reading": [c.reading + 1 for c in cands],
    "Grammar": [c.grammar for c in cands],
    "Hint": [c.hint or "" for c in cands],
    "Analysis": [c.analysis for c in cands],
    "Id": [c.id for c in cands],
})
with st.expander(f"Candidates sent to the model ({len(cands)})", expanded=result is None):
    st.dataframe(df, hide_index=True, use_container_width=True)
if result is not None:
    with st.expander("Model response (JSON)"):
        st.json(result)
