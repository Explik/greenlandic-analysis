"""Cached Streamlit resources for the endings builder page."""
from __future__ import annotations

import streamlit as st

from kal import translate as tr
from scripts.download_apertium import download_models, models_present

from . import translate as agt
from .att import ApertiumMorph
from .build import Step
from .profiles import LANGUAGES, Language
from .speller import load_checker


@st.cache_resource(show_spinner=False)
def get_morph(code: str) -> ApertiumMorph:
    if not models_present(code):
        with st.spinner(f"Downloading the Apertium {LANGUAGES[code].name} transducers (first run only) …"):
            download_models([code], log=lambda *_: None)
    with st.spinner("Loading transducers …"):
        return ApertiumMorph.load(LANGUAGES[code].model_dir)


@st.cache_resource(show_spinner=False)
def get_checker(code: str):
    if code != "hun":
        return None
    with st.spinner("Loading the Hungarian spell checker …"):
        return load_checker(LANGUAGES[code].model_dir / "hu_HU")


def load_morph_or_stop(code: str) -> ApertiumMorph:
    try:
        return get_morph(code)
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not load the Apertium transducers: {exc}\n\n"
                 f"Run `python scripts/download_apertium.py {code}`.")
        st.stop()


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
