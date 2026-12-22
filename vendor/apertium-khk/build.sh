#!/usr/bin/env bash
# Rebuild analyser.att.gz and generator.att.gz from upstream apertium-khk plus khk.patch.
#
#   bash vendor/apertium-khk/build.sh            # runs the build in a Docker container
#   bash vendor/apertium-khk/build.sh --inside   # on Linux with hfst, curl and patch installed
#
# The recipe follows upstream's Makefile.am (twolc, lexc, compose-intersect, invert, fst2txt).
set -euo pipefail

COMMIT=4717b4821bf905497559e0225f1c0a8398e18dd3
HERE="$(cd "$(dirname "$0")" && pwd)"

if [[ "${1:-}" != "--inside" ]]; then
    MSYS_NO_PATHCONV=1 docker run --rm -v "$HERE:/out" ubuntu:24.04 bash -c '
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq && apt-get install -y -qq hfst curl ca-certificates patch >/dev/null
        bash /out/build.sh --inside'
    exit
fi

OUT="${OUT:-/out}"
[[ -d "$OUT" ]] || OUT="$HERE"
WORK="$(mktemp -d)"
cd "$WORK"
curl -sSL "https://github.com/apertium/apertium-khk/archive/$COMMIT.tar.gz" | tar xz --strip-components=1 \
    "apertium-khk-$COMMIT/apertium-khk.khk.lexc" "apertium-khk-$COMMIT/apertium-khk.khk.twol"
patch -p1 -s < "$OUT/khk.patch"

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
echo "Built $OUT/analyser.att.gz and $OUT/generator.att.gz"
