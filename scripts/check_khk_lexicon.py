"""Check vendor/apertium-khk/extra.lexc against the build without it.

Builds the transducer twice with pairs (Docker): without extra.lexc (work/base) and with it
(work/full). Every analysis:form pair of the first must be in the second: the extra stems may add
readings, never take one away. Then reports how much of the Mongolian Wikipedia word count
(models/khk-lexicon/freq.tsv, from scripts/build_khk_lexicon.py corpus) each build reads.

Usage:  python scripts/check_khk_lexicon.py [--reuse] [--top 5000]
"""
from __future__ import annotations

import argparse
import collections
import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agg.att import ApertiumMorph   # noqa: E402
from scripts.build_khk_lexicon import WORK, coverage, load_freq, run_build   # noqa: E402


def pairs(path: Path) -> set[str]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return {line.rstrip("\n") for line in fh}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reuse", action="store_true", help="use work/base and work/full if they exist")
    p.add_argument("--top", type=int, default=5000)
    args = p.parse_args(argv)
    for sub, env in (("base", {"NOEXTRA": "1"}), ("full", {})):
        if not (args.reuse and (WORK / sub / "pairs.txt.gz").is_file()):
            run_build({**env, "PAIRS": "1", "OUTSUB": f"work/{sub}"})
    base, full = pairs(WORK / "base" / "pairs.txt.gz"), pairs(WORK / "full" / "pairs.txt.gz")
    lost = sorted(base - full)
    added = full - base
    lemmas = collections.Counter(a.split("<", 1)[0] for a in added)
    print(f"pairs: {len(base)} without extra.lexc, {len(full)} with it; "
          f"{len(added)} added for {len(lemmas)} lemmas, {len(lost)} lost")
    for line in lost[:20]:
        print("  lost:", line)
    freq = load_freq()
    for name, sub in (("without extra.lexc", "base"), ("with extra.lexc", "full")):
        types, tokens = coverage(ApertiumMorph.load(WORK / sub), freq, args.top)
        print(f"{name}: reads {types:.1%} of the top {args.top} corpus words, {tokens:.1%} of their tokens")
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main())
