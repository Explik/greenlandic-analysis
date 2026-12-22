"""Grow the Mongolian (apertium-khk) dictionary: writes vendor/apertium-khk/extra.lexc.

Stems come from Wiktionary (the kaikki.org extract) and, for frequent words that Wiktionary does
not explain, from an OpenAI model. Each stem's spelling and class is chosen by generating its
forms under every plausible class and keeping the one whose forms are attested:

* in Wiktionary's declension table, when there is one;
* in a word count of Mongolian Wikipedia (the corpus), otherwise;
* in the forms the LLM gave, as a last tie-breaker.

Stages (each caches its output in models/khk-lexicon/; ``all`` runs them in order):

    corpus      mnwiki dump -> freq.tsv (lowercased Cyrillic words and their counts)
    wiktionary  kaikki.org Mongolian -> lemmas-wiktionary.json
    llm         frequent words the current build does not read -> lemmas-llm.json (needs OPENAI_API_KEY)
    trial       every variant of every lemma -> work/trial.lexc, built with pairs (Docker)
    select      the trial pairs -> extra.lexc and extra-review.tsv
    build       vendor/apertium-khk/build.sh (Docker)
    coverage    share of the corpus the vendored analyser reads

Usage:  python scripts/build_khk_lexicon.py all [--top 5000]
        python scripts/build_khk_lexicon.py trial select build coverage
"""
from __future__ import annotations

import argparse
import bz2
import collections
import gzip
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agg.att import ApertiumMorph   # noqa: E402

CACHE = ROOT / "models" / "khk-lexicon"
VENDOR = ROOT / "vendor" / "apertium-khk"
WORK = VENDOR / "work"
MNWIKI_URL = "https://dumps.wikimedia.org/mnwiki/latest/mnwiki-latest-pages-articles.xml.bz2"
KAIKKI_URL = "https://kaikki.org/dictionary/Mongolian/kaikki.org-dictionary-Mongolian.jsonl"

VOWELS = "аэоөуүиыяеёю"
SHORT = "аэоөи"                  # vowels that may be fleeting (written %{а%} in the stem)
CYR_WORD = re.compile(r"[а-яёөү]+(?:-[а-яёөү]+)*")
LEMMA_OK = re.compile(r"^[а-яёөү]{2,}$")
POS = {"noun": "n", "verb": "v", "adj": "adj", "adv": "adv"}
LEXICON = {"n": "NounsExtra", "v": "VerbsExtra", "adj": "AdjectivesExtra", "adv": "AdverbsExtra"}
STRONG = re.compile(r"^(table \d+/\d+|corpus \d+ vs \d+|single)$")   # evidence not worth a review
MIN_COUNT = 2                    # a form counts as attested from this many corpus tokens

# the forms compared with a declension table: table key -> analysis tags after the lemma
NOUN_CELLS = {"gen": "<n><gen>", "acc": "<n><acc>", "dat": "<n><dat>", "abl": "<n><abl>",
              "ins": "<n><ins>", "pl": "<n><pl><nom>"}
ADJ_CELLS = {k: v.replace("<n>", "<adj><subst>") for k, v in NOUN_CELLS.items() if k != "pl"}
WIKT_TAGS = {("genitive",): "gen", ("accusative",): "acc", ("dative",): "dat", ("ablative",): "abl",
             ("instrumental",): "ins"}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def download(url: str, dest: Path) -> Path:
    if dest.is_file():
        return dest
    log(f"Downloading {url} ...")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    tmp.replace(dest)
    return dest


# --------------------------------------------------------------------------- corpus

