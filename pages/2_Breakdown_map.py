"""Breakdown map page: the build-up of a word as a graph, with alternative endings."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kal import tags as T  # noqa: E402
from kal.breakdown import breakdown, describe  # noqa: E402
from kal.graph import SLOTS, build_graph, filled_slots, readings_label, to_pyvis_html, word_key  # noqa: E402
from kal.ui import TARGETS, analyse, generate, initial_word, load_fst_or_stop, translations_for  # noqa: E402

st.set_page_config(page_title="Breakdown map", page_icon="🕸️", layout="wide")

GRAPH_HEIGHT = 680


class CachedGenerator:
    """The FST generator through Streamlit's cache (the graph makes many lookups)."""

    @staticmethod
    def generate(analysis: str) -> list[str]:
        return generate(analysis)


# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------

st.title("Breakdown map")
st.caption(
    "The first reading's stage-by-stage build-up runs down the middle (solid arrows add a "
    "morpheme). Each stage branches sideways into alternative words that swap one ending "
    "(dashed arrows), e.g. subject 1st person → 3rd person. The word's other readings are "
    "drawn too: each word appears once, so overlapping readings share nodes, and words only "
    "other readings reach are green, with alternatives of their own. Variations one swap "
    "apart are linked too (dotted orange lines; hover one for the swap). START and END mark "
    "where each reading begins and the word it builds. Each card shows the Greenlandic word "
    "on top and its translation below. Drag to pan, scroll to zoom, hover a word for its "
    "analysis."
)

load_fst_or_stop()
fst = CachedGenerator()

query_word = initial_word()
with st.form("alt-breakdown"):
    c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
    word = c1.text_input("Greenlandic word", value=query_word)
    c2.form_submit_button("Break down", type="primary", use_container_width=True)
word = word.strip()
if not word:
    st.stop()
if word != query_word:
    st.query_params["lookup"] = word
st.session_state["word"] = word

readings = analyse(word)
if not readings:
    st.warning(f"No analysis found for **{word}**.")
    st.stop()

# the first (most likely) reading is the main spine; the others are drawn alongside
idx = 0
analysis = readings[idx][0]

o1, o2, o3, o4 = st.columns([3, 1, 1, 1], vertical_alignment="bottom")
show_all = o2.checkbox("Show root stems too", value=False,
                       help="Also list stems that cannot yet form a word with this inflection.")
stages = breakdown(analysis, fst, word=word, show_all_stems=show_all)

# Slots offered: those some stage fills. Default: all of them except mood
# (changing the mood alone often needs other changes too).
available = [s for s in SLOTS if any(s in filled_slots(st_.analysis) for st_ in stages)]
slots = o1.multiselect(
    "Vary these endings",
    available,
    default=[s for s in available if s != "mood"],
    format_func=lambda s: SLOTS[s][0],
    key=f"ab-slots:{word}",
)
final_only = o3.checkbox("Branch from final word only", value=False)
link_variations = o3.checkbox(
    "Link variation chains", value=True,
    help="Break the variations down too, and connect those that build on each other "
         "(e.g. Ilinniartippaasi +SSA → Ilinniartissavaasi).")
link_mutations = o3.checkbox(
    "Link variations to each other", value=True,
    help="Swap one ending of each variation once more, and where that gives a word already "
         "on the map, link the two (e.g. Ilinniartippara ── 3SgO → 3PlO ── Ilinniartippakka).")
other_idx = [i for i in range(len(readings)) if i != idx]
show_readings = o3.checkbox(
    "Show other readings as spines", value=True, disabled=not other_idx,
    help="The other readings' breakdowns are drawn too. Each word appears once, so where "
         "readings pass through the same words their spines overlap; words only other "
         "readings reach go in columns to the right.")
target = o4.selectbox("Translate into", list(TARGETS), format_func=TARGETS.get)
free = o4.radio(
    "Layout", ["Free-form", "Columns"], horizontal=True,
    help="Free-form: a force-directed map from START (top) to END (bottom). Columns: the "
         "breakdown as a vertical spine with each stage's variations in a row below it.",
) == "Free-form"

other_stages = [breakdown(readings[i][0], fst, word=word, show_all_stems=show_all)
                for i in other_idx] if show_readings else []
numbers = [i + 1 for i in [idx] + (other_idx if show_readings else [])]

with st.spinner("Generating alternatives …"):
    graph = build_graph(stages, fst, slots, branch_final_only=final_only, word=word,
                        other_readings=other_stages, link_variations=link_variations,
                        link_mutations=link_mutations)

