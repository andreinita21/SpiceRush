#!/bin/sh
# Red team, after the checkpoint (coordinator, 06:25): the "not done" list. Target enhanced_v3 unless said.
# One run at a time, 2 workers. Run from spicebot/ of the worktree. Outputs in docs/apex/redteam_runs/.
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
export PYTHONPATH=src:.
OUT=docs/apex/redteam_runs
J=var/arena/redteam
run() {
  name=$1; shift
  echo "== $name $(date +%H:%M:%S)"
  $PY -m arena.hostile_probe --workers 2 --out $J/$name.json "$@" > $OUT/$name.txt 2>&1
  grep -v "^detalii" $OUT/$name.txt | head -16
}
V4='{"kind": "spicebot", "strategy": "enhanced_v4"}'
R10="--param auctionRoundDurationSeconds=10"

# 1. Whole games on Default with the sniper (and two deniers).
run dev10_default_seq_300_v3 --base arena20 --hostile hostile_auction19,hostile_coalition2_19 \
    --map default --auction seq --ticks 300 --games 8 --seed redteam-dev10
# 2. The supply trap against enhanced_v4's thin start-up.
run dev11_v4_supply_sunday_seq_300 --focus "$V4" --base arena20 --hostile hostile_plain19,hostile_supply19,hostile_supply4_19 \
    --map sunday40 --auction seq --ticks 300 --games 6 --seed redteam-dev11
# 3. The real-field cells as background, sequential: the auction (closers, deniers), then whole games.
for cell in real13:practice13 real17:practice17 real20b:sunday40 realg20:practice20; do
  f=${cell%%:*}; m=${cell##*:}
  run dev13_${f}_auction --auction-only --base $f --hostile hostile_closer_$f,hostile_closer3_$f,hostile_coalition2_$f \
      $R10 --map $m --auction seq --ticks 500 --games 16 --seed redteam-dev13
done
for cell in real13:practice13 real17:practice17 real20b:sunday40 realg20:practice20; do
  f=${cell%%:*}; m=${cell##*:}
  run dev13_${f}_zone_300 --base $f --hostile hostile_plain_$f,hostile_zone2_$f,hostile_predator_$f,hostile_closer3_$f \
      $R10 --map $m --auction seq --ticks 300 --games 6 --seed redteam-dev13
done
# 4. realpar: the ZONE_PARALLEL attacks in two real-field cells (auction only).
run dev14_real20_par --auction-only --base real20 --hostile hostile_coalition_real20,hostile_closer2_real20,hostile_flood_real20,hostile_flood4_real20 \
    $R10 --map sunday40 --auction par --ticks 500 --games 12 --seed redteam-dev14
run dev14_real13_par --auction-only --base real13 --hostile hostile_coalition_real13,hostile_closer2_real13,hostile_flood_real13,hostile_flood4_real13 \
    $R10 --map practice13 --auction par --ticks 500 --games 12 --seed redteam-dev14
# 5. The other fields: openai2 and strong19, whole games.
run dev15_openai_sunday_seq_300 --base openai2 --hostile hostile_plain_openai,hostile_zone2_openai,hostile_predator_openai,hostile_closer3_openai \
    --map sunday40 --auction seq --ticks 300 --games 6 --seed redteam-dev15
run dev15_strong_sunday_seq_300 --base strong19 --hostile hostile_plain_strong,hostile_zone2_strong,hostile_predator_strong,hostile_closer3_strong \
    --map sunday40 --auction seq --ticks 300 --games 6 --seed redteam-dev15
# 6. The generated map: whole games (sequential), the auction (ZONE_PARALLEL).
run dev16_generated_seq_300 --base arena20 --hostile hostile_plain19,hostile_zone2_19,hostile_predator19,hostile_closer3_19,hostile_coalition2_19 \
    --map generated --auction seq --ticks 300 --games 6 --seed redteam-dev16
run dev16_generated_par --auction-only --base arena20 --hostile hostile_flood19,hostile_flood4_19,hostile_coalition19,hostile_closer2_19 \
    --map generated --auction par --ticks 300 --games 12 --seed redteam-dev16
echo "== done $(date +%H:%M:%S)"
