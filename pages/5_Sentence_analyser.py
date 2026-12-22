"""Sentence analyser: every word of a Greenlandic, Hungarian, Mongolian or Georgian sentence built up one ending at a time."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agg import sentence as S  # noqa: E402
from agg.profiles import LANGUAGES  # noqa: E402
from agg.translate import METHODS, translate_contrast, translate_sentence, translate_steps  # noqa: E402
from agg.ui import (LABELS, STATUS, get_checker, google_for, llm_for, load_morph_or_stop,  # noqa: E402
                    sentence_llm_for, steps_editor, underlying_ready)
from kal.rag import MODELS, default_model  # noqa: E402

st.set_page_config(page_title="Sentence analyser", page_icon="🧩", layout="wide")

EXAMPLES = {
    "kal": "Kalaallisut oqalussinnaavunga.",
    "hun": "Holnap a barátommal moziba megyünk.",
    "khk": "Сайн байцгаана уу? Би гэрээсээ явсан.",
    "kat": "სახლებში დავწერთ.",
}


@st.cache_data(show_spinner=False, max_entries=2000)
def analyse_word(code: str, token: str, reading: int | None, with_contrast: bool) -> S.WordResult:
    return S.analyse_word(token, LANGUAGES[code], load_morph_or_stop(code), get_checker(code),
                          reading=reading, with_contrast=with_contrast)


st.title("Sentence analyser")
st.caption(
    "Splits a Greenlandic, Hungarian, Mongolian or Georgian sentence into words and builds every word up "
    "from its base form one ending at a time, like the endings builder: the "
    "[giella-kal](https://github.com/giellalt/lang-kal) transducers for Greenlandic, "
    "[Apertium](https://apertium.org) for the others. The sentence and every step are translated into English."
)

c1, c2, c3 = st.columns([2, 2, 2])
code = c1.selectbox("Language", list(LANGUAGES), format_func=LABELS.get, key="sa-lang")
method = c2.selectbox("Translation", list(METHODS), format_func=METHODS.get, key="sa-method")
model = c3.selectbox("LLM model", MODELS, index=MODELS.index(default_model()) if default_model() in MODELS else 0,
                     disabled=method == "google", key="sa-model")
lang = LANGUAGES[code]
st.caption(lang.note)

morph = load_morph_or_stop(code)
get_checker(code)
if lang.engine == "giella" and not underlying_ready():
    st.info("The ending notation is unavailable: the giella-kal lexicons could not be read. "
            "Run `python scripts/build_underlying.py`.")

with st.form("sentence"):
    f1, f2 = st.columns([4, 1], vertical_alignment="bottom")
    text = f1.text_input(f"{lang.name} sentence", value=st.session_state.get(f"sa-text:{code}", EXAMPLES[code]))
    f2.form_submit_button("Analyse", type="primary", use_container_width=True)
show_contrast = lang.contrast is not None and st.toggle(
    "Show the opposite form for contrast (positive ↔ negative)", value=True, key="sa-contrast",
    help=lang.contrast_help)
text = text.strip()
if not text:
    st.stop()
st.session_state[f"sa-text:{code}"] = text

tokens = S.tokenize(text, lang, morph)
if not tokens:
    st.warning(f"No {lang.name} words found in the input.")
    st.stop()

google = google_for(lang) if method in ("google", "auto") else None
llm = llm_for(model) if method in ("llm", "auto") else None
sentence_llm = sentence_llm_for(model) if method in ("llm", "auto") else None

# --------------------------------------------------------------------------
# Analyse and translate every word
# --------------------------------------------------------------------------

result = S.SentenceResult(text)
messages: list[str] = []
with st.spinner("Analysing and translating …"):
    result.translation, msgs = translate_sentence(text, lang, method, google=google, llm=sentence_llm)
    messages += msgs
    for i, token in enumerate(tokens):
        chosen = st.session_state.get(f"sa-reading:{code}:{i}:{token}")
        w = analyse_word(code, token, chosen, show_contrast)
        messages += translate_steps(w.steps, lang, method, google=google, llm=llm)
        messages += translate_contrast(w.contrast, lang, method, google=google, llm=llm)
        result.words.append(w)
for m in dict.fromkeys(messages):
    st.info(m)

st.subheader("Sentence")
st.markdown(f"**{text}**")
if result.translation:
    st.markdown(f"*{result.translation}*")
else:
    st.caption("No translation of the whole sentence is available.")

unknown = [w.token for w in result.words if w.status == S.STATUS_UNKNOWN]
if unknown:
    st.warning(f"Not in the {lang.name} dictionary: " + ", ".join(f"**{t}**" for t in unknown))

overview = pd.DataFrame({
    "#": range(1, len(result.words) + 1),
    "Word": [w.token for w in result.words],
    "Translation": [w.final.translation or "" for w in result.words],
    "Endings": [S.learner_line(w.steps, lang) if w.status == S.STATUS_BUILT else "" for w in result.words],
    "Analysis": [w.analysis for w in result.words],
    "Status": ["" if w.status == S.STATUS_BUILT else STATUS[w.status] for w in result.words],
})
st.dataframe(overview, hide_index=True, use_container_width=True)

# --------------------------------------------------------------------------
# One section per word
# --------------------------------------------------------------------------

st.subheader("Words")
meanings: list[list[str] | None] = []
frames: list[pd.DataFrame] = []
for i, w in enumerate(result.words):
    title = f"{i + 1}. {w.token}" + (f" — {w.final.translation}" if w.final.translation else "")
    with st.expander(title, expanded=len(result.words) <= 4):
        if len(w.readings) > 1:
            st.radio("Reading", range(len(w.readings)), index=w.reading, format_func=lambda r, w=w: w.readings[r],
                     key=f"sa-reading:{code}:{i}:{w.token}", horizontal=False)
        if w.status == S.STATUS_UNKNOWN:
            source = "giella-kal" if lang.engine == "giella" else "Apertium"
            st.info(f"No analysis found: the {source} {lang.name} dictionary may not contain *{w.token}*.")
        elif w.status == S.STATUS_UNSUPPORTED:
            kinds = ", ".join(sorted(lang.pos_supported or ()))
            st.info(f"Analysed as **{w.pos}**: the endings builder supports only these parts of speech "
                    f"for {lang.name}: {kinds}.")
        else:
            st.markdown(S.learner_line(w.steps, lang))
        edited = steps_editor(w.steps, key=f"sa-table:{code}:{i}:{w.token}:{w.reading}:{method}")
        if w.contrast:
            st.caption(S.contrast_line(w.contrast, lang))
        meanings.append(list(edited["Translation"]))
        frames.append(edited.assign(Word=w.token, **{"#": i + 1}))

# --------------------------------------------------------------------------
# For learners
# --------------------------------------------------------------------------

markdown = S.to_markdown(result, lang, meanings)
st.subheader("For learners")
st.caption("Each word's first line shows its original endings: **+** simply added, **-** eats the stem's last "
           "consonant, **±** the ending itself changes (e.g. Hungarian *-val* assimilating: /bot ±val/ → *bottal*).")
with st.container(border=True):
    st.markdown(markdown)
st.code(markdown, language="markdown")

table = pd.concat(frames, ignore_index=True)
table = table[["#", "Word", *[c for c in table.columns if c not in ("#", "Word")]]]
stem = "-".join(tokens[:4]).replace(" ", "-")
d1, d2, _ = st.columns([1, 1, 3])
d1.download_button("Download CSV", table.to_csv(index=False).encode("utf-8"),
                   file_name=f"sentence-{stem}.csv", mime="text/csv")
d2.download_button("Download Markdown", markdown.encode("utf-8"),
                   file_name=f"sentence-{stem}.md", mime="text/markdown")
