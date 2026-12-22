#!/usr/bin/env bash
# Rebuild analyser.att.gz and generator.att.gz from upstream apertium-kat plus kat.patch.
#
#   bash vendor/apertium-kat/build.sh            # runs the build in a Docker container
#   bash vendor/apertium-kat/build.sh --inside   # on Linux with hfst, lexd, curl and patch installed
#   NOPATCH=1 bash vendor/apertium-kat/build.sh  # unpatched upstream, into $OUT (for comparisons)
#
# The recipe follows upstream's Makefile.am (twolc, lexd, txt2fst, compose-intersect, invert, fst2txt).
set -euo pipefail

COMMIT=beda20d052892ec03c89cf7d985599f0af728916
HERE="$(cd "$(dirname "$0")" && pwd)"

if [[ "${1:-}" != "--inside" ]]; then
    MSYS_NO_PATHCONV=1 docker run --rm -e NOPATCH="${NOPATCH:-}" -e OUT=/out/"${OUTSUB:-}" \
        -v "$HERE:/out" ubuntu:24.04 bash -c '
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq && apt-get install -y -qq hfst lexd curl ca-certificates patch >/dev/null
        bash /out/build.sh --inside'
    exit
fi

OUT="${OUT:-/out}"
mkdir -p "$OUT" 2>/dev/null || OUT="$HERE"
WORK="$(mktemp -d)"
cd "$WORK"
curl -sSL "https://github.com/apertium/apertium-kat/archive/$COMMIT.tar.gz" | tar xz --strip-components=1 \
    "apertium-kat-$COMMIT/apertium-kat.kat.lexd" "apertium-kat-$COMMIT/apertium-kat.kat.twol"
[[ -n "${NOPATCH:-}" ]] || patch -p1 -s < "$HERE/kat.patch"

grep -v 'Dir/LR' apertium-kat.kat.lexd > RL.lexd
grep -v 'Dir/RL' apertium-kat.kat.lexd > LR.lexd
hfst-twolc -q apertium-kat.kat.twol -o twol.hfst
for d in LR RL; do
    lexd "$d.lexd" "$d.lexd.att"
    hfst-txt2fst "$d.lexd.att" -o "$d.lexd.hfst"
    hfst-compose-intersect -1 "$d.lexd.hfst" -2 twol.hfst -o "$d.hfst"
done
hfst-invert LR.hfst | hfst-fst2fst -O -o automorf.hfst
hfst-fst2fst -O RL.hfst -o autogen.hfst
hfst-fst2txt automorf.hfst | gzip -9 -n > "$OUT/analyser.att.gz"
hfst-fst2txt autogen.hfst | gzip -9 -n > "$OUT/generator.att.gz"
# every analysis:form pair, for checking a patch against upstream
hfst-fst2strings -c 0 RL.hfst | gzip -9 -n > "$OUT/pairs.txt.gz"
echo "Built $OUT/analyser.att.gz and $OUT/generator.att.gz"
