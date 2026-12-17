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
from .breakdown import Generator, Stage, breakdown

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
DROP = 80        # how far a stage's row of alternatives sits below the stage
GAP = 18         # horizontal space between two alternatives
SPINE_GAP = 70   # extra horizontal space between the columns of different readings
SPINE_W = 220    # default node widths (the renderer measures the real ones)
ALT_W = 180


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
    source: str = ""   # for alternatives: id of the stage it branches from
    column: int = 0    # 0 = main spine; 1, 2 … = columns to the right (alternatives: their stage's)
    analyses: list[str] = field(default_factory=list)  # every analysis that reached it
    readings: list[int] = field(default_factory=list)  # readings whose spine passes through it


@dataclass
class Edge:
    src: str
    dst: str
    kind: str          # "add" (spine step) | "replace" (swap an ending) | "chain" (step between variations)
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
                link_variations: bool = True) -> Graph:
    """Graph of the main breakdown ``stages`` with alternative endings.

    ``other_readings`` are the breakdowns of the word's other readings; they
    are drawn as spines too. Each word appears once, so spines that pass
    through the same words overlap. Every spine's stages branch into
    alternative endings (``branch_final_only``: only each reading's last stage).

    With ``link_variations`` each variation is broken down too, and where a
    step of its breakdown joins two words already in the graph, starting from
    a variation, a "chain" edge is added: Ilinniartippaasi +SSA →
    Ilinniartissavaasi +LU → Ilinniartissavaasilu form a path of their own.
    """
    g = Graph()
    by_key: dict[str, Node] = {}
    spines = [stages, *(other_readings or [])]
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
    columns: dict[int, int] = {}      # reading -> column of the words it adds
    for r, spine in enumerate(spines):
        prev = None
        for i, s in enumerate(spine):
            key = word_key(s.surface)
            n = by_key.get(key)
            if n is None:
                if r not in columns:
                    columns[r] = len(columns)
                n = Node(key, s.surface, s.analysis, s.kind, depth - len(spine) + i,
                         column=columns[r])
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

    # 2. alternative endings of every spine (main reading first)
    for spine in spines:
        for i, s in enumerate(spine):
            if s.kind == "stem" or (branch_final_only and i != len(spine) - 1):
                continue
            src = by_key[word_key(s.surface)]
            for alt in alternatives(s.analysis, fst, slots, match_case=word):
                key = word_key(alt.surface)
                if key == src.id:
                    continue
                n = by_key.get(key)
                if n is None:
                    n = Node(key, alt.surface, alt.analysis, "alt", src.row, column=src.column,
                             change=alt.label, source=src.id)
                    by_key[key] = n
                    g.nodes.append(n)
                if alt.analysis not in n.analyses:
                    n.analyses.append(alt.analysis)
                edge(src.id, key, "replace", alt.label, alt.slot)

    # 3. variation chains: steps of the variations' own breakdowns
    if link_variations:
        for n in [n for n in g.nodes if n.kind == "alt"]:
            for analysis in n.analyses:
                bd = breakdown(analysis, fst, word=word)
                for a, b in zip(bd, bd[1:]):
                    src, dst = by_key.get(word_key(a.surface)), by_key.get(word_key(b.surface))
                    if src is None or dst is None or src is dst or src.kind != "alt":
                        continue
                    if g.edge(src.id, dst.id) is None:
                        edge(src.id, dst.id, "chain", add_label(b.added))

    layout(g)
    return g


