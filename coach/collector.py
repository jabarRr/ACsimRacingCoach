"""Collector: takes samples from a source, records them, sends them on.

    python -m coach.collector --record recordings/drive.jsonl
    python -m coach.collector --replay recordings/fake.jsonl
"""
import argparse
import asyncio
from pathlib import Path

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from coach.messages import Session, to_json
from coach.sources import RATE, from_game, from_recording

BACKEND = "ws://127.0.0.1:8000/ws/ingest"
MAX_WAITING = RATE * 60 * 10  # hold up to 10 minutes while the backend is away


async def send_all(queue, url, retry_delay=1.0):
    """Send queued messages, reconnecting whenever the backend goes away."""
    session = unsent = None
    while True:
        try:
            async with connect(url) as socket:
                print("Connected to backend", flush=True)
                if session:
                    await socket.send(to_json(session))  # a restarted backend forgot it
                while True:
                    if unsent is None:
                        unsent = await queue.get()
                    if isinstance(unsent, Session):
                        session = unsent
                    await socket.send(to_json(unsent))
                    unsent = None
                    queue.task_done()
        except (OSError, WebSocketException):
            print("Backend not reachable, retrying...", flush=True)
            await asyncio.sleep(retry_delay)


async def collect(source, url, record=None, retry_delay=1.0, drain_timeout=10):
    """Read the source to its end. Sending runs beside it, so a slow or missing
    backend never holds up reading or recording."""
    queue = asyncio.Queue(maxsize=MAX_WAITING)
    sender = asyncio.create_task(send_all(queue, url, retry_delay))
    file = None
    try:
        if record:
            Path(record).parent.mkdir(parents=True, exist_ok=True)
            file = open(record, "x", encoding="utf-8")  # "x": never overwrite a drive
        async for message in source:
            if file:
                file.write(to_json(message) + "\n")
            if queue.full():
                queue.get_nowait()  # drop the oldest
                queue.task_done()
            queue.put_nowait(message)
        try:
            await asyncio.wait_for(queue.join(), drain_timeout)
        except TimeoutError:
            print("Gave up sending the last samples: no backend", flush=True)
    finally:
        if file:
            file.close()
        sender.cancel()
        await asyncio.gather(sender, return_exceptions=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--replay", metavar="FILE", help="play a recording instead of the game")
    parser.add_argument("--speed", type=float, default=1.0, help="replay speed, e.g. 10")
    parser.add_argument("--record", metavar="FILE", help="save the samples to a new file")
    parser.add_argument("--url", default=BACKEND)
    args = parser.parse_args()
    if args.speed <= 0:
        parser.error("--speed must be above 0")
    if args.replay and not Path(args.replay).is_file():
        parser.error(f"no such recording: {args.replay}")
    if args.record and Path(args.record).exists():
        parser.error(f"{args.record} already exists, pick a new name")
    source = from_recording(args.replay, args.speed) if args.replay else from_game()
    try:
        asyncio.run(collect(source, args.url, args.record))
    except KeyboardInterrupt:
        print("Stopped")


if __name__ == "__main__":
    main()