def stage_corpus(args) -> None:
    dump = download(MNWIKI_URL, CACHE / "mnwiki.xml.bz2")
    text_open = re.compile(r"<text[^>]*>")
    tpl = re.compile(r"\{\{[^{}]*\}\}")
    ref = re.compile(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", re.S)
    meta = re.compile(r"\[\[(?:ангилал|category|файл|file|зураг|image)\s*:[^\]]*\]\]", re.I)
    link = re.compile(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]")
    counts: collections.Counter = collections.Counter()
    inside, buf = False, []
    for line in bz2.open(dump, "rt", encoding="utf-8"):
        if not inside:
            m = text_open.search(line)
            if not m:
                continue
            inside, line = True, line[m.end():]
        end = line.find("</text>")
        buf.append(line if end < 0 else line[:end])
        if end < 0:
            continue
        t, buf, inside = "".join(buf), [], False
        if t.startswith("#"):          # redirect
            continue
        t = meta.sub(" ", ref.sub(" ", t))
        for _ in range(3):
            t = tpl.sub(" ", t)
        counts.update(CYR_WORD.findall(link.sub(r"\1", t).lower()))
    with open(CACHE / "freq.tsv", "w", encoding="utf-8") as fh:
        for w, n in counts.most_common():
            fh.write(f"{w}\t{n}\n")
    log(f"freq.tsv: {len(counts)} words, {sum(counts.values())} tokens")


def load_freq() -> dict[str, int]:
    out = {}
    with open(CACHE / "freq.tsv", encoding="utf-8") as fh:
        for line in fh:
            w, n = line.rstrip("\n").split("\t")
            out[w] = int(n)
    return out


# --------------------------------------------------------------------------- lemmas

@dataclass
class Lemma:
    lemma: str                       # citation form: the infinitive in -х for verbs
    pos: str                         # n, v, adj, adv
    source: str                      # wiktionary, llm
    gloss: str = ""
    cells: dict = field(default_factory=dict)   # attested forms: gen, acc, dat, abl, ins, pl
    cells_source: str = ""           # wiktionary, llm
    hidden_n: bool | None = None     # Wiktionary's "hidden-n declension" / "regular declension"
    transitive: bool | None = None
    plural: str = ""                 # the plural the LLM gave for this noun (эмэгтэй -> эмэгтэйчүүд)


FORM_GLOSS = re.compile(r"\b(singular|plural|possessive|genitive|accusative|dative|ablative|instrumental|"
                        r"comitative|directive|privative|converb|participle|tense|form)\b[^,;]* of\b", re.I)


def _gloss(entry: dict) -> str:
    for s in entry.get("senses", []):
        for g in s.get("glosses", []):
            g = re.sub(r"\s+", " ", g).strip()
            return g if len(g) <= 60 else g[:57].rsplit(" ", 1)[0] + " …"
    return ""


def _plain(form: str) -> str:
    """Wiktionary's forms carry stress marks: автобу́сны -> автобусны."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", form).replace("\u0301", "")).lower()


def stage_wiktionary(args) -> None:
    path = download(KAIKKI_URL, CACHE / "kaikki-mn.jsonl")
    lemmas: dict[tuple[str, str], Lemma] = {}
    for line in open(path, encoding="utf-8"):
        e = json.loads(line)
        pos, word = POS.get(e.get("pos")), e.get("word", "")
        if not pos or not LEMMA_OK.match(word):
            continue
        senses = e.get("senses", [])
        if senses and all(s.get("form_of") or s.get("alt_of") or FORM_GLOSS.search(" ".join(s.get("glosses", [])))
                          for s in senses):
            continue                 # an inflected or alternative form, not a lemma
        if pos == "n" and word.endswith("х") and _gloss(e).startswith("to "):
            continue                 # a verb's infinitive filed as a noun (халдах "to near")
        if pos == "v" and not word.endswith("х"):
            continue
        key = (word, pos)
        lem = lemmas.get(key) or Lemma(word, pos, "wiktionary", gloss=_gloss(e))
        lemmas[key] = lem
        head = " ".join(h.get("expansion", "") for h in e.get("head_templates", []))
        if "hidden-n" in head:
            lem.hidden_n = True
        elif "regular declension" in head and lem.hidden_n is None:
            lem.hidden_n = False
        tags = {t for s in senses for t in s.get("tags", [])}
        if pos == "v" and lem.transitive is None:
            lem.transitive = True if "transitive" in tags else False if "intransitive" in tags else None
        for f in e.get("forms", []):
            ft = set(f.get("tags", []))
            if "indefinite" in ft and "singular" in ft and "possessive" not in ft:
                for wt, cell in WIKT_TAGS.items():
                    if set(wt) <= ft:
                        lem.cells.setdefault(cell, _plain(f["form"]))
            if {"definite", "nominative", "plural"} <= ft and "possessive" not in ft:
                lem.cells.setdefault("pl", _plain(f["form"]))
        if lem.cells:
            lem.cells_source = "wiktionary"
    out = [l.__dict__ for l in lemmas.values()]
    (CACHE / "lemmas-wiktionary.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    log(f"lemmas-wiktionary.json: {len(out)} lemmas, {sum(1 for l in out if l['cells'])} with a declension table")


PLURAL_SUFFIXES = ("чууд", "чүүд", "нууд", "нүүд", "гууд", "гүүд", "ууд", "үүд")


def llm_plurals() -> dict[str, str]:
    """plural -> singular, from the model's replies for nouns (эмэгтэйчүүд -> эмэгтэй)."""
    path = CACHE / "llm-cache.json"
    if not path.is_file():
        return {}
    out = {}
    for d in json.loads(path.read_text(encoding="utf-8")).values():
        lemma, pl = (d.get("lemma") or "").strip().lower(), (d.get("pl") or "").strip().lower()
        if (d.get("pos") == "noun" and LEMMA_OK.match(lemma) and LEMMA_OK.match(pl) and pl != lemma
                and pl.endswith(("д", "с", "нар"))):      # plurals end in -д or -с (-ууд, -чууд, -ид, -с)
            out.setdefault(pl, lemma)
    return out


def load_lemmas() -> list[Lemma]:
    out: dict[tuple[str, str], Lemma] = {}
    for name in ("lemmas-wiktionary.json", "lemmas-llm.json"):
        p = CACHE / name
        if p.is_file():
            for d in json.loads(p.read_text(encoding="utf-8")):
                lem = Lemma(**d)
                out.setdefault((lem.lemma, lem.pos), lem)   # Wiktionary first
    tr_path = CACHE / "llm-transitivity.json"
    if tr_path.is_file():
        tr = json.loads(tr_path.read_text(encoding="utf-8"))
        for l in out.values():
            if l.pos == "v" and l.transitive is None and isinstance(tr.get(l.lemma), bool):
                l.transitive = tr[l.lemma]
    # plurals the model gave, for nouns with no declension table; and a "lemma" that is really
    # another noun's plural (эмэгтэйчүүд) goes in as that noun's plural instead
    plural_of: dict[str, str] = {}
    for pl, lemma in llm_plurals().items():
        if (lemma, "n") in out and pl != lemma:
            plural_of[pl] = lemma
            lem = out[(lemma, "n")]
            if "pl" not in lem.cells and not lem.plural:
                lem.plural = pl
    for (lemma, pos) in list(out):      # эрэгтэйчүүд = эрэгтэй + -чүүд
        suffix = next((x for x in PLURAL_SUFFIXES if pos == "n" and lemma.endswith(x)), None)
        single = lemma[: -len(suffix)] if suffix else ""
        if single and (single, "n") in out and lemma not in plural_of:
            plural_of[lemma] = single
            lem = out[(single, "n")]
            if "pl" not in lem.cells and not lem.plural:
                lem.plural = lemma
    for (lemma, pos) in list(out):      # only the model's lemmas: Wiktionary's зүүд "dream" stays
        if pos == "n" and lemma in plural_of and out[(lemma, pos)].source == "llm":
            del out[(lemma, pos)]
    # a noun that is also a verb's infinitive (орших) or an adjective (олон) only repeats
    # readings the verb (<ger>) or the adjective (<adj><subst>) already gives
    return [l for k, l in out.items() if not (l.pos == "n" and ((l.lemma, "v") in out or (l.lemma, "adj") in out))]


# --------------------------------------------------------------------------- LLM

LLM_PROMPT = """You are an expert in Khalkha Mongolian (Cyrillic) morphology.
For each word form, give its dictionary lemma and inflection facts. Reply with JSON only:
{"words": [{"word": "<as given>", "pos": "noun|verb|adj|adv|propn|other",
  "lemma": "<nominative singular; for verbs the infinitive in -х>",
  "gloss": "<short English gloss of the lemma>",
  "transitive": true|false|null,
  "gen": "<genitive singular of the lemma, nouns/adjectives only>",
  "acc": "<accusative singular>", "abl": "<ablative singular>", "ins": "<instrumental singular>",
  "dat": "<dative-locative singular>", "pl": "<plural nominative, nouns only>"}]}
Use pos "propn" for names of people, places and organisations, and "other" for pronouns,
numerals, particles, postpositions, conjunctions, abbreviations, foreign words and typos.
Leave out the case fields for verbs, adverbs, propn and other."""


def unknown_words(morph: ApertiumMorph, freq: dict[str, int], top: int) -> list[str]:
    """The words among the ``top`` most frequent that ``morph`` does not read."""
    words = [w for w in freq if len(w) >= 2 and "-" not in w][:top]
    return [w for w in words if not morph.analyse(w)]


TRANSITIVITY_PROMPT = """You are an expert in Khalkha Mongolian. For each verb (given as its infinitive
in -х), say whether it is mainly used transitively (takes a direct object in the accusative).
Reply with JSON only: {"verbs": [{"verb": "<as given>", "transitive": true|false}]}"""


def ask_transitivity(client, model: str, batch_size: int) -> None:
    """Transitivity for Wiktionary's verbs, which rarely say (-> Vinfl-TV or Vinfl-IV)."""
    path = CACHE / "llm-transitivity.json"
    cache = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    todo = sorted({l.lemma for l in load_lemmas() if l.pos == "v" and l.transitive is None} - set(cache))
    for i in range(0, len(todo), batch_size):
        batch = todo[i:i + batch_size]
        resp = client.chat.completions.create(
            model=model, temperature=0, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": TRANSITIVITY_PROMPT},
                      {"role": "user", "content": json.dumps({"verbs": batch}, ensure_ascii=False)}])
        try:
            got = json.loads(resp.choices[0].message.content).get("verbs", [])
        except (json.JSONDecodeError, AttributeError):
            continue
        for d in got:
            if d.get("verb") in batch and isinstance(d.get("transitive"), bool):
                cache[d["verb"]] = d["transitive"]
        path.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    log(f"transitivity: {len(cache)} verbs")


