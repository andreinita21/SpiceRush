#!/bin/sh
# Red team, resumed session: the base rate of one-store and DNQ auctions in other fields and maps
# (no attacker), auction only, dev seed. real20 is played with its 10 s rounds (FIELD_PARAMS).
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
export PYTHONPATH=src:.
OUT=docs/apex/redteam_runs
J=var/arena/redteam
run() {
  name=$1; shift
  echo "== $name $(date +%H:%M:%S)"
  $PY -m arena.hostile_probe --auction-only --workers 2 --out $J/$name.json "$@" > $OUT/$name.txt 2>&1
  grep -v "^detalii" $OUT/$name.txt
}
FOCUS=${FOCUS:-'{"kind": "spicebot", "strategy": "enhanced_v3"}'}
TAG=${TAG:-v3}
run dev6_base_fields_sunday_seq_$TAG --focus "$FOCUS" --base openai2 --hostile strong19 \
    --map sunday40 --auction seq --ticks 500 --games 20 --seed redteam-dev6
run dev6_base_arena_generated_seq_$TAG --focus "$FOCUS" --base arena20 \
    --map generated --auction seq --ticks 500 --games 20 --seed redteam-dev6
run dev6_base_real20_sunday_seq_$TAG --focus "$FOCUS" --base real20 --param auctionRoundDurationSeconds=10 \
    --map sunday40 --auction seq --ticks 500 --games 12 --seed redteam-dev6
echo "== done $(date +%H:%M:%S)"