def layout(g: Graph, widths: dict[str, float] | None = None) -> None:
    """Place the nodes; ``widths`` (by node id) defaults to SPINE_W / ALT_W.

    Each column is a vertical spine with its alternatives in rows just below
    the stages. The main column's alternatives go on both sides of it; the
    other columns', to their right only, so columns never overlap.

    Alternatives sit in vertical lanes: a variation linked by a chain edge to
    a variation in the row above goes in that one's lane, so each chain reads
    as a small spine of its own.
    """
    widths = widths or {}

    def w(n: Node) -> float:
        return widths.get(n.id, ALT_W if n.kind == "alt" else SPINE_W)

    chains: dict[str, list[Edge]] = {}       # dst -> chain edges into it
    for e in g.edges:
        if e.kind == "chain":
            chains.setdefault(e.dst, []).append(e)

    right_edge = None
    for c in sorted({n.column for n in g.nodes}):
        spine = [n for n in g.nodes if n.column == c and n.kind != "alt"]
        alts = [n for n in g.nodes if n.column == c and n.kind == "alt"]
        half = max((w(n) for n in spine), default=SPINE_W) / 2
        x0 = 0.0 if right_edge is None else right_edge + SPINE_GAP + half
        for n in spine:
            n.x, n.y = round(x0), n.row * ROW_H
        rows: dict[int, list[Node]] = {}
        for n in alts:
            rows.setdefault(n.row, []).append(n)
        lane: dict[str, int] = {}
        n_lanes = 0
        for row in sorted(rows):
            taken: set[int] = set()
            for n in rows[row]:
                preds = [lane[e.src] for e in chains.get(n.id, []) if e.src in lane]
                free = [l for l in preds if l not in taken]
                if free:
                    lane[n.id] = free[0]
                else:
                    lane[n.id] = n_lanes
                    n_lanes += 1
                taken.add(lane[n.id])
        lane_w = [0.0] * n_lanes
        for n in alts:
            lane_w[lane[n.id]] = max(lane_w[lane[n.id]], w(n))
        # main column: first half of the lanes right of the spine, the rest
        # left, so that alternatives of the same slot stay next to each other
        n_right = (n_lanes + 1) // 2 if c == 0 else n_lanes
        lane_x: list[float] = []
        xr = x0 + half + GAP
        for l in range(n_right):
            lane_x.append(xr + lane_w[l] / 2)
            xr += lane_w[l] + GAP
        xl = x0 - half - GAP
        for l in range(n_right, n_lanes):
            lane_x.append(xl - lane_w[l] / 2)
            xl -= lane_w[l] + GAP
        for n in alts:
            n.x, n.y = round(lane_x[lane[n.id]]), n.row * ROW_H + DROP
        col = spine + alts
        right_edge = max(n.x + w(n) / 2 for n in col) if col else right_edge


# --------------------------------------------------------------------------
# Rendering (pyvis / vis-network)
# --------------------------------------------------------------------------

# card colours: (top fill, top text, border)
CARD = {
    "stem": ("#e8eef7", "#2d4a73", "#4a6fa5"),
    "word": ("#4a6fa5", "#ffffff", "#2d4a73"),
    "clitic": ("#6b8fc4", "#ffffff", "#2d4a73"),
    "alt": ("#ebebe7", "#333333", "#9a9a94"),
}
OTHER_CARD = {   # words only other readings reach
    "stem": ("#eef5f0", "#3b6b4a", "#5a8f6a"),
    "word": ("#5a8f6a", "#ffffff", "#3b6b4a"),
    "clitic": ("#79a988", "#ffffff", "#3b6b4a"),
}
TOP_H, BOTTOM_H = 30, 24
SCALE = 3        # cards are drawn at 3x so they stay sharp when zoomed in


def _font(spine: bool) -> tuple[int, int]:
    """(word font size, subtitle font size)."""
    return (15, 12) if spine else (13, 11)


def card_width(n: Node, subtitle: str) -> float:
    big, small = _font(n.kind != "alt")
    top = len(n.surface) * big * 0.62
    bottom = min(len(subtitle) * small * 0.55, (SPINE_W if n.kind != "alt" else ALT_W) + 40)
    return max(top, bottom, 80) + 22


def _fit(text: str, width: float, size: int) -> str:
    """Shorten ``text`` with an ellipsis to roughly fit ``width`` pixels."""
    max_chars = max(int((width - 16) / (size * 0.55)), 4)
    return text if len(text) <= max_chars else text[:max_chars - 1].rstrip() + "…"


