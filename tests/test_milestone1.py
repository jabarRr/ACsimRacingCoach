import asyncio
import ctypes
import mmap
import socket
import uuid

import pytest
import uvicorn

from coach.ac_memory import Game, GameNotRunning, Graphics, Physics, Static
from coach.collector import collect
from coach.fake_drive import drive
from coach.messages import Sample, Session, from_json, to_json
from coach.receiver import create_app
from coach.sources import from_game, from_recording


def make_sample(t=0.0, **changes):
    return Sample(**{**dict(t=t, status="live", lap=1, lap_time=t, position=0.3, speed=142.0,
                            throttle=0.0, brake=0.8, steer=0.1, gear=3, in_pit=False), **changes})


# Messages

def test_message_survives_json():
    for message in (Session("car", "track"), make_sample()):
        assert from_json(to_json(message)) == message


def test_old_recordings_without_a_layout_still_load():
    assert from_json('{"kind": "session", "car": "c", "track": "t"}') == Session("c", "t", "")


@pytest.mark.parametrize("text", ["nope", "[]", "5", "{}", '{"kind":"sample"}', '{"kind":[]}'])
def test_bad_message_is_a_value_error(text):
    with pytest.raises(ValueError):
        from_json(text)


# Shared memory, using stand-in pages under a private name

@pytest.fixture
def fake_game():
    prefix = f"Local\\coach_test_{uuid.uuid4().hex}_"
    blocks = {name: mmap.mmap(-1, 2048, tagname=prefix + name)
              for name in ("physics", "graphics", "static")}

    def write(name, page):
        blocks[name].seek(0)
        blocks[name].write(bytes(page))

    yield prefix, write
    for block in blocks.values():
        block.close()


def test_page_layout():
    # Byte positions worked out by hand from the game's field order.
    assert Physics.speedKmh.offset == 28
    assert Graphics.completedLaps.offset == 132
    assert Graphics.normalizedCarPosition.offset == 248
    assert Graphics.isInPitLane.offset == 276
    assert Static.carModel.offset == 68
    assert Static.track.offset == 134
    assert Static.trackSPlineLength.offset == 520
    assert Static.trackConfiguration.offset == 524


def test_reads_values_from_shared_memory(fake_game):
    prefix, write = fake_game
    write("physics", Physics(packetId=7, gas=0.25, brake=0.5, gear=4, speedKmh=142))
    write("graphics", Graphics(status=2, completedLaps=3, iCurrentTime=31200,
                               normalizedCarPosition=0.5, isInPitLane=1))
    write("static", Static(carModel="ks_mazda_mx5_cup", track="ks_vallelunga",
                           trackConfiguration="club_circuit"))
    game = Game(prefix)
    packet, session, sample = game.read(1.5)
    game.close()
    assert packet == 7
    assert session == Session("ks_mazda_mx5_cup", "ks_vallelunga", "club_circuit")
    assert sample == Sample(t=1.5, status="live", lap=3, lap_time=31.2, position=0.5, speed=142,
                            throttle=0.25, brake=0.5, steer=0, gear=3, in_pit=True)


def test_missing_game_is_reported_not_created():
    prefix = f"Local\\coach_missing_{uuid.uuid4().hex}_"
    for _ in range(2):  # a second failure shows the first try created nothing
        with pytest.raises(GameNotRunning):
            Game(prefix)


def test_game_source_skips_repeats_and_reports_new_car():
    a, b = Session("a", "t"), Session("b", "t")
    readings = [(1, a, make_sample(0)), (1, a, make_sample(1)), (2, a, make_sample(2)),
                (2, a, make_sample(3, status="paused")), (3, b, make_sample(4))]

    class StubGame:
        def read(self, t):
            return readings.pop(0)

        def close(self):
            pass

    async def run():
        source, seen = from_game(StubGame), []
        async for message in source:
            seen.append(message)
            if len(seen) == 6:
                break
        await source.aclose()
        return seen

    seen = asyncio.run(run())
    assert [m if isinstance(m, Session) else m.t for m in seen] == [a, 0, 2, 3, b, 4]


# The made-up drive

def test_fake_drive_looks_like_driving():
    samples = [m for m in drive() if isinstance(m, Sample)]
    assert {s.lap for s in samples} == {0, 1, 2, 3}
    assert all(0 <= s.position < 1 and 0 <= s.brake <= 1 for s in samples)
    for before, after in zip(samples, samples[1:]):
        assert after.position > before.position or after.lap == before.lap + 1

    def braking_starts(lap):  # for corner 2, at 1300 m
        return next(s.position for s in samples
                    if s.lap == lap and s.position * 3000 > 900 and s.brake > 0.5) * 3000

    assert 10 < braking_starts(3) - braking_starts(2) < 14


# Collector to receiver, over a real WebSocket

class Backend:
    def __init__(self, port, received):
        config = uvicorn.Config(create_app(received.append), host="127.0.0.1", port=port,
                                log_level="error")
        self.server = uvicorn.Server(config)

    async def __aenter__(self):
        self.task = asyncio.create_task(self.server.serve())
        while not self.server.started:
            await asyncio.sleep(0.01)

    async def __aexit__(self, *_):
        self.server.should_exit = True
        await self.task


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def url(port):
    return f"ws://127.0.0.1:{port}/ws/ingest"


def test_replay_arrives_complete_and_records_the_same(tmp_path):
    messages = list(drive(laps=1))
    original, copy = tmp_path / "in.jsonl", tmp_path / "new" / "out.jsonl"
    original.write_text("".join(to_json(m) + "\n" for m in messages))
    received, port = [], free_port()

    async def run():
        async with Backend(port, received):
            await collect(from_recording(original, speed=1000), url(port), copy)

    asyncio.run(run())
    assert received == messages
    assert copy.read_text() == original.read_text()


def test_replay_keeps_original_timing(tmp_path):
    path = tmp_path / "in.jsonl"
    path.write_text("".join(to_json(make_sample(t)) + "\n" for t in (5.0, 5.2, 5.4)))

    async def run():
        loop = asyncio.get_running_loop()
        start = loop.time()
        async for _ in from_recording(path, speed=2):
            pass
        return loop.time() - start

    assert 0.18 < asyncio.run(run()) < 0.6


def test_collector_survives_backend_restart():
    first, second, port = [], [], free_port()
    session = Session("car", "track")

    async def run():
        restarted = asyncio.Event()

        async def source():
            yield session
            yield make_sample(0)
            await restarted.wait()
            yield make_sample(1)

        job = asyncio.create_task(collect(source(), url(port), retry_delay=0.05))
        await asyncio.sleep(0.1)  # starts with no backend at all
        async with Backend(port, first):
            while len(first) < 2:
                await asyncio.sleep(0.01)
        async with Backend(port, second):
            restarted.set()  # the next sample is what reveals the lost connection
            await job

    asyncio.run(asyncio.wait_for(run(), 8))
    assert first == [session, make_sample(0)]
    assert second == [session, make_sample(1)]


def test_never_overwrites_a_recording(tmp_path):
    path = tmp_path / "drive.jsonl"
    path.write_text("precious")

    async def empty():
        return
        yield

    with pytest.raises(FileExistsError):
        asyncio.run(collect(empty(), url(free_port()), path))
    assert path.read_text() == "precious"
