"""Greenlandic word analyser & generator (giella-kal) – Streamlit app.

Run with:  streamlit run app.py

This is the home page: it describes each page. The tools themselves live in pages/.
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kal.fst import MODELS_DIR  # noqa: E402

st.set_page_config(page_title="Kalaallisut analyser & generator", page_icon="🧊", layout="wide")

st.title("Kalaallisut word analyser & generator")
st.caption(
    "Morphological analysis and generation for West Greenlandic, using the "
    "[giella-kal](https://github.com/giellalt/lang-kal) finite-state transducers "
    "(Oqaasileriffik / GiellaLT). Pick a page below or in the sidebar. "
    "All pages share the word you last entered."
)

PAGES = [
    (
        "pages/0_Reverse_lookup.py", "Reverse lookup", "🔍",
        "Splits a word into its root, derivational affixes, inflection and clitics, like "
        "Oqaasileriffik's *lookup*. Choose one of its readings, check that the generator gives "
        "the word back, then change any grammatical slot (stem, affixes, mood, subject, object, "
        "case, number, possessor, clitic) from a dropdown to generate a new word, like "
        "Oqaasileriffik's *lookdown*.",
    ),
    (
        "pages/1_Breakdown_table.py", "Breakdown table", "🪜",
        "Builds the word up stage by stage: morphemes are peeled off the analysis one at a time "
        "and every intermediate word is regenerated (*Ilinniartip-* → *Ilinniartippassi* → "
        "*Ilinniartissavassi* → *Ilinniartissavassilu*). Each stage is translated to English or "
        "Danish with Google Translate, or, without credentials, described grammatically. "
        "The table can be edited and downloaded as CSV.",
    ),
    (
        "pages/2_Breakdown_map.py", "Breakdown map", "🕸️",
        "Draws the breakdown as an interactive graph. The stages run from START to END; each "
        "stage branches into alternative words that swap one ending (subject, object, mood, case, "
        "number, possessor or clitic), and the word's other readings are drawn too. Only forms the "
        "generator accepts appear. A table below lists every word on the map and can be "
        "downloaded as CSV.",
    ),
    (
        "pages/3_Breakdown_RAG.py", "Breakdown RAG", "🧭",
        "Gives a short breakdown for a learner, for a single word or a whole sentence. The "
        "transducers retrieve verified candidate forms (stages, alternative endings, the word "
        "without an affix); an OpenAI model picks the ones a learner needs, glosses them and may "
        "add contrasting forms. Every Greenlandic form shown comes from the generator, never from "
        "the model. Needs an OpenAI API key; the result can be downloaded as Markdown.",
    ),
    (
        "pages/4_Endings_builder.py", "Endings builder (Greenlandic, Hungarian, Mongolian, Georgian)", "🧱",
        "Splits a Greenlandic, Hungarian, Mongolian or Georgian word into its chain of endings and builds "
        "it up again one ending at a time (*ateq* → *ateqar-* → *ateqarpoq*; *ház* → *házak* → *házaim* → "
        "*házaimban*), using the giella-kal transducers for Greenlandic and Apertium for the others. "
        "Greenlandic endings are identified in learner notation (*ateq -QAR {+vuq}*). Every step is translated into English (Google Translate, an OpenAI model, or "
        "both), and Hungarian sound changes are explained (*bot* + *-val* → *bottal*). Hungarian forms "
        "are checked with a spell checker. Georgian verbs are built from their bare form "
        "(*დაწერ* → *დავწერ* → *დავწერთ*), for 35 regular verbs.",
    ),
    (
        "pages/5_Sentence_analyser.py", "Sentence analyser (Greenlandic, Hungarian, Mongolian, Georgian)", "🧩",
        "Takes a whole sentence in any of the endings builder's languages and builds up every word one "
        "ending at a time (*Holnap a barátommal moziba megyünk*: /barát +om ±val/ → *barátommal*, "
        "/mozi +ba/ → *moziba* …). The sentence is translated as a whole, and every step of every word "
        "too. Each word gets its own table and reading choice; words the dictionary lacks are marked. "
        "The breakdown can be downloaded as Markdown or CSV.",
    ),
]

for path, label, icon, description in PAGES:
    with st.container(border=True):
        st.page_link(path, label=f"**{label}**", icon=icon)
        st.markdown(description)

version_file = MODELS_DIR / "VERSION"
if version_file.exists():
    st.caption(f"Model: `{version_file.read_text(encoding='utf8').strip()}`")
