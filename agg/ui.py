"""Cached Streamlit resources and shared widgets for the endings builder and sentence analyser pages."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from kal import translate as tr
from kal import underlying as U
from kal.fst import KalFST
from scripts import download_models as giella
from scripts.build_underlying import build_underlying
from scripts.download_apertium import download_models, models_present

from . import translate as agt
from .att import ApertiumMorph
from .build import Step
from .profiles import LANGUAGES, Language
from .speller import load_checker

LABELS = {"kal": "Greenlandic", "hun": "Hungarian", "khk": "Mongolian (Khalkha)", "kat": "Georgian"}


@st.cache_resource(show_spinner=False)
def get_morph(code: str) -> ApertiumMorph | KalFST:
    if LANGUAGES[code].engine == "giella":
        if not giella.models_present():
            with st.spinner("Downloading giella-kal transducers from GitHub (first run only) …"):
                giella.download_models(log=lambda *_: None)
        with st.spinner("Loading transducers …"):
            return KalFST()
    if not models_present(code):
        with st.spinner(f"Downloading the Apertium {LANGUAGES[code].name} transducers (first run only) …"):
            download_models([code], log=lambda *_: None)
    with st.spinner("Loading transducers …"):
        return ApertiumMorph.load(LANGUAGES[code].model_dir, LANGUAGES[code].like,
                                  LANGUAGES[code].preverbs)


@st.cache_resource(show_spinner=False)
def get_checker(code: str):
    if code != "hun":
        return None
    with st.spinner("Loading the Hungarian spell checker …"):
        return load_checker(LANGUAGES[code].model_dir / "hu_HU")


def load_morph_or_stop(code: str) -> ApertiumMorph | KalFST:
    try:
        return get_morph(code)
    except Exception as exc:  # noqa: BLE001
        if LANGUAGES[code].engine == "giella":
            st.error(f"Could not load the giella-kal transducers: {exc}\n\n"
                     "Run `python scripts/download_models.py`.")
        else:
            st.error(f"Could not load the Apertium transducers: {exc}\n\n"
                     f"Run `python scripts/download_apertium.py {code}`.")
        st.stop()


@st.cache_resource(show_spinner=False)
def underlying_ready() -> bool:
    """Build ``models/underlying.json`` from the giella-kal lexicons if it is missing."""
    if not U.available():
        try:
            with st.spinner("Reading underlying morpheme forms from the giella-kal lexicons (first run only) …"):
                build_underlying(log=lambda *_: None)
        except Exception:  # noqa: BLE001 - the notation is optional; the builder works without it
            return False
    return U.available()


@st.cache_resource(show_spinner=False)
def _google_session():
    return tr.get_session()


@st.cache_data(show_spinner=False, max_entries=2000)
def _google(texts: tuple[str, ...], source: str) -> list[str]:
    return tr.translate(list(texts), _google_session(), target="en", source=source)


def google_for(lang: Language):
    def run(texts: list[str]) -> list[str]:
        return _google(tuple(texts), lang.translate_code)
    return run


@st.cache_data(show_spinner=False, max_entries=2000)
def _llm(code: str, steps_key: tuple, model: str) -> list[str | None]:
    from kal.rag import get_client
    steps = [Step(form, analysis, ending=ending, gloss=gloss, note=note)
             for form, analysis, ending, gloss, note in steps_key]
    return agt.openai_translator(get_client(), model)(steps, LANGUAGES[code])


def llm_for(model: str):
    def run(steps: list[Step], lang: Language) -> list[str | None]:
        key = tuple((s.form, s.analysis, s.ending, s.gloss, s.note) for s in steps)
        return _llm(lang.code, key, model)
    return run


@st.cache_data(show_spinner=False, max_entries=500)
def _llm_sentence(code: str, sentence: str, model: str) -> str:
    from kal.rag import get_client
    return agt.openai_sentence_translator(get_client(), model)(sentence, LANGUAGES[code])


def sentence_llm_for(model: str):
    def run(sentence: str, lang: Language) -> str:
        return _llm_sentence(lang.code, sentence, model)
    return run


# --------------------------------------------------------------------------
# The steps table
# --------------------------------------------------------------------------

STATUS = {
    "verified": "✓ verified",
    "generated": "generated",
    "corrected": "✎ corrected",
    "unverified": "⚠ unverified form",
    "lemma": "stem",
    "unknown": "not in the dictionary",
    "unsupported": "not broken down",
}

COLUMN_CONFIG = {
    "Translation": st.column_config.TextColumn(help="Editable – refine the translation here."),
    "Notation": st.column_config.TextColumn(
        help="+ the ending is simply added (also after a changed stem: kéz +ek → kezek); - it eats "
             "the stem's last consonant (or a default ending); ± the ending itself changes "
             "(assimilation). A trailing hyphen marks a prefix: Georgian ვ- (დაწერ → დავწერ). "
             "Greenlandic: affixes in capitals (-QAR, +TIP); {+vuq} an ending whose shape depends "
             "on the stem; ÷ and = further boundaries from the giella-kal lexicons."),
    "Form check": st.column_config.TextColumn(
        help="verified: accepted by a spell checker (Hungarian), or for Greenlandic, the identified "
             "endings rebuild the form; corrected: the generator's form was "
             "rejected and the rule-built form was accepted; generated: produced by the transducer, "
             "no spell checker for this language."),
}


def steps_frame(steps: list[Step]) -> pd.DataFrame:
    return pd.DataFrame({
        "Step": range(len(steps)),
        "Form": [s.form for s in steps],
        "Translation": [s.translation or "" for s in steps],
        "Ending": [s.ending for s in steps],
        "Notation": [s.notation for s in steps],
        "Meaning of the ending": [s.gloss for s in steps],
        "Note": [s.note for s in steps],
        "Form check": [STATUS.get(s.status, s.status) for s in steps],
        "Analysis": [s.analysis for s in steps],
    })


def steps_editor(steps: list[Step], key: str) -> pd.DataFrame:
    """The steps as a table whose Translation column can be edited; returns the edited table."""
    df = steps_frame(steps)
    return st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        disabled=[c for c in df.columns if c != "Translation"],
        column_config=COLUMN_CONFIG,
        key=key,
    )
