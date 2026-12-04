#!/usr/bin/env python3
"""Play one full match on the organizers' LOCAL server: our bot against reference bots.

Our bot runs through its real entry point (`spicebot run --once`) as a separate process, exactly
as it would on competition day; the organizer role (teams, game, auction start) is played with
the local admin API. Reference bots are the organizers' unmodified Go playbot.

    uv run python experiments/local_match.py --rivals 3 --ticks 50 --tick-ms 500 --round-s 2

With ``--kill-after S`` (repeatable) our bot is killed without warning S seconds after the auction
starts and started again ``--down-s`` seconds later, to check that it recovers in mid-game.

Requires the game server on SPICEBOT_TEST_URL (default http://127.0.0.1:8080) and a playbot
binary (build: cd ../playbot && go build -o <path> ./cmd/bot; pass it with --playbot).
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from spicebot.tools.local_organizer import URL, Organizer, server_available

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rivals", type=int, default=3)
    ap.add_argument("--ticks", type=int, default=50)
    ap.add_argument("--tick-ms", type=int, default=500)
    ap.add_argument("--round-s", type=int, default=2)
    ap.add_argument("--playbot", default=str(HERE / "phase1" / "results" / "playbot_bin"))
    ap.add_argument("--playbot-contract-dur", type=int, default=None,
                    help="contract duration for the reference bots (their default of 20 is rejected in short games)")
    ap.add_argument("--out", default=str(PROJECT / "var" / "local_match"))
    ap.add_argument("--set", action="append", default=[], help="extra --set overrides for our bot")
    ap.add_argument("--kill-after", type=float, action="append", default=[],
                    help="seconds after the auction starts at which our bot is killed (SIGKILL) and restarted")
    ap.add_argument("--down-s", type=float, default=2.0, help="how long our bot stays down after each kill")
    ap.add_argument("--chaos", default=None, metavar="DELAY_MS,JITTER_MS,DROP_RATE",
                    help="route OUR bot through experiments/chaos_proxy.py with these settings (rivals connect directly)")
    ap.add_argument("--chaos-port", type=int, default=18080)
    ap.add_argument("--auction-strategy", default=None, choices=("SEQUENTIAL", "ZONE_PARALLEL"),
                    help="auction mode of the game (default: the server's, SEQUENTIAL)")
    args = ap.parse_args()
    if not server_available():
        print(f"no game server at {URL}", file=sys.stderr)
        return 2
    if args.rivals and not Path(args.playbot).exists():
        print(f"playbot binary not found at {args.playbot}", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    org = Organizer()
    org.stop_running_games()
    teams = org.create_teams(1 + args.rivals)
    us, rivals = teams[0], teams[1:]
    extra = {"auctionStrategy": args.auction_strategy} if args.auction_strategy else {}
    game_id = org.new_game([t.id for t in teams], map_id=None, playing_ticks=args.ticks, tick_interval_ms=args.tick_ms,
                           auction_round_s=args.round_s, **extra)
    print(f"game {game_id}: us={us.name!r} rivals={[t.name for t in rivals]}")

    our_url, proxy = URL, None
    if args.chaos:
        delay, jitter, drop = (args.chaos.split(",") + ["0", "0"])[:3]
        target = URL.split("://", 1)[1]
        proxy = subprocess.Popen([sys.executable, str(HERE / "chaos_proxy.py"), "--listen", str(args.chaos_port),
                                  "--target", target, "--delay-ms", delay, "--jitter-ms", jitter, "--drop-rate", drop],
                                 stderr=(out / "chaos_proxy.log").open("w"))
        our_url = f"http://127.0.0.1:{args.chaos_port}"
        time.sleep(0.5)
    # SPICEBOT_TEST_* belong to this tooling (where the local server is); the bot's configuration
    # refuses variables it does not know, so they must not reach it.
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("SPICEBOT_TEST_")}
    env = {**inherited, "SPICEBOT_PROFILE": "development", "SPICEBOT_URL": our_url, "SPICEBOT_API_KEY": us.api_key,
           "SPICEBOT_RUNTIME__VAR_DIR": str(out)}
    cmd = ["uv", "run", "spicebot", "run", "--once", "--set", 'runtime.log_format="json"', "--set", 'runtime.log_level="INFO"']
    for item in args.set:
        cmd += ["--set", item]
    bot_log = (out / "our_bot.stderr.log").open("w")

    def start_bot() -> subprocess.Popen[str]:
        # Its own process group: `uv run` starts the bot as a child, and killing only the wrapper
        # would leave the real bot running (that is how E10 first ran three bots on one key).
        return subprocess.Popen(cmd, cwd=PROJECT, env=env, stdout=subprocess.PIPE, stderr=bot_log, text=True,
                                start_new_session=True)

    procs = [("us", start_bot())]
    for i, t in enumerate(rivals):
        extra = ["--contract-dur", str(args.playbot_contract_dur)] if args.playbot_contract_dur else []
        log = (out / f"playbot_{i}.log").open("w")
        procs.append((t.name, subprocess.Popen([args.playbot, "--server", URL, "--api-key", t.api_key, *extra], stdout=log, stderr=log)))
    time.sleep(3.0)  # let everyone identify and open their stream, as in a real lobby
    org.start_auction(game_id)
    started = time.time()
    budget = 24 * (args.round_s + 0.3) * 4 + args.ticks * args.tick_ms / 1000 + 60
    summary = None
    restarts = []
    for at in sorted(args.kill_after):
        time.sleep(max(0.0, started + at - time.time()))
        os.killpg(procs[0][1].pid, signal.SIGKILL)  # no chance to clean up, like a crash or a dead laptop
        procs[0][1].wait()
        killed = time.time() - started
        time.sleep(args.down_s)
        procs[0] = ("us", start_bot())
        restarts.append({"killed_at_s": round(killed, 1), "restarted_at_s": round(time.time() - started, 1)})
        print(f"our bot killed at {killed:.1f} s, restarted at {time.time() - started:.1f} s")
    try:
        stdout, _ = procs[0][1].communicate(timeout=max(1.0, started + budget - time.time()))
        for line in reversed(stdout.strip().splitlines()):
            if line.startswith("{"):
                summary = json.loads(line)
                break
    except subprocess.TimeoutExpired:
        print("our bot did not finish in time", file=sys.stderr)
    finally:
        for name, p in procs:
            if p.poll() is None:
                if name == "us":
                    os.killpg(p.pid, signal.SIGTERM)
                else:
                    p.terminate()
        if proxy is not None:
            proxy.terminate()
        bot_log.close()
    results = org.results(game_id)
    org.close()
    standings = [{k: s[k] for k in ("rank", "teamName", "finalScore", "balance", "totalRevenue", "inventoryValue",
                                    "contractRefundValue", "ownedStores")} for s in results.get("standings", [])]
    report = {"game_id": game_id, "us": us.name, "elapsed_s": round(time.time() - started, 1), "standings": standings,
              "restarts": restarts, "chaos": args.chaos, "bot_summary": summary}
    (out / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    ours = next((s for s in standings if s["teamName"] == us.name), None)
    return 0 if ours and ours["ownedStores"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
