#!/bin/bash
cd /home/razvan/SpiceRush-wt/apex-redteam/spicebot
PY=/home/razvan/SpiceRush/spicebot/.venv/bin/python
export PYTHONPATH=src:.
OUT=/tmp/claude-1000/s/884759033213/scratchpad/rt
$PY -m arena.hostile_probe --base arena20 --hostile hostile_zone19,hostile_zone2_19,hostile_predator19,hostile_raid19,hostile_raid3_19 --map sunday40 --auction seq --ticks 300 --games 6 --workers 2 --seed redteam-dev2 > $OUT/dev2a_sunday_seq.txt 2>&1
$PY -m arena.hostile_probe --base arena20 --hostile hostile_plain4_19,hostile_coalition2_19,hostile_coalition3_19,hostile_coalition19,hostile_shill19,hostile_auction19,hostile_raid19 --map default --auction seq --ticks 150 --games 8 --workers 2 --seed redteam-dev2 > $OUT/dev2b_default_seq.txt 2>&1
$PY -m arena.hostile_probe --base arena20 --hostile hostile_plain4_19,hostile_coalition2_19,hostile_coalition19,hostile_shill19,hostile_auction19 --map default --auction par --ticks 150 --games 8 --workers 2 --seed redteam-dev2 > $OUT/dev2c_default_par.txt 2>&1
$PY -m arena.hostile_probe --base arena20 --hostile hostile_coalition19,hostile_shill19,hostile_auction19,hostile_raid3_19,hostile_zone19 --map sunday40 --auction par --ticks 200 --games 6 --workers 2 --seed redteam-dev2 > $OUT/dev2d_sunday_par.txt 2>&1
