"""Breakdown as a graph: the build-up of a word plus alternative endings.

The *spine* is the stage-by-stage breakdown (``kal.breakdown.breakdown``),
linked by "add" edges (a morpheme is added). From every inflected stage,
"replace" edges branch to alternative words that differ in one inflection
slot, e.g. subject 1Sg → 3Sg::

    ilinniartip-
        │ +Ind+1Sg+2PlO
    ilinniartippassi ── 1Sg → 3Sg ── ilinniartippaasi
        │ +SSA
    ilinniartissavassi ── …

Every Greenlandic word appears once: nodes are keyed by the (lower-cased)
word, so when the word's readings pass through the same intermediate words
their spines merge, and an alternative ending that another reading already
reaches points at that reading's node.

The layout puts the main spine in a vertical column and each stage's
alternatives in a horizontal row just below it, on both sides of the spine.
Words only other readings reach go in columns to the right. Rows are aligned
from the bottom, so the readings' spines all end on the row of the word.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from . import tags as T
from .breakdown import Generator, Stage

# slot name -> (label, candidate values)
SLOTS: dict[str, tuple[str, list[str]]] = {
    "person": ("subject person", list(T.PERSONS)),
    "obj": ("object person", list(T.OBJECTS)),
    "mood": ("mood", list(T.MOODS)),
    "number": ("number", list(T.NUMBERS)),
    "case": ("case", [c for c in T.CASES if c not in ("Nom", "Akk")]),
    "possessor": ("possessor", list(T.POSSESSORS)),
    # the common clitics (those in T.CLITICS), not demonstrative ones like UKU
    "clitics": ("last clitic", sorted({m for chain in T.CLITICS for m in chain.split("+")})),
}

ROW_H = 200      # vertical distance between spine stages
DROP = 75        # how far a stage's row of alternatives sits below the stage
COL_W = 210      # horizontal distance between alternatives
SPINE_GAP = 260  # horizontal distance between the spines of different readings


@dataclass
class Node:
    id: str            # the word, lower-cased (unique: each word appears once)
    surface: str
    analysis: str      # the first analysis that reached it
    kind: str          # "stem" | "word" | "clitic" | "alt"
    row: int           # row of the stage the node sits at (or below, for alternatives)
    x: int = 0
    y: int = 0
    change: str = ""   # for alternatives: the swap that made it, e.g. "1Sg → 3Sg"
    column: int = 0    # 0 = main spine (and its alternatives); 1, 2 … = columns to the right
    analyses: list[str] = field(default_factory=list)  # every analysis that reached it
    readings: list[int] = field(default_factory=list)  # readings whose spine passes through it


@dataclass
class Edge:
    src: str
    dst: str
    kind: str          # "add" | "replace"
    label: str
    slot: str | None = None
    readings: list[int] = field(default_factory=list)  # for "add": readings taking this step


@dataclass
class Alternative:
    analysis: str
    surface: str
    slot: str
    old: str
    new: str

    @property
    def label(self) -> str:
        return f"{self.old} → {self.new}"


@dataclass
class Graph:
    nodes: list[Node] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    headers: list[tuple[str, int, int]] = field(default_factory=list)  # (text, x, y)
    paths: dict[int, list[str]] = field(default_factory=dict)  # reading -> node ids, in order

    def node(self, node_id: str) -> Node | None:
        return next((n for n in self.nodes if n.id == node_id), None)

    def edge(self, src: str, dst: str) -> Edge | None:
        return next((e for e in self.edges if e.src == src and e.dst == dst), None)

    @property
    def spine(self) -> list[Node]:
        """The main reading's spine, in order."""
        return self.path(0)

    def path(self, reading: int) -> list[Node]:
        """The nodes one reading's spine passes through, in order."""
        return [self.node(k) for k in self.paths.get(reading, [])]


# --------------------------------------------------------------------------
# Alternatives
# --------------------------------------------------------------------------

def _slot_index(tokens: list[str], slot: str) -> int | None:
    """Index of the token filling ``slot`` in the inflection after the last POS.

    For clitics this is the last clitic: the ending its stage added.
    (``T.parse`` is not used: it starts inflection at the *first* POS, which
    is wrong for words such as Nuuk+Prop+Lok+Sg+…+IP+…+V+Ind+1Sg.)
    """
    pos = [i for i, t in enumerate(tokens) if i > 0 and t in T.POS]
    if not pos or slot not in SLOTS:
        return None
    values = set(SLOTS[slot][1])
    hits = [i for i in range(pos[-1] + 1, len(tokens)) if tokens[i] in values]
    if not hits:
        return None
    return hits[-1] if slot == "clitics" else hits[0]


def filled_slots(analysis: str) -> list[str]:
    """Slots of ``SLOTS`` that the analysis fills (in ``SLOTS`` order)."""
    tokens = analysis.split("+")
    return [s for s in SLOTS if _slot_index(tokens, s) is not None]


