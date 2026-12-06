#!/usr/bin/env bash
# E47 (second part): enhanced_v4 against a field with the "rating investors" of practice game 20,
# and the weight it gives its own rating there. Run from spicebot/ after e47_batch.sh:
#   bash experiments/e47b_batch.sh [workers] [games]   -> var/arena/e47v/*.json
set -u
W=${1:-8}; G=${2:-40}
OUT=var/arena/e47v; mkdir -p $OUT
V2='{"kind":"spicebot","strategy":"enhanced_v2"}'
GC='{"kind":"spicebot","strategy":"gemini-carbon"}'
V4='{"kind":"spicebot","strategy":"enhanced_v4"}'
run() { name=$1; a=$2; b=$3; shift 3
  [ -s $OUT/$name.json ] && { echo "have $name"; return; }
  .venv/bin/python -m arena.duel --a "$a" --b "$b" --ticks 500 --games $G --workers $W --seed e45 --out $OUT/$name.json "$@" > /dev/null 2>&1
  echo "done $name $(date +%H:%M:%S)"; }
INV="--field investors19 --map sunday40"
run inv_v4_v2   "$V2" "$V4" $INV
run inv_v4_gc   "$GC" "$V4" $INV
run inv_v4_rw03 "$V4" '{"kind":"spicebot","strategy":"enhanced_v4","set":{"rating_weight":0.3}}' $INV
run inv_v4_rw08 "$V4" '{"kind":"spicebot","strategy":"enhanced_v4","set":{"rating_weight":0.8}}' $INV
run inv_v4_rw12 "$V4" '{"kind":"spicebot","strategy":"enhanced_v4","set":{"rating_weight":1.2}}' $INV
run obs_v4_rw08 "$V4" '{"kind":"spicebot","strategy":"enhanced_v4","set":{"rating_weight":0.8}}' --field observed19 --map sunday40
echo ALLDONE_B