def stage_llm(args) -> None:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from kal.rag import default_model, get_client
    client, model = get_client(), args.model or default_model()
    morph = ApertiumMorph.load(WORK / "base")    # the build without extra.lexc: reruns give the same words
    freq = load_freq()
    cache_path = CACHE / "llm-cache.json"
    cache: dict[str, dict] = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.is_file() else {}
    words = unknown_words(morph, freq, args.llm_top)
    todo = [w for w in words if w not in cache]
    log(f"{len(words)} of the top {args.llm_top} corpus words are unknown, {len(todo)} not asked yet ({model})")
    def ask(batch: list[str]) -> dict[str, dict]:
        resp = client.chat.completions.create(
            model=model, temperature=0, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": LLM_PROMPT},
                      {"role": "user", "content": json.dumps({"words": batch}, ensure_ascii=False)}])
        try:
            got = {d.get("word"): d for d in json.loads(resp.choices[0].message.content).get("words", [])}
        except (json.JSONDecodeError, AttributeError):
            return {}                # unreadable reply: asked again on the next run
        return {w: got.get(w) or {"word": w, "pos": "missing"} for w in batch}

    batches = [todo[i:i + args.batch] for i in range(0, len(todo), args.batch)]
    with ThreadPoolExecutor(args.workers) as pool:
        for n, got in enumerate(pool.map(ask, batches), 1):
            cache.update(got)
            cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
            log(f"  {min(n * args.batch, len(todo))}/{len(todo)}")
    ask_transitivity(client, model, args.batch)
    # lemmas from the replies, for the words still unknown
    # the model's part of speech is often off (холбоо as an adjective): skip a lemma that
    # Wiktionary or the current build already has under any part of speech
    wikt = {l.lemma for l in load_lemmas() if l.source == "wiktionary"}
    out: dict[tuple[str, str], Lemma] = {}
    for w in words:
        d = cache.get(w, {})
        pos, lemma = POS.get(d.get("pos")), (d.get("lemma") or "").strip().lower()
        if not pos or not LEMMA_OK.match(lemma) or lemma in wikt or (pos == "v" and not lemma.endswith("х")):
            continue
        if morph.analyse(lemma):
            continue
        if pos != "v" and (d.get("gloss") or "").startswith("to "):
            continue                 # an infinitive given as a noun or adjective (нарийвчлах)
        lem = out.setdefault((lemma, pos), Lemma(lemma, pos, "llm", gloss=(d.get("gloss") or "")[:60]))
        if pos == "v" and isinstance(d.get("transitive"), bool):
            lem.transitive = d["transitive"]
        if pos in ("n", "adj") and not lem.cells:
            lem.cells = {k: d[k].strip().lower() for k in NOUN_CELLS if isinstance(d.get(k), str) and LEMMA_OK.match(d[k].strip().lower())}
            lem.cells_source = "llm" if lem.cells else ""
    (CACHE / "lemmas-llm.json").write_text(json.dumps([l.__dict__ for l in out.values()], ensure_ascii=False, indent=0), encoding="utf-8")
    log(f"lemmas-llm.json: {len(out)} lemmas")


