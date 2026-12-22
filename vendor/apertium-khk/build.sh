#!/usr/bin/env bash
# Rebuild analyser.att.gz and generator.att.gz from upstream apertium-khk, khk.patch and extra.lexc.
#
#   bash vendor/apertium-khk/build.sh            # runs the build in a Docker container
#   bash vendor/apertium-khk/build.sh --inside   # on Linux with hfst, curl and patch installed
#
# Switches (environment variables):
#   NOPATCH=1          upstream as it is (implies NOEXTRA)
#   NOEXTRA=1          without extra.lexc
#   EXTRA=work/x.lexc  another extra lexicon, relative to this directory (default extra.lexc)
#   OUTSUB=work/trial  write into this subdirectory instead of here
#   PAIRS=1            also write pairs.txt.gz: every analysis:form pair, without clitics
#   LOOKUP=work/a.txt  also run these analyses (one a line) through the generator, into lookup.txt
#
# The recipe follows upstream's Makefile.am (twolc, lexc, compose-intersect, invert, fst2txt).
set -euo pipefail

COMMIT=4717b4821bf905497559e0225f1c0a8398e18dd3
HERE="$(cd "$(dirname "$0")" && pwd)"

if [[ "${1:-}" != "--inside" ]]; then
    MSYS_NO_PATHCONV=1 docker run --rm -e NOPATCH="${NOPATCH:-}" -e NOEXTRA="${NOEXTRA:-}" \
        -e EXTRA="${EXTRA:-}" -e PAIRS="${PAIRS:-}" -e LOOKUP="${LOOKUP:-}" -e OUT=/out/"${OUTSUB:-}" \
        -v "$HERE:/out" ubuntu:24.04 bash -c '
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq && apt-get install -y -qq hfst curl ca-certificates patch >/dev/null
        bash /out/build.sh --inside'
    exit
fi

OUT="${OUT:-/out}"
mkdir -p "$OUT" 2>/dev/null || OUT="$HERE"
WORK="$(mktemp -d)"
cd "$WORK"
curl -sSL "https://github.com/apertium/apertium-khk/archive/$COMMIT.tar.gz" | tar xz --strip-components=1 \
    "apertium-khk-$COMMIT/apertium-khk.khk.lexc" "apertium-khk-$COMMIT/apertium-khk.khk.twol"
if [[ -z "${NOPATCH:-}" ]]; then
    patch -p1 -s < "$HERE/khk.patch"
    if [[ -z "${NOEXTRA:-}" ]]; then
        cat "$HERE/${EXTRA:-extra.lexc}" >> apertium-khk.khk.lexc
    else   # the Root lexicon names the extra lexicons: take them out
        sed -i -E '/^(Nouns|Verbs|Adjectives|Adverbs)Extra ;/d' apertium-khk.khk.lexc
    fi
fi

grep -v 'Dir/RL' apertium-khk.khk.lexc > LR.lexc
grep -v 'Dir/LR' apertium-khk.khk.lexc > RL.lexc
hfst-twolc -q apertium-khk.khk.twol -o twol.hfst
hfst-lexc -q LR.lexc -o LR.lexc.hfst
hfst-lexc -q RL.lexc -o RL.lexc.hfst
hfst-compose-intersect -1 LR.lexc.hfst -2 twol.hfst -o LR.hfst
hfst-compose-intersect -1 RL.lexc.hfst -2 twol.hfst -o RL.hfst
hfst-invert LR.hfst | hfst-fst2fst -O -o automorf.hfst
hfst-fst2fst -O RL.hfst -o autogen.hfst
hfst-fst2txt automorf.hfst | gzip -9 -n > "$OUT/analyser.att.gz"
hfst-fst2txt autogen.hfst | gzip -9 -n > "$OUT/generator.att.gz"
if [[ -n "${PAIRS:-}" ]]; then   # clitic forms (+уу, +вэ …) left out: they only repeat every form
    hfst-fst2strings -c 0 RL.hfst | grep -v '+' | gzip -9 -n > "$OUT/pairs.txt.gz"
fi
if [[ -n "${LOOKUP:-}" ]]; then
    hfst-lookup -q autogen.hfst < "$HERE/$LOOKUP" > "$OUT/lookup.txt"
fi
echo "Built $OUT/analyser.att.gz and $OUT/generator.att.gz"
