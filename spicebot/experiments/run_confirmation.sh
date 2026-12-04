#!/usr/bin/env bash
# B5 of docs/BENCHMARKS.md: the strategy after the repairs that the held-out evaluation (B3) led
# to, on games nobody has looked at (a seed of its own). The scenario families and the opponents
# are the ones of B3, so they are no longer unseen: this checks that the repairs were not fitted
# to one seed, not that they generalise to other opponents.
#
# Each repair is also switched off on its own, and all five together ("frozen": the strategy as
# it was evaluated in B3), on the same games. About an hour on 12 cores.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=experiments/results
DEV="--opponents bidders --opponents traders --opponents strategists"
NEW="--opponents holdout"
VARIANTS=(
    --variant "frozen:rating_within_stock=false,first_store_protection=false,parallel_safety_bids=false,margin_aware_duration=false,cap_at_rival_cash=false"
    --variant "no_stock_guard:rating_within_stock=false"
    --variant "no_first_store_protection:first_store_protection=false,parallel_safety_bids=false"
    --variant "no_margin_length:margin_aware_duration=false"
    --variant "no_cash_cap:cap_at_rival_cash=false"
    --variant "baseline:name=baseline"
)

SEED=20261207   # never used before this run
RUN=(--games 30 --seed "$SEED" --no-games "${VARIANTS[@]}")
uv run spicebot benchmark "${RUN[@]}" $DEV --out "$OUT/B5_known_scenarios_known_opponents.json"
uv run spicebot benchmark "${RUN[@]}" $DEV --scenarios holdout.toml --out "$OUT/B5_evaluation_scenarios_known_opponents.json"
uv run spicebot benchmark "${RUN[@]}" $NEW --out "$OUT/B5_known_scenarios_evaluation_opponents.json"
uv run spicebot benchmark "${RUN[@]}" $NEW --scenarios holdout.toml --out "$OUT/B5_evaluation_scenarios_evaluation_opponents.json"

# The very games of B3 once more, with the repaired strategy. Development data, not an evaluation:
# the repairs were built by looking at these games.
AGAIN=(--games 30 --seed 20261206 --no-games)
uv run spicebot benchmark "${AGAIN[@]}" $DEV --out "$OUT/B3_after_repairs_new_games.json"
uv run spicebot benchmark "${AGAIN[@]}" $DEV --scenarios holdout.toml --out "$OUT/B3_after_repairs_new_scenarios.json"
uv run spicebot benchmark "${AGAIN[@]}" $NEW --out "$OUT/B3_after_repairs_new_opponents.json"
uv run spicebot benchmark "${AGAIN[@]}" $NEW --scenarios holdout.toml --out "$OUT/B3_after_repairs_new_scenarios_and_opponents.json"
