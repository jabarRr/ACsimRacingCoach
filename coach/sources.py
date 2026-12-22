"""Where samples come from: the real game, or a recording.

Both produce the same messages, so the collector cannot tell them apart.
"""
import asyncio
import time

from coach.ac_memory import Game, GameNotRunning
from coach.messages import Sample, from_json

RATE = 60  # samples per second


async def from_game(open_game=Game):
    """Yield messages from the running game until cancelled."""
    game = None
    try:
        while game is None:
            try:
                game = open_game()
            except GameNotRunning:
                print("Waiting for Assetto Corsa...", flush=True)
                await asyncio.sleep(2)

        start = next_tick = time.perf_counter()
        last_session = last_seen = None
        while True:
            packet, session, sample = game.read(time.perf_counter() - start)
            # An unchanged packet number means the game has nothing new.
            if (packet, sample.status) != last_seen:
                last_seen = (packet, sample.status)
                if session != last_session:
                    last_session = session
                    yield session
                yield sample
            # Aim at fixed times, so small delays do not add up.
            next_tick = max(next_tick + 1 / RATE, time.perf_counter() - 1 / RATE)
            await asyncio.sleep(max(0, next_tick - time.perf_counter()))
    finally:
        if game:
            game.close()


async def from_recording(path, speed=1.0):
    """Yield a recording's messages with their original timing."""
    start = first_t = None
    with open(path, encoding="utf-8") as file:
        for line in file:
            message = from_json(line)
            if isinstance(message, Sample):
                if first_t is None:
                    start, first_t = time.perf_counter(), message.t
                due = start + (message.t - first_t) / speed
                await asyncio.sleep(max(0, due - time.perf_counter()))
            yield message
