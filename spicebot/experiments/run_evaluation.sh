#!/usr/bin/env bash
# B3: the held-out evaluation of docs/BENCHMARKS.md. It was run ONCE, on 4 December 2026, at
# commit b44c2f7, after the strategy and its configuration had been frozen and committed. Its
# results are kept as they came out: do NOT run this script again over them. The strategy has
# changed since because of what they showed (docs/EXPERIMENTS.md, E24 and E25); what it does
# now on the same games is written by experiments/run_confirmation.sh to other files.
#
# What it played: games never used while developing. A seed of its own, the scenario families of
# config/holdout.toml, and the opponents of sim/opponents/holdout.py, which were written
# separately, without knowledge of the strategy (their author checked that they play legally in
# one short tournament that also seated the strategy; nothing in the strategy changed after it).
#
# The rule it follows: if the strategy is changed because of what these results show, they stop
# being an evaluation of it, and a new held-out set is needed before claiming anything of the kind.
# About 20 minutes on 12 cores.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=experiments/results
if [ -e "$OUT/B3_new_games.json" ] && [ "${OVERWRITE_EVALUATION:-}" != "yes" ]; then
    echo "B3 has been run and its results are kept as they are (see the note at the top of this script)." >&2
    exit 1
fi
SEED=20261206   # never used during development, which ran on single-digit seeds (1 by default)
DEV="--opponents bidders --opponents traders --opponents strategists"
NEW="--opponents holdout"
BASE=(--games 30 --seed "$SEED" --variant "baseline:name=baseline" --no-games)

# Known scenarios and known opponents, new games: how much of B1 was luck with the seed.
uv run spicebot benchmark "${BASE[@]}" $DEV --out "$OUT/B3_new_games.json"
# Scenario families never used in development, known opponents.
uv run spicebot benchmark "${BASE[@]}" $DEV --scenarios holdout.toml --out "$OUT/B3_new_scenarios.json"
# Known scenario families, only opponents the strategy has never played.
uv run spicebot benchmark "${BASE[@]}" $NEW --out "$OUT/B3_new_opponents.json"
# Both new.
uv run spicebot benchmark "${BASE[@]}" $NEW --scenarios holdout.toml --out "$OUT/B3_new_scenarios_and_opponents.json"
