#!/usr/bin/env python3
"""A TCP proxy that makes the local game server behave like a distant, unreliable one.

Every chunk of bytes, in both directions, is delayed by a latency drawn around --delay-ms
(+/- --jitter-ms). With --drop-rate, a fraction of connections is cut abruptly at a random
moment, as a flaky network or a restarting load balancer would do. HTTP keep-alive and the
event stream pass through unchanged.

    uv run python experiments/chaos_proxy.py --listen 18080 --target 127.0.0.1:8080 --delay-ms 120 --jitter-ms 80

Used by experiments/local_match.py --chaos ... so that only OUR bot goes through it.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import random
import sys


class Chaos:
    def __init__(self, target: tuple[str, int], delay_ms: float, jitter_ms: float, drop_rate: float, seed: int) -> None:
        self.target = target
        self.delay_s = delay_ms / 1000.0
        self.jitter_s = jitter_ms / 1000.0
        self.drop_rate = drop_rate
        self.rng = random.Random(seed)
        self.connections = 0
        self.dropped = 0

    def _latency(self) -> float:
        return max(0.0, self.delay_s + self.rng.uniform(-self.jitter_s, self.jitter_s))

    async def _pipe(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, cut: asyncio.Event) -> None:
        # One queue per direction keeps the bytes in order while each chunk waits out its own delay.
        queue: asyncio.Queue[tuple[float, bytes] | None] = asyncio.Queue()
        loop = asyncio.get_running_loop()

        async def sender() -> None:
            while (item := await queue.get()) is not None:
                due, data = item
                await asyncio.sleep(max(0.0, due - loop.time()))
                if cut.is_set():
                    return
                writer.write(data)
                with contextlib.suppress(ConnectionError):
                    await writer.drain()

        task = asyncio.ensure_future(sender())
        try:
            while not cut.is_set() and (data := await reader.read(65536)):
                # Half the round trip in each direction.
                await queue.put((loop.time() + self._latency() / 2.0, data))
        except ConnectionError:
            pass
        finally:
            await queue.put(None)
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def handle(self, client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
        self.connections += 1
        cut = asyncio.Event()
        try:
            server_r, server_w = await asyncio.open_connection(*self.target)
        except OSError:
            client_w.close()
            return
        if self.rng.random() < self.drop_rate:
            self.dropped += 1
            asyncio.get_running_loop().call_later(self.rng.uniform(0.05, 3.0), cut.set)
        up = asyncio.ensure_future(self._pipe(client_r, server_w, cut))
        down = asyncio.ensure_future(self._pipe(server_r, client_w, cut))
        waiter = asyncio.ensure_future(cut.wait())
        await asyncio.wait({up, down, waiter}, return_when=asyncio.FIRST_COMPLETED)
        cut.set()
        for writer in (client_w, server_w):
            with contextlib.suppress(Exception):
                writer.transport.abort() if waiter.done() else writer.close()
        for task in (up, down, waiter):
            task.cancel()
        await asyncio.gather(up, down, waiter, return_exceptions=True)


async def serve(args: argparse.Namespace) -> None:
    host, _, port = args.target.rpartition(":")
    chaos = Chaos((host or "127.0.0.1", int(port)), args.delay_ms, args.jitter_ms, args.drop_rate, args.seed)
    server = await asyncio.start_server(chaos.handle, "127.0.0.1", args.listen)
    print(
        f"chaos proxy on 127.0.0.1:{args.listen} -> {args.target}: delay {args.delay_ms}+/-{args.jitter_ms} ms, "
        f"drop {args.drop_rate:.0%}",
        file=sys.stderr,
        flush=True,
    )
    try:
        async with server:
            await server.serve_forever()
    finally:
        print(f"chaos proxy: {chaos.connections} connections, {chaos.dropped} cut", file=sys.stderr, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listen", type=int, required=True)
    ap.add_argument("--target", default="127.0.0.1:8080")
    ap.add_argument("--delay-ms", type=float, default=100.0, help="mean round-trip latency added")
    ap.add_argument("--jitter-ms", type=float, default=50.0)
    ap.add_argument("--drop-rate", type=float, default=0.0, help="share of connections cut abruptly")
    ap.add_argument("--seed", type=int, default=1)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(ap.parse_args()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