# --------------------------------------------------------------------------- variants

@dataclass
class Variant:
    stem: str        # the lexc lower side
    cls: str         # continuation class
    lemma: str       # the lemma as it will appear in analyses (the verb stem for verbs)
    cost: int        # how unusual the spelling is: ties go to the cheapest
    stem2: str = ""  # a second spelling with its own class (амр- Vinfl-TV-V, амар- Vinfl-TV-C)
    cls2: str = ""


def _noun_stems(w: str) -> list[tuple[str, int]]:
    stems = [(w, 0)]
    m = re.search(rf"(?<=[^{VOWELS}])([{SHORT}])([^{VOWELS}йь])$", w)
    if m and len(w) >= 4:
        stems.append((w[:m.start()] + "%{а%}" + m.group(2), 1))
    for s, c in list(stems):
        if s.endswith("н"):
            stems.append((s[:-1] + "%{ң%}", c + 1))
        if s.endswith("р"):
            stems.append((s + "%{ъ%}", c + 1))
    return stems


def noun_variants(lem: Lemma) -> list[Variant]:
    classes = ["Ninfl", "Ninfl-ExtraN"]
    if lem.hidden_n:
        classes.reverse()
    out = []
    for s, c in _noun_stems(lem.lemma):
        for k, cls in enumerate(classes):
            out.append(Variant(s, cls, lem.lemma, c + k))
    return out


