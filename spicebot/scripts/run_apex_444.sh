#!/usr/bin/env bash
# Starts apex_444 exactly as it played on 6 December 2026, 09:43-10:06, when it finished 1st of 19
# with 3,495,847 (run: battles/20261206-094112-apex_444-Byte_M3_Pro_3, journal entry E52).
#
#   spicebot/scripts/run_apex_444.sh                  launcher page on port 8790 (or the next free one)
#   spicebot/scripts/run_apex_444.sh --port 8795      another port
#   spicebot/scripts/run_apex_444.sh --no-browser     do not open the page by itself
#
# The API key is pasted in the page that opens; it is never given on the command line.

NAME="apex_444"
STRATEGY="apex_444"
REF_LABEL="eticheta apex_444-rank1-20261206-0943"
COMMIT="314af5606c8f1c48035eec1b2ab9d2a64906e457"
PORT="8790"
RESULT="locul 1 din 19, 3.495.847, 6 decembrie 09:43"

. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/played_bot.sh"
