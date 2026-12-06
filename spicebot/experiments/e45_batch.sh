#!/usr/bin/env bash
# E45: candidates for the next strategy, as paired duels against enhanced_v2 (simulator).
# Run from spicebot/:  bash experiments/e45_batch.sh [workers] [games]   -> var/arena/e45/*.json
set -u
W=${1:-8}; G=${2:-40}
OUT=var/arena/e45; mkdir -p $OUT
V2='{"kind":"spicebot","strategy":"enhanced_v2"}'
P2='{"kind":"prototype","name":"enhanced_v2"}'
run() { name=$1; a=$2; b=$3; shift 3
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  .venv/bin/python -m arena.duel --a "$a" --b "$b" --ticks 500 --games $G --workers $W --seed e45 --out $OUT/$name.json "$@" > /dev/null 2>&1
  echo "done $name $(date +%H:%M:%S)"; }
field() { tag=$1; shift
  run ${tag}_min5      "$V2" '{"kind":"spicebot","strategy":"enhanced_v2","set":{"min_duration":5}}' "$@"
  run ${tag}_min5ev2   "$V2" '{"kind":"spicebot","strategy":"enhanced_v2","set":{"min_duration":5,"evidence_premium":2}}' "$@"
  run ${tag}_min5ev3   "$V2" '{"kind":"spicebot","strategy":"enhanced_v2","set":{"min_duration":5,"evidence_premium":3}}' "$@"
  run ${tag}_growth    "$P2" '{"kind":"prototype","name":"growth_start"}' "$@"
  run ${tag}_growthev2 "$P2" '{"kind":"prototype","name":"growth_start","set":{"evidence_premium":2}}' "$@"
  run ${tag}_v3        "$V2" '{"kind":"spicebot","strategy":"enhanced_v3"}' "$@"
}
field obs   --field observed19 --map sunday40
field pw    --field pricewar19 --map sunday40
field o2par --field openai2 --auction ZONE_PARALLEL
field s19   --field strong19
field s19d  --field strong19 --map default
field cp5   --field v2copies5
run obs_rw035 "$V2" '{"kind":"spicebot","strategy":"enhanced_v2","set":{"rating_weight":0.35}}' --field observed19 --map sunday40
run obs_rw07  "$V2" '{"kind":"spicebot","strategy":"enhanced_v2","set":{"rating_weight":0.7}}' --field observed19 --map sunday40
run obs_min4  "$V2" '{"kind":"spicebot","strategy":"enhanced_v2","set":{"min_duration":4}}' --field observed19 --map sunday40
run obs_min7  "$V2" '{"kind":"spicebot","strategy":"enhanced_v2","set":{"min_duration":7}}' --field observed19 --map sunday40
echo ALLDONE
