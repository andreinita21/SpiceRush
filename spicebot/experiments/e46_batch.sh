#!/usr/bin/env bash
# E46: the teammates' gemini-carbon (and variants of it) as paired duels against enhanced_v2, on
# the six fields of E45. Run from spicebot/:  bash experiments/e46_batch.sh [workers] [games]
set -u
W=${1:-8}; G=${2:-40}
OUT=var/arena/e46; mkdir -p $OUT
V2='{"kind":"spicebot","strategy":"enhanced_v2"}'
run() { name=$1; a=$2; b=$3; shift 3
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  .venv/bin/python -m arena.duel --a "$a" --b "$b" --ticks 500 --games $G --workers $W --seed e45 --out $OUT/$name.json "$@" > /dev/null 2>&1
  echo "done $name $(date +%H:%M:%S)"; }
field() { tag=$1; shift
  run ${tag}_carbon     "$V2" '{"kind":"spicebot","strategy":"gemini-carbon"}' "$@"
  run ${tag}_carbonmin5 "$V2" '{"kind":"spicebot","strategy":"gemini-carbon","set":{"min_duration":5}}' "$@"
  run ${tag}_carbonmin7 "$V2" '{"kind":"spicebot","strategy":"gemini-carbon","set":{"min_duration":7}}' "$@"
}
field obs   --field observed19 --map sunday40
field pw    --field pricewar19 --map sunday40
field o2par --field openai2 --auction ZONE_PARALLEL
field s19   --field strong19
field s19d  --field strong19 --map default
field cp5   --field v2copies5
echo ALLDONE
