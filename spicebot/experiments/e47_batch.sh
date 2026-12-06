#!/usr/bin/env bash
# E47: enhanced_v4 as paired duels against enhanced_v2 and against gemini-carbon, on the fields of
# E45 plus the OpenAI field with one round at a time. Run from spicebot/:
#   bash experiments/e47_batch.sh [workers] [games]   -> var/arena/e47v/*.json
#   (OUT=dir for another folder; SEQ_ONLY=1 leaves out the zone-parallel field)
set -u
W=${1:-8}; G=${2:-40}
OUT=${OUT:-var/arena/e47v}; mkdir -p $OUT
V2='{"kind":"spicebot","strategy":"enhanced_v2"}'
GC='{"kind":"spicebot","strategy":"gemini-carbon"}'
V4='{"kind":"spicebot","strategy":"enhanced_v4"}'
run() { name=$1; a=$2; b=$3; shift 3
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  .venv/bin/python -m arena.duel --a "$a" --b "$b" --ticks 500 --games $G --workers $W --seed e45 --out $OUT/$name.json "$@" > /dev/null 2>&1
  echo "done $name $(date +%H:%M:%S)"; }
field() { tag=$1; shift
  run ${tag}_v4_v2 "$V2" "$V4" "$@"
  run ${tag}_v4_gc "$GC" "$V4" "$@"
}
field obs   --field observed19 --map sunday40
field pw    --field pricewar19 --map sunday40
field s19   --field strong19
field s19d  --field strong19 --map default
field cp5   --field v2copies5
[ -n "${SEQ_ONLY:-}" ] || field o2par --field openai2 --auction ZONE_PARALLEL
field o2seq --field openai2
echo ALLDONE