def adj_variants(lem: Lemma) -> list[Variant]:
    return [Variant(s, "Adj", lem.lemma, c) for s, c in _noun_stems(lem.lemma) if "ъ" not in s]


def verb_variants(lem: Lemma) -> list[Variant]:
    """Stems for an infinitive, as upstream writes them (яв-, тогло-, ярь-, ор{ъ}-).

    A stem ending in a consonant cluster either takes a vowel before -на only (гомдоно, гомдсон:
    class -CC) or opens the cluster before every consonant (амрах, амарна: two spellings).
    """
    inf = lem.lemma
    body = inf[:-1]                                   # тоглох -> тогло, явах -> ява
    tv = "TV" if lem.transitive is not False else "IV"
    plain, out = f"Vinfl-{tv}", []
    if len(body) >= 2 and body[-1] in SHORT and body[-2] not in VOWELS:
        short = body[:-1]                             # явах -> яв, ирэх -> ир
        out.append(Variant(short, plain, short, 0))
        if body[-1] == "и":
            out.append(Variant(short + "ь", plain, short + "ь", 0))      # ярих -> ярь
        if short.endswith("р"):
            out.append(Variant(short + "%{ъ%}", plain, short, 1))       # орох -> ор{ъ}
        m = re.search(rf"([^{VOWELS}ъ])ь?([^{VOWELS}ьъй])$", short)
        if m and len(short) >= 3:                     # a cluster: гомд, худалд, амр, амьдр
            out.append(Variant(short, f"Vinfl-{tv}-CC", short, 1))
            v = "э" if body[-1] == "и" else body[-1]
            opened = short[:-1] + v + short[-1]       # амр -> амар, эхл -> эхэл
            out.append(Variant(short, f"Vinfl-{tv}-V", opened, 1, opened, f"Vinfl-{tv}-C"))
            if short.endswith("р"):
                out.append(Variant(short, f"Vinfl-{tv}-V", opened, 2, opened + "%{ъ%}", f"Vinfl-{tv}-C"))
    out.append(Variant(body, plain, body, 1))
    return out