def alternatives(analysis: str, fst: Generator, slots: list[str],
                 match_case: str | None = None) -> list[Alternative]:
    """Words that differ from ``analysis`` in exactly one of ``slots``.

    Only slots the analysis already fills are varied, and only combinations
    the generator accepts are kept (one per distinct surface form).
    """
    tokens = analysis.split("+")
    seen = {f.lower() for f in fst.generate(analysis)}
    out: list[Alternative] = []
    for slot in slots:
        idx = _slot_index(tokens, slot)
        if idx is None:
            continue
        old = tokens[idx]
        for value in SLOTS[slot][1]:
            if value == old:
                continue
            new_analysis = "+".join(tokens[:idx] + [value] + tokens[idx + 1:])
            forms = fst.generate(new_analysis)
            if not forms or forms[0].lower() in seen:
                continue
            seen.add(forms[0].lower())
            surface = forms[0]
            if match_case and match_case[:1].isupper():
                surface = surface[0].upper() + surface[1:]
            out.append(Alternative(new_analysis, surface, slot, old, value))
    return out


# --------------------------------------------------------------------------
# Graph
# --------------------------------------------------------------------------

def add_label(added: list[str]) -> str:
    """Edge label for a spine step, e.g. ``+SSA`` or ``+Ind+1Sg+2PlO``."""
    toks = [t for t in added if "/" not in t and t != "encl" and t not in T.POS]
    return "+" + "+".join(toks) if toks else ""


def readings_label(numbers: list[int]) -> str:
    """"Reading 2", "Readings 1–4, 6"."""
    parts: list[str] = []
    for n in sorted(numbers):
        if parts and parts[-1][1] == n - 1:
            parts[-1][1] = n
        else:
            parts.append([n, n])
    text = ", ".join(str(a) if a == b else f"{a}, {b}" if b == a + 1 else f"{a}–{b}"
                     for a, b in parts)
    return f"Reading{'s' if len(numbers) > 1 else ''} {text}"


def word_key(surface: str) -> str:
    return surface.lower()


def build_graph(stages: list[Stage], fst: Generator, slots: list[str],
                branch_final_only: bool = False, word: str | None = None,
                other_readings: list[list[Stage]] | None = None,
                reading_numbers: list[int] | None = None) -> Graph:
    """Graph of the main breakdown ``stages`` with alternative endings.

    ``other_readings`` are the breakdowns of the word's other readings; they
    are drawn as spines too. Each word appears once, so spines that pass
    through the same words overlap. Only the main spine gets alternative
    endings.
    """
    g = Graph()
    by_key: dict[str, Node] = {}
    spines = [stages, *(other_readings or [])]
    numbers = reading_numbers or list(range(1, len(spines) + 1))
    depth = max(len(sp) for sp in spines)

    def edge(src: str, dst: str, kind: str, label: str, slot: str | None = None,
             reading: int | None = None) -> None:
        e = g.edge(src, dst)
        if e is None:
            e = Edge(src, dst, kind, label, slot)
            g.edges.append(e)
        elif label and label not in e.label.split(" / "):
            e.label = f"{e.label} / {label}" if e.label else label
        if reading is not None and reading not in e.readings:
            e.readings.append(reading)

    # 1. spines (bottom-aligned: every reading ends on the last row)
    for r, spine in enumerate(spines):
        prev = None
        for i, s in enumerate(spine):
            key = word_key(s.surface)
            n = by_key.get(key)
            if n is None:
                n = Node(key, s.surface, s.analysis, s.kind, depth - len(spine) + i,
                         column=0 if r == 0 else -1)
                by_key[key] = n
                g.nodes.append(n)
            if s.analysis not in n.analyses:
                n.analyses.append(s.analysis)
            if r not in n.readings:
                n.readings.append(r)
            if prev is not None and prev != key:
                edge(prev, key, "add", add_label(s.added), reading=r)
            if key not in g.paths.setdefault(r, []):
                g.paths[r].append(key)
            prev = key

    # 2. alternative endings of the main spine
    for i, s in enumerate(stages):
        if s.kind == "stem" or (branch_final_only and i != len(stages) - 1):
            continue
        src = by_key[word_key(s.surface)]
        for alt in alternatives(s.analysis, fst, slots, match_case=word):
            key = word_key(alt.surface)
            if key == src.id:
                continue
            n = by_key.get(key)
            if n is None:
                n = Node(key, alt.surface, alt.analysis, "alt", src.row, change=alt.label)
                by_key[key] = n
                g.nodes.append(n)
            if alt.analysis not in n.analyses:
                n.analyses.append(alt.analysis)
            edge(src.id, key, "replace", alt.label, alt.slot)

    # 3. positions
    rows: dict[int, list[Node]] = {}
    for n in g.nodes:
        if n.kind == "alt":
            rows.setdefault(n.row, []).append(n)
        elif n.column == 0:
            n.x, n.y = 0, n.row * ROW_H
    for row, alts in rows.items():
        # first half to the right of the spine, the rest to the left, so that
        # alternatives of the same slot stay next to each other
        right = (len(alts) + 1) // 2
        for k, n in enumerate(alts):
            n.x = (k + 1) * COL_W if k < right else -(k - right + 1) * COL_W
            n.y = row * ROW_H + DROP
    # words only other readings reach: one column per reading that adds any
    x = max((n.x for n in g.nodes if n.column == 0), default=0)
    columns: dict[int, int] = {}
    for n in g.nodes:
        if n.column == -1:
            r = n.readings[0]
            if r not in columns:
                columns[r] = len(columns) + 1
            n.column = columns[r]
    for c in range(1, len(columns) + 1):
        x += SPINE_GAP
        for n in g.nodes:
            if n.column == c:
                n.x, n.y = x, n.row * ROW_H

    # 4. column headers: the readings whose spines pass through the column
    for c in range(len(columns) + 1):
        col = [n for n in g.nodes if n.column == c and n.readings]
        if not col:
            continue
        rs = sorted({numbers[r] for n in col for r in n.readings})
        g.headers.append((readings_label(rs),
                          col[0].x, min(n.y for n in col) - int(ROW_H * 0.45)))
    return g