def card_svg(n: Node, subtitle: str, width: float) -> str:
    """Two-part card: the Greenlandic word on top, the subtitle (translation) below."""
    from xml.sax.saxutils import escape

    fill, ink, border = (OTHER_CARD if n.column and n.kind != "alt" else CARD)[n.kind]
    big, small = _font(n.kind != "alt")
    w, h = round(width), TOP_H + BOTTOM_H
    sw = 2 if n.kind != "alt" else 1
    font = "Segoe UI, Helvetica, Arial, sans-serif"
    bottom = escape(_fit(subtitle, width, small)) if subtitle else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * SCALE}" height="{h * SCALE}" '
        f'viewBox="0 0 {w} {h}">'
        f'<defs><clipPath id="c"><rect x="{sw/2}" y="{sw/2}" width="{w - sw}" height="{h - sw}" rx="6"/>'
        f'</clipPath></defs>'
        f'<g clip-path="url(#c)"><rect width="{w}" height="{h}" fill="#ffffff"/>'
        f'<rect width="{w}" height="{TOP_H}" fill="{fill}"/></g>'
        f'<line x1="0" y1="{TOP_H}" x2="{w}" y2="{TOP_H}" stroke="{border}" stroke-width="1"/>'
        f'<rect x="{sw/2}" y="{sw/2}" width="{w - sw}" height="{h - sw}" rx="6" fill="none" '
        f'stroke="{border}" stroke-width="{sw}"/>'
        f'<text x="{w/2}" y="{TOP_H/2 + big*0.36:.1f}" text-anchor="middle" font-family="{font}" '
        f'font-size="{big}" font-weight="{700 if n.kind != "alt" else 600}" fill="{ink}">'
        f'{escape(n.surface)}</text>'
        f'<text x="{w/2}" y="{TOP_H + BOTTOM_H/2 + small*0.36:.1f}" text-anchor="middle" '
        f'font-family="{font}" font-size="{small}" font-style="italic" fill="#555555">{bottom}</text>'
        f'</svg>'
    )


def to_pyvis_html(g: Graph, tooltips: dict[str, str] | None = None, height: int = 650,
                  subtitles: dict[str, str] | None = None) -> str:
    """Self-contained HTML (vis-network inlined) for ``st.components.v1.html``.

    Nodes are two-part cards: the word on top and ``subtitles[id]`` (e.g. its
    translation) below. The layout is redone with the cards' real widths.
    """
    import base64

    from pyvis.network import Network

    tooltips = tooltips or {}
    subtitles = subtitles or {}
    widths = {n.id: card_width(n, subtitles.get(n.id, "")) for n in g.nodes}
    layout(g, widths)

    net = Network(height=f"{height - 20}px", width="100%", directed=True, cdn_resources="in_line")
    for n in g.nodes:
        svg = card_svg(n, subtitles.get(n.id, ""), widths[n.id])
        net.add_node(
            n.id,
            label=" ",
            title=tooltips.get(n.id, n.analysis),
            shape="image",
            image="data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf8")).decode(),
            size=(TOP_H + BOTTOM_H) / 2,
            x=n.x,
            y=n.y,
            physics=False,
            shapeProperties={"interpolation": True},
        )
    for e in g.edges:
        if e.kind == "add":
            ink = "#2d4a73" if 0 in e.readings else "#3b6b4a"
            net.add_edge(e.src, e.dst, label=e.label, color=ink, width=3, smooth=False,
                         font={"align": "horizontal", "size": 13, "color": ink,
                               "background": "#ffffff", "strokeWidth": 0})
        elif e.kind == "chain":
            net.add_edge(e.src, e.dst, label=e.label, color="#8f8f88", width=1.5, smooth=False,
                         font={"align": "horizontal", "size": 11, "color": "#6f6f68",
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