def variants(lem: Lemma) -> list[Variant]:
    if lem.pos == "n":
        return noun_variants(lem)
    if lem.pos == "adj":
        return adj_variants(lem)
    if lem.pos == "v":
        return verb_variants(lem)
    return [Variant(lem.lemma, "Adv", lem.lemma, 0)]


def _esc(s: str) -> str:
    """Escape a lexc upper side (lemmas are Cyrillic letters, but be safe)."""
    return re.sub(r"([!:;%<>0 ])", r"%\1", s)


def lexc_line(upper: str, v: Variant, gloss: str = "") -> str:
    g = f'  ! "{gloss.replace(chr(34), chr(39))}"' if gloss else ""
    line = f"{_esc(upper)}:{v.stem} {v.cls} ;{g}"
    if v.stem2:
        line += f"\n{_esc(upper)}:{v.stem2} {v.cls2} ;"
    return line


# --------------------------------------------------------------------------- trial

def existing(morph: ApertiumMorph, lem: Lemma) -> bool:
    """The vendored build already has this lemma with this part of speech."""
    tag = {"n": "<n>", "v": "<v>", "adj": "<adj>", "adv": "<adv>"}[lem.pos]
    return any(tag in a.split("+")[0] for a, _ in morph.analyse(lem.lemma))


def stage_trial(args) -> None:
    base = ApertiumMorph.load(WORK / "base") if (WORK / "base" / "analyser.att.gz").is_file() else None
    if base is None:
        log("Building the transducer without extra.lexc first (work/base) ...")
        run_build({"NOEXTRA": "1", "PAIRS": "1", "OUTSUB": "work/base"})
        base = ApertiumMorph.load(WORK / "base")
    lemmas = [l for l in load_lemmas() if not existing(base, l)]
    blocks: dict[str, list[str]] = collections.defaultdict(list)
    index = {}
    for lem in lemmas:
        for k, v in enumerate(variants(lem)):
            key = f"{lem.lemma}¤{lem.pos}{k}"
            index[key] = (lem.lemma, lem.pos, k)
            blocks[LEXICON[lem.pos]].append(lexc_line(key, Variant(v.stem, v.cls, key, v.cost, v.stem2, v.cls2)))
    WORK.mkdir(parents=True, exist_ok=True)
    write_lexc(WORK / "trial.lexc", blocks, "trial: every variant of every candidate lemma")
    log(f"work/trial.lexc: {len(lemmas)} lemmas, {len(index)} variants")
    run_build({"EXTRA": "work/trial.lexc", "PAIRS": "1", "OUTSUB": "work/trial"})


def write_lexc(path: Path, blocks: dict[str, list[str]], note: str) -> None:
    lines = [f"! Generated by scripts/build_khk_lexicon.py ({note}). Do not edit by hand:",
             "! rerun the script, or add stems to upstream's lexicons in khk.patch instead.", ""]
    for name in LEXICON.values():
        lines += [f"LEXICON {name}", ""] + sorted(blocks.get(name, [])) + [""]
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def run_build(env: dict[str, str]) -> None:
    bash = "bash"
    if os.name == "nt":     # Git Bash, not WSL's bash
        for c in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
            if Path(c).is_file():
                bash = c
                break
    subprocess.run([bash, str(VENDOR / "build.sh")], env={**os.environ, **env}, check=True)


# --------------------------------------------------------------------------- select

def read_pairs(path: Path) -> dict[str, dict[str, set[str]]]:
    """lemma key -> analysis tags -> forms."""
    out: dict[str, dict[str, set[str]]] = collections.defaultdict(lambda: collections.defaultdict(set))
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            a, _, form = line.rstrip("\n").rpartition(":")
            if "¤" not in a:
                continue
            i = a.index("<") if "<" in a else len(a)
            out[a[:i]][a[i:]].add(form)
    return out