# --------------------------------------------------------------------------
# Tooltips: analysis, grammar, translation
# --------------------------------------------------------------------------

# the first stage (main reading first) that reached each word
by_id: dict[str, object] = {}
for spine in [stages, *other_stages]:
    for s in spine:
        by_id.setdefault(word_key(s.surface), s)
grammar = {n.id: describe(by_id[n.id].added) for n in graph.nodes if n.id in by_id}

texts = [by_id[n.id].translatable if n.id in by_id else n.surface for n in graph.nodes]
translations, message = translations_for(texts, target)
if message:
    st.info(message)

tooltips = {}
for i, n in enumerate(graph.nodes):
    lines = [n.surface, *(n.analyses or [n.analysis])]
    if n.readings:
        lines.append(readings_label([numbers[r] for r in n.readings]))
    if n.kind == "alt":
        new = n.change.split(" → ")[-1]
        lines.append(f"{n.change} ({T.gloss(new) or new})")
    elif grammar.get(n.id):
        lines.append(grammar[n.id])
    if translations:
        source = texts[i]
        via = f" (via {source})" if source.lower() != n.surface.lower().rstrip("-") else ""
        lines.append(f"{TARGETS[target]}: {translations[i]}{via}")
    tooltips[n.id] = "\n".join(lines)

# bottom half of each card: the translation, or without Google Translate the
# swap that made an alternative / what a stage adds
if translations:
    subtitles = dict(zip((n.id for n in graph.nodes), translations))
else:
    subtitles = {n.id: n.change if n.kind == "alt" else grammar.get(n.id, "") for n in graph.nodes}

n_alt = sum(n.kind == "alt" for n in graph.nodes)
n_links = sum(e.kind == "link" for e in graph.edges)
n_spines = 1 + len(other_stages)
st.caption(f"{n_spines} reading{'s' if n_spines > 1 else ''} · "
           f"{sum(bool(n.readings) for n in graph.nodes)} distinct stages · {n_alt} alternatives"
           + (f" · {n_links} links between alternatives" if link_mutations else ""))
components.html(to_pyvis_html(graph, tooltips, height=GRAPH_HEIGHT, subtitles=subtitles,
                              free=free),
                height=GRAPH_HEIGHT)

# --------------------------------------------------------------------------
# Table of forms: one row per node on the map
# --------------------------------------------------------------------------

translated = dict(zip((n.id for n in graph.nodes), translations)) if translations else {}
surface = {n.id: n.surface for n in graph.nodes}
starts, ends = set(graph.starts), set(graph.ends)


def role(n) -> str:
    if n.id in ends:
        return "End"
    if n.id in starts:
        return "Start"
    return "Alternative" if n.kind == "alt" else "Stage"


def change(n) -> str:
    """How the form is reached: the swap that made an alternative, or the
    morphemes the step into a stage adds."""
    if n.kind == "alt":
        new = n.change.split(" → ")[-1]
        gloss = T.gloss(new) or new
        return f"{n.change} ({gloss})"
    adds = [e.label for e in graph.edges if e.kind == "add" and e.dst == n.id and e.label]
    return " / ".join(dict.fromkeys(adds))


def from_(n) -> str:
    if n.kind == "alt":
        return surface.get(n.source, "")
    return ", ".join(dict.fromkeys(surface[e.src] for e in graph.edges
                                   if e.kind == "add" and e.dst == n.id))


rows = [{
    "Form": n.surface,
    "Role": role(n),
    "From": from_(n),
    "Change": change(n),
    "Translation": translated.get(n.id, ""),
    "Description": grammar.get(n.id, "") if n.kind != "alt" else "",
    "Readings": readings_label([numbers[r] for r in n.readings]) if n.readings else "",
    "Links": sum(e.kind == "link" and n.id in (e.src, e.dst) for e in graph.edges),
    "Analysis": " | ".join(n.analyses or [n.analysis]),
} for n in graph.nodes]

st.subheader("Forms")
df = pd.DataFrame(rows)
if not translations:
    df = df.drop(columns="Translation")
if not link_mutations:
    df = df.drop(columns="Links")
st.dataframe(df, hide_index=True, use_container_width=True)
st.download_button(
    "Download CSV",
    df.to_csv(index=False).encode("utf-8"),
    file_name=f"forms-{word}.csv",
    mime="text/csv",
)
