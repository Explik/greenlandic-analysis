"""Greenlandic word analyser & generator (giella-kal) – Streamlit app.

Run with:  streamlit run app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kal import tags as T  # noqa: E402
from kal.fst import MODELS_DIR, KalFST  # noqa: E402
from scripts.download_models import download_models, models_present  # noqa: E402

DEFAULT_WORD = "Ilinniartissavassilu"
NONE = None  # sentinel for "no value" in dropdowns

st.set_page_config(page_title="Kalaallisut analyser & generator", page_icon="🧊", layout="wide")


# --------------------------------------------------------------------------
# Resources
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def labelled(table: dict[str, str], none_label: str = "—"):
    """format_func for selectboxes: 'Ind – indicative'."""
    def fmt(v):
        if v is None:
            return none_label
        desc = table.get(v, "")
        return f"{v} – {desc}" if desc else v
    return fmt


def options_with(current: str | None, table: dict[str, str], allow_none: bool = True) -> list:
    opts: list = ([NONE] if allow_none else []) + list(table)
    if current is not None and current not in opts:
        opts.append(current)
    return opts


def init(key: str, value) -> None:
    if key not in st.session_state:
        st.session_state[key] = value


def same_word(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


# --------------------------------------------------------------------------
# Header & input
# --------------------------------------------------------------------------

st.title("Kalaallisut word analyser & generator")
st.caption(
    "Morphological analysis and generation for West Greenlandic, using the "
    "[giella-kal](https://github.com/giellalt/lang-kal) finite-state transducers "
    "(Oqaasileriffik / GiellaLT)."
)

try:
    fst = get_fst()
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not load the giella-kal transducers: {exc}\n\nRun `python scripts/download_models.py`.")
    st.stop()

with st.sidebar:
    st.header("About")
    st.markdown(
        "1. **Analyse** splits a word into root, derivational affixes and inflection "
        "(like Oqaasileriffik's *lookup*).\n"
        "2. **Generate back** feeds the chosen analysis to the generator.\n"
        "3. **Generator** exposes each grammatical slot as a dropdown "
        "(like Oqaasileriffik's *lookdown*) so you can build new forms."
    )
    version_file = MODELS_DIR / "VERSION"
    if version_file.exists():
        st.caption(f"Model: `{version_file.read_text(encoding='utf8').strip()}`")
    st.caption("Glosses are approximate English descriptions.")

query_word = st.query_params.get("lookup", DEFAULT_WORD)
with st.form("lookup"):
    c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
    word = c1.text_input("Greenlandic word", value=query_word, placeholder="e.g. Ilinniartissavassilu")
    c2.form_submit_button("Perform analysis", type="primary", use_container_width=True)
word = word.strip()
if word and word != query_word:
    st.query_params["lookup"] = word

if not word:
    st.stop()

readings = analyse(word)

# --------------------------------------------------------------------------
# 1. Analysis
# --------------------------------------------------------------------------

st.header("1 · Analysis")
if not readings:
    st.warning(f"No analysis found for **{word}**. Check the spelling (the analyser expects modern orthography).")
    st.stop()

st.markdown(f"**{word}** — {len(readings)} reading{'s' if len(readings) != 1 else ''}")
st.code("\n".join(a for a, _ in readings), language=None)

idx = st.radio(
    "Choose a reading to work with",
    options=range(len(readings)),
    format_func=lambda i: readings[i][0],
    key=f"reading:{word}",
)
selected = readings[idx][0]
parsed = T.parse(selected)

# Visual morpheme strip
strip = [f"`{parsed.root.form}`"] + [f"`{d.form}`" for d in parsed.derivations]
infl = "+".join(x for x in (parsed.pos, parsed.mood, parsed.case, parsed.number,
                             parsed.person, parsed.possessor, parsed.obj) if x)
if infl:
    strip.append(f"`{infl}`")
if parsed.clitics:
    strip.append(f"`{'+'.join(parsed.clitics)}`")
st.markdown("**Morphemes:** " + "  →  ".join(strip))

df = pd.DataFrame(T.morpheme_rows(selected))
df["morpheme"] = df["morpheme"].map(lambda m: "" if m is None else str(m))
st.dataframe(
    df.rename(columns={"morpheme": "#", "tag": "Tag", "type": "Type", "meaning": "Meaning"}),
    hide_index=True,
    use_container_width=True,
)

# --------------------------------------------------------------------------
# 2. Generate the original word back
# --------------------------------------------------------------------------

st.header("2 · Generate back")
forms = generate(selected)
st.code(selected, language=None)
if not forms:
    st.error("The generator produced no form for this analysis.")
else:
    for f in forms:
        if same_word(f, word):
            st.success(f"**{f}** — matches the input word ✅")
        else:
            st.info(f"**{f}** — alternative form")
    if not any(same_word(f, word) for f in forms):
        st.warning("None of the generated forms match the input exactly (the input may be a non-normative spelling).")

# --------------------------------------------------------------------------
# 3. Generator dropdowns (lookdown)
# --------------------------------------------------------------------------

st.header("3 · Generator")
st.caption(
    "Each grammatical slot of the chosen reading is a dropdown. Change any of them to generate a new word. "
    "Mood and subject are required for intransitive verbs; mood, subject and object for transitive verbs; "
    "case and number for nouns."
)

P = f"gen:{word}:{idx}:"  # state key prefix – a new reading gets fresh dropdowns

top_l, top_r = st.columns([5, 1], vertical_alignment="bottom")
if top_r.button("↺ Reset to analysis", use_container_width=True):
    for k in [k for k in st.session_state if str(k).startswith(P)]:
        del st.session_state[k]
    st.rerun()

# -- defaults from the parsed analysis ------------------------------------
init(P + "stem", parsed.root.form)
init(P + "stem_tags", "+".join(parsed.root.tags))
init(P + "derivs", [
    {"id": i, "affix": d.form, "der": d.der, "tags": "+".join(d.tags)}
    for i, d in enumerate(parsed.derivations)
])
init(P + "next_id", len(parsed.derivations))
init(P + "pos", parsed.pos)
init(P + "mood", parsed.mood)
init(P + "person", parsed.person)
init(P + "obj", parsed.obj)
init(P + "case", parsed.case)
init(P + "number", parsed.number)
init(P + "poss", parsed.possessor)
init(P + "clitic", parsed.clitic_chain)
init(P + "extra", "+".join(parsed.extra))

affixes = get_affixes()

# -- stem ----------------------------------------------------------------
s1, s2 = top_l.columns([2, 2])
s1.text_input("Stem (lemma)", key=P + "stem")
s2.text_input("Stem tags", key=P + "stem_tags", help="e.g. Gram/IV, Gram/TV — joined with '+'")

# -- derivations ----------------------------------------------------------
st.subheader("Affixes to apply", divider="gray")
derivs: list[dict] = st.session_state[P + "derivs"]
if not derivs:
    st.caption("No derivational affixes.")
remove_id = None
for d in derivs:
    rid = d["id"]
    c_aff, c_der, c_tags, c_rm = st.columns([3, 2, 2, 0.6], vertical_alignment="bottom")
    aff_opts = affixes if d["affix"] in affixes else [d["affix"], *affixes]
    init(f"{P}aff:{rid}", d["affix"])
    init(f"{P}der:{rid}", d["der"])
    init(f"{P}dtags:{rid}", d["tags"])
    d["affix"] = c_aff.selectbox(
        "Affix", aff_opts, key=f"{P}aff:{rid}",
        format_func=lambda a: f"{a} – {T.AFFIX_GLOSSES[a]}" if a in T.AFFIX_GLOSSES else a,
    )
    der_opts = options_with(d["der"], T.DER_TYPES)
    d["der"] = c_der.selectbox("Derivation", der_opts, key=f"{P}der:{rid}", format_func=labelled(T.DER_TYPES))
    d["tags"] = c_tags.text_input("Tags", key=f"{P}dtags:{rid}", help="e.g. Gram/TV")
    if c_rm.button("✕", key=f"{P}rm:{rid}", help="Remove this affix"):
        remove_id = rid

if remove_id is not None:
    st.session_state[P + "derivs"] = [d for d in derivs if d["id"] != remove_id]
    st.rerun()

if st.button("＋ Add affix"):
    nid = st.session_state[P + "next_id"]
    st.session_state[P + "next_id"] = nid + 1
    derivs.append({"id": nid, "affix": "NIAR", "der": "Der/vv", "tags": ""})
    st.rerun()

# -- inflection ----------------------------------------------------------
st.subheader("Inflection", divider="gray")
pos = st.selectbox("Part of speech", options_with(st.session_state[P + "pos"], T.POS), key=P + "pos",
                   format_func=labelled(T.POS))

mood = person = obj = case = number = poss = None
if pos == "V":
    c1, c2, c3, c4 = st.columns(4)
    mood = c1.selectbox("Mood to apply", options_with(st.session_state[P + "mood"], T.MOODS),
                        key=P + "mood", format_func=labelled(T.MOODS))
    person = c2.selectbox("Person to apply (subject)", options_with(st.session_state[P + "person"], T.PERSONS),
                          key=P + "person", format_func=labelled(T.PERSONS))
    obj = c3.selectbox("Object to apply", options_with(st.session_state[P + "obj"], T.OBJECTS),
                       key=P + "obj", format_func=labelled(T.OBJECTS, "— (intransitive)"))
    clitic_col = c4
elif pos in ("N", "Pron", "Prop", "Num"):
    c1, c2, c3, c4 = st.columns(4)
    case = c1.selectbox("Case", options_with(st.session_state[P + "case"], T.CASES),
                        key=P + "case", format_func=labelled(T.CASES))
    number = c2.selectbox("Number", options_with(st.session_state[P + "number"], T.NUMBERS),
                          key=P + "number", format_func=labelled(T.NUMBERS))
    poss = c3.selectbox("Possessor", options_with(st.session_state[P + "poss"], T.POSSESSORS),
                        key=P + "poss", format_func=labelled(T.POSSESSORS, "— (none)"))
    clitic_col = c4
else:
    clitic_col = st.columns(4)[0]

clitic = clitic_col.selectbox("Clitic to apply", options_with(st.session_state[P + "clitic"], T.CLITICS),
                              key=P + "clitic", format_func=labelled(T.CLITICS, "— (none)"))

with st.expander("Advanced: extra trailing tags"):
    st.text_input("Extra tags (appended after clitics)", key=P + "extra")


# -- assemble & generate -------------------------------------------------
def split_tags(s: str) -> list[str]:
    return [t.strip() for t in s.replace(" ", "+").split("+") if t.strip()]


built = T.Analysis(
    root=T.Morpheme(st.session_state[P + "stem"].strip(), tags=split_tags(st.session_state[P + "stem_tags"])),
    derivations=[T.Morpheme(d["affix"], d["der"], split_tags(d["tags"])) for d in derivs],
    pos=pos, mood=mood, case=case, number=number, person=person, possessor=poss, obj=obj,
    clitics=split_tags(clitic or ""),
    extra=split_tags(st.session_state[P + "extra"]),
)
build_string = T.assemble(built)

st.subheader("Result", divider="gray")
st.markdown("**Build string**")
st.code(build_string, language=None)
results = generate(build_string) if built.root.form else []
st.markdown("**Resulting word**")
if results:
    for f in results:
        suffix = "  _(same as input)_" if same_word(f, word) else ""
        st.markdown(f"### {f}{suffix}")
    re_readings = [a for a, _ in analyse(results[0])]
    if re_readings:
        with st.expander(f"Analyses of “{results[0]}”"):
            st.code("\n".join(re_readings), language=None)
else:
    st.error("No form generated — this combination is not valid (e.g. a transitive verb needs an object, "
             "an intransitive one must not have one).")