def choose(lem: Lemma, vs: list[Variant], paradigms: list[dict[str, set[str]]], freq: dict[str, int]):
    """(index of the chosen variant, evidence, attested count) or (None, reason, 0)."""
    cells = NOUN_CELLS if lem.pos == "n" else ADJ_CELLS if lem.pos == "adj" else {}
    forms = [{f for fs in p.values() for f in fs} for p in paradigms]
    if not any(forms):
        return None, "no forms generated", 0
    common = set.intersection(*forms) if len(forms) > 1 else set()
    attested = [sum(1 for f in fs - common if freq.get(f, 0) >= MIN_COUNT) for fs in forms]
    weight = [sum(math.log1p(freq.get(f, 0)) for f in fs - common) for fs in forms]
    total = [sum(freq.get(f, 0) for f in fs) for fs in forms]

    def matches(k: int, keys) -> int:
        return sum(1 for c in keys if c in lem.cells and c in cells and lem.cells[c] in paradigms[k].get(cells[c], ()))

    sg = [c for c in cells if c != "pl"]
    if lem.cells_source == "wiktionary" and any(c in lem.cells for c in sg):
        score = [(matches(k, sg), matches(k, ["pl"]), attested[k], -vs[k].cost) for k in range(len(vs))]
        best = max(range(len(vs)), key=lambda k: score[k])
        need = sum(1 for c in sg if c in lem.cells)
        if score[best][0] >= max(1, need - 1):
            return best, f"table {score[best][0]}/{need}", total[best]
        mismatch = f"table {score[best][0]}/{need}, "    # tables have errors too: let the corpus decide
    else:
        mismatch = ""
    if len(vs) == 1:
        return (0, mismatch + "single", total[0]) if total[0] >= MIN_COUNT else (None, mismatch + "not in corpus", 0)
    order = sorted(range(len(vs)), key=lambda k: (-attested[k], -weight[k], -matches(k, cells), vs[k].cost))
    best = order[0]
    if total[best] < MIN_COUNT:
        return None, mismatch + "not in corpus", 0
    if mismatch and attested[best] == 0:
        return None, mismatch + "corpus silent", 0
    if attested[best] == 0:
        llm = [matches(k, cells) for k in range(len(vs))]
        if lem.cells and max(llm) > 0:
            best = max(range(len(vs)), key=lambda k: (llm[k], -vs[k].cost))
            return best, f"llm {llm[best]}/{len(lem.cells)} (corpus silent)", total[best]
        best = min(range(len(vs)), key=lambda k: vs[k].cost)
        return best, "default (corpus silent)", total[best]
    second = order[1]
    if attested[second] == attested[best] and weight[second] == weight[best] and vs[second].cost == vs[best].cost:
        return best, f"{mismatch}corpus tie {attested[best]}", total[best]
    return best, f"{mismatch}corpus {attested[best]} vs {attested[second]}", total[best]


