"""Breakdown page: build a word up stage by stage, with translations."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kal import translate as tr  # noqa: E402
from kal.breakdown import breakdown, describe  # noqa: E402
from kal.ui import analyse, initial_word, load_fst_or_stop  # noqa: E402

st.set_page_config(page_title="Word breakdown", page_icon="🪜", layout="wide")

TARGETS = {"en": "English", "da": "Danish"}


@st.cache_resource(show_spinner=False)
def translation_session():
    """Session authorised with Application Default Credentials (not cached on failure)."""
    return tr.get_session()


@st.cache_data(show_spinner=False, max_entries=2000)
def cached_translate(texts: tuple[str, ...], target: str) -> list[str]:
    return tr.translate(list(texts), translation_session(), target=target)


def translations_for(texts: list[str], target: str) -> tuple[list[str] | None, str | None]:
    """Return (translations, message). translations is None when unavailable."""
    try:
        with st.spinner("Translating with Google Translate …"):
            return cached_translate(tuple(texts), target), None
    except (tr.TranslationError, OSError) as exc:
        return None, f"Google Translate unavailable: {exc} Showing grammatical descriptions instead."


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------

st.title("Word breakdown")
st.caption(
    "Peels morphemes off the analysis and regenerates every intermediate word with the "
    "giella-kal generator, showing how the word is built up stage by stage."
)

fst = load_fst_or_stop()

query_word = initial_word()
with st.form("breakdown"):
    c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
    word = c1.text_input("Greenlandic word", value=query_word)
    c2.form_submit_button("Break down", type="primary", use_container_width=True)
word = word.strip()
if not word:
    st.stop()
if word != query_word:
    st.query_params["lookup"] = word
same_as_before = st.session_state.get("word") == word
st.session_state["word"] = word

readings = analyse(word)
if not readings:
    st.warning(f"No analysis found for **{word}**.")
    st.stop()

default_reading = st.session_state.get("reading", 0) if same_as_before else 0
default_reading = min(default_reading, len(readings) - 1)
idx = st.radio(
    "Reading",
    options=range(len(readings)),
    index=default_reading,
    format_func=lambda i: readings[i][0],
    key=f"bd-reading:{word}",
)
st.session_state["reading"] = idx
analysis = readings[idx][0]

o1, o2, _ = st.columns([1, 1, 3])
show_all = o1.checkbox("Show root stems too", value=False,
                       help="Also list stems that cannot yet form a word with this inflection (e.g. ilinniar-).")
target = o2.selectbox("Translate into", list(TARGETS), format_func=TARGETS.get)

stages = breakdown(analysis, fst, word=word, show_all_stems=show_all)
descriptions = [describe(s.added) for s in stages]
translations, message = translations_for([s.translatable for s in stages], target)
if message:
    st.info(message)

df = pd.DataFrame({
    "Stage": [s.surface for s in stages],
    "New information": translations if translations else descriptions,
    "Grammar added": descriptions,
    "Translated from": [s.translatable if s.kind == "stem" else "" for s in stages],
    "Analysis": [s.analysis for s in stages],
})

st.subheader("Breakdown")
edited = st.data_editor(
    df,
    hide_index=True,
    use_container_width=True,
    disabled=["Stage", "Grammar added", "Translated from", "Analysis"],
    column_config={
        "New information": st.column_config.TextColumn(help="Editable – refine the translation here."),
        "Translated from": st.column_config.TextColumn(
            help="Bare stems can't be translated, so their citation form (3rd person indicative) is used."),
    },
    key=f"bd-table:{word}:{idx}:{show_all}:{target}:{bool(translations)}",
)

st.subheader("Summary")
st.table(edited[["Stage", "New information"]].set_index("Stage"))

st.download_button(
    "Download CSV",
    edited.to_csv(index=False).encode("utf-8"),
    file_name=f"breakdown-{word}.csv",
    mime="text/csv",
)
