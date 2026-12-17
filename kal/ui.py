"""Cached Streamlit resources shared by all pages."""
from __future__ import annotations

import streamlit as st

from scripts.download_models import download_models, models_present

from . import tags as T
from . import translate as tr
from .fst import KalFST

DEFAULT_WORD = "Ilinniartissavassilu"


@st.cache_resource(show_spinner=False)
def get_fst() -> KalFST:
    if not models_present():
        with st.spinner("Downloading giella-kal transducers from GitHub (first run only) …"):
            download_models(log=lambda *_: None)
    with st.spinner("Loading transducers …"):
        return KalFST()


@st.cache_resource(show_spinner=False)
def get_affixes() -> list[str]:
    return T.affix_inventory(get_fst().generator_symbols())


@st.cache_data(show_spinner=False, max_entries=5000)
def analyse(word: str) -> list[tuple[str, float]]:
    return get_fst().analyse(word)


@st.cache_data(show_spinner=False, max_entries=5000)
def generate(analysis: str) -> list[str]:
    return get_fst().generate(analysis)


def load_fst_or_stop() -> KalFST:
    try:
        return get_fst()
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not load the giella-kal transducers: {exc}\n\n"
                 "Run `python scripts/download_models.py`.")
        st.stop()


def initial_word() -> str:
    """Word to pre-fill: ?lookup=… beats the word last used on another page."""
    return st.query_params.get("lookup") or st.session_state.get("word") or DEFAULT_WORD


# --------------------------------------------------------------------------
# Google Translate (Application Default Credentials)
# --------------------------------------------------------------------------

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