def stage_select(args) -> None:
    pairs = read_pairs(WORK / "trial" / "pairs.txt.gz")
    freq = load_freq()
    base = ApertiumMorph.load(WORK / "base")
    blocks: dict[str, list[str]] = collections.defaultdict(list)
    review = ["lemma\tpos\tsource\tdecision\tevidence\tspelling\tgloss"]
    kept = collections.Counter()
    for lem in load_lemmas():
        if existing(base, lem):
            continue
        vs = variants(lem)
        paradigms = [pairs.get(f"{lem.lemma}¤{lem.pos}{k}", {}) for k in range(len(vs))]
        k, why, total = choose(lem, vs, paradigms, freq)
        if k is None:
            review.append(f"{lem.lemma}\t{lem.pos}\t{lem.source}\trejected\t{why}\t\t{lem.gloss}")
            continue
        if total < args.min_total:
            continue
        v = vs[k]
        cls = v.cls
        extra_pl = None
        if lem.pos == "n" and lem.cells_source == "wiktionary" and "pl" in lem.cells:
            pl = lem.cells["pl"]
            if pl == f"{lem.lemma} нар" and cls == "Ninfl":                     # эмч нар
                cls = "Ninfl-Person"
            elif pl not in paradigms[k].get(NOUN_CELLS["pl"], ()) and LEMMA_OK.match(pl):   # irregular plural
                cls = cls + "-NoPl" if cls == "Ninfl-ExtraN" else "Ninfl-NoPl"
                extra_pl = pl
        elif lem.pos == "n" and lem.plural:
            # the model's plural, when the corpus has it more often than the generated one
            generated = paradigms[k].get(NOUN_CELLS["pl"], set())
            if (lem.plural not in generated and freq.get(lem.plural, 0) >= MIN_COUNT
                    and freq.get(lem.plural, 0) > max((freq.get(g, 0) for g in generated), default=0)):
                cls = cls + "-NoPl" if cls == "Ninfl-ExtraN" else "Ninfl-NoPl"
                extra_pl = lem.plural
        blocks[LEXICON[lem.pos]].append(lexc_line(v.lemma, Variant(v.stem, cls, v.lemma, 0, v.stem2, v.cls2), lem.gloss))
        if extra_pl:
            blocks[LEXICON[lem.pos]].append(lexc_line(v.lemma, Variant(extra_pl, "Ninfl-Pl", v.lemma, 0), "plural"))
        kept[lem.pos] += 1
        if not STRONG.match(why):     # weak evidence: worth a look
            review.append(f"{lem.lemma}\t{lem.pos}\t{lem.source}\tkept\t{why}\t{v.stem} {cls}\t{lem.gloss}")
    write_lexc(VENDOR / "extra.lexc", blocks, "stems from Wiktionary and an LLM, classes checked against Mongolian Wikipedia")
    (VENDOR / "extra-review.tsv").write_text("\n".join(review) + "\n", encoding="utf-8", newline="\n")
    log(f"extra.lexc: {dict(kept)} ({sum(kept.values())} lemmas); extra-review.tsv: {len(review) - 1} lines")


def stage_build(args) -> None:
    run_build({})


# --------------------------------------------------------------------------- coverage

def coverage(morph: ApertiumMorph, freq: dict[str, int], top: int) -> tuple[float, float]:
    words = [w for w in freq if len(w) >= 2][:top]
    read = [w for w in words if morph.analyse(w)]
    tok = sum(freq[w] for w in words)
    return len(read) / len(words), sum(freq[w] for w in read) / tok


def stage_coverage(args) -> None:
    freq = load_freq()
    for name, d in (("without extra.lexc", WORK / "base"), ("vendored build", VENDOR)):
        if (d / "analyser.att.gz").is_file():
            types, tokens = coverage(ApertiumMorph.load(d), freq, args.top)
            log(f"{name}: {types:.1%} of the top {args.top} words, {tokens:.1%} of their tokens")


STAGES = {"corpus": stage_corpus, "wiktionary": stage_wiktionary, "llm": stage_llm, "trial": stage_trial,
          "select": stage_select, "build": stage_build, "coverage": stage_coverage}
ALL = ["corpus", "wiktionary", "trial", "select", "build", "llm", "trial", "select", "build", "coverage"]


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stages", nargs="+", choices=[*STAGES, "all"])
    p.add_argument("--top", type=int, default=5000, help="frequent words to measure coverage on")
    p.add_argument("--llm-top", type=int, default=10000,
                   help="send the unknown words among this many of the most frequent to the LLM")
    p.add_argument("--batch", type=int, default=50, help="words per LLM request")
    p.add_argument("--workers", type=int, default=8, help="LLM requests at a time")
    p.add_argument("--model", help="OpenAI model (default: OPENAI_MODEL or kal.rag's default)")
    p.add_argument("--min-total", type=int, default=MIN_COUNT,
                   help="keep a lemma only if its forms occur this often in the corpus")
    args = p.parse_args(argv)
    CACHE.mkdir(parents=True, exist_ok=True)
    for s in (ALL if args.stages == ["all"] else args.stages):
        log(f"== {s}")
        STAGES[s](args)


if __name__ == "__main__":
    main()