# --------------------------------------------------------------------------
# Rendering (pyvis / vis-network)
# --------------------------------------------------------------------------

COLORS = {
    "stem": {"background": "#e8eef7", "border": "#4a6fa5"},
    "word": {"background": "#4a6fa5", "border": "#2d4a73"},
    "clitic": {"background": "#6b8fc4", "border": "#2d4a73"},
    "alt": {"background": "#f4f4f2", "border": "#9a9a94"},
}
# spines of the other readings
OTHER_COLORS = {
    "stem": {"background": "#eef5f0", "border": "#5a8f6a"},
    "word": {"background": "#5a8f6a", "border": "#3b6b4a"},
    "clitic": {"background": "#79a988", "border": "#3b6b4a"},
}
OTHER_FONT_COLOR = {"stem": "#3b6b4a", "word": "#ffffff", "clitic": "#ffffff"}
FONT = {
    "stem": {"color": "#2d4a73", "size": 18},
    "word": {"color": "#ffffff", "size": 18, "bold": True},
    "clitic": {"color": "#ffffff", "size": 18},
    "alt": {"color": "#333333", "size": 14},
}


def to_pyvis_html(g: Graph, tooltips: dict[str, str] | None = None, height: int = 650) -> str:
    """Self-contained HTML (vis-network inlined) for ``st.components.v1.html``."""
    from pyvis.network import Network

    tooltips = tooltips or {}
    net = Network(height=f"{height - 20}px", width="100%", directed=True, cdn_resources="in_line")
    for n in g.nodes:
        spine = n.kind != "alt"
        label = n.surface if spine else f"{n.surface}\n<i>{n.change}</i>"
        net.add_node(
            n.id,
            label=label,
            title=tooltips.get(n.id, n.analysis),
            shape="box",
            x=n.x,
            y=n.y,
            physics=False,
            color=OTHER_COLORS[n.kind] if spine and n.column else COLORS[n.kind],
            font={**FONT[n.kind], "multi": "html",
                  **({"color": OTHER_FONT_COLOR[n.kind]} if spine and n.column else {}),
                  "ital": {"size": 11, "color": "#777777", "mod": ""}},
            margin=12 if spine else 7,
            borderWidth=2 if spine else 1,
            widthConstraint={"maximum": COL_W - 16},
        )
    for k, (text, x, y) in enumerate(g.headers):
        net.add_node(f"header:{k}", label=f"<b>{text}</b>", shape="text", x=x, y=y,
                     physics=False, font={"multi": "html", "size": 15, "color": "#555555"})
    for e in g.edges:
        if e.kind == "add":
            ink = "#2d4a73" if 0 in e.readings else "#3b6b4a"
            net.add_edge(e.src, e.dst, label=e.label, color=ink, width=3, smooth=False,
                         font={"align": "horizontal", "size": 13, "color": ink,
                               "background": "#ffffff", "strokeWidth": 0})
        else:
            # drop down from the stage, then run sideways to the alternative:
            # a comb that passes between the alternatives instead of through them
            net.add_edge(e.src, e.dst, color="#b5b5ae", width=1, dashes=True,
                         arrowStrikethrough=False,
                         smooth={"type": "cubicBezier", "forceDirection": "vertical",
                                 "roundness": 0.85})
    net.set_options(json.dumps({
        "physics": {"enabled": False},
        "interaction": {"hover": True, "tooltipDelay": 120},
        "edges": {"arrows": {"to": {"enabled": True, "scaleFactor": 0.5}}},
    }))
    return net.generate_html(notebook=False)
