import asyncio
import json

import pytest
import uvicorn
from websockets.asyncio.client import connect

from coach.collector import collect
from coach.fake_drive import drive
from coach.live import Live
from coach.messages import Sample, Session
from coach.receiver import Drive, create_app
from coach.storage import Storage


@pytest.fixture(scope="module")
def watched():
    """Drive four laps, noting the live values at every sample."""
    storage, live, seen = Storage(":memory:"), Live(), []
    session = Drive(storage, live)
    for message in drive(laps=4):
        session.add(message)
        if isinstance(message, Sample):
            seen.append((message.lap, message.position, live.snapshot()))
    session.end("done")
    storage.close()
    return live, seen


def near(seen, lap, position):
    return next(snap["car"] for n, p, snap in seen if n == lap and p >= position)


def test_no_gap_before_the_line_or_without_a_best_lap(watched):
    _, seen = watched
    assert near(seen, 0, 0.97)["lap_time"] is None
    assert near(seen, 0, 0.97)["gap"] is None
    first = near(seen, 1, 0.5)
    assert first["lap_time"] > 20 and first["gap"] is None


def test_gap_appears_where_the_time_was_won(watched):
    # Lap 3 is compared with lap 2, which braked early for the corner at 43%.
    _, seen = watched
    assert near(seen, 3, 0.35)["gap"] == pytest.approx(0, abs=0.01)
    assert near(seen, 3, 0.50)["gap"] == pytest.approx(-0.134, abs=0.01)
    assert near(seen, 3, 0.95)["gap"] == pytest.approx(-0.134, abs=0.01)


def test_new_best_is_used_straight_away(watched):
    # Lap 4 matches lap 3, so the gap is about zero only if lap 3 is now the best.
    live, seen = watched
    assert near(seen, 4, 0.5)["gap"] == pytest.approx(0, abs=0.01)
    assert live.laps_saved == 3
    assert live.last_lap["number"] == 3 and live.last_lap["new_best"]


def test_nothing_is_left_on_show_after_the_collector_leaves(watched):
    live, _ = watched
    assert live.snapshot()["connected"] is False
    assert live.snapshot()["car"] is None


def test_page_gets_the_newest_values_not_every_sample():
    async def run():
        server = uvicorn.Server(uvicorn.Config(
            create_app(storage=Storage(":memory:")), host="127.0.0.1", port=0, log_level="error"))
        task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.01)
        address = f"ws://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        samples = [m for m in drive(laps=1) if isinstance(m, Sample)][:60]

        async def one_second_of_driving():
            yield Session("car", "track")
            for sample in samples:
                yield sample
                await asyncio.sleep(1 / 60)

        async with connect(f"{address}/ws/live") as page:
            seen = [json.loads(await page.recv())]
            await collect(one_second_of_driving(), f"{address}/ws/ingest")
            while seen[-1]["connected"] or len(seen) == 1:
                seen.append(json.loads(await asyncio.wait_for(page.recv(), 3)))
        server.should_exit = True
        await asyncio.wait_for(task, 5)  # an open page must not block stopping
        return samples, seen

    samples, seen = asyncio.run(run())
    cars = [message["car"] for message in seen if message["car"]]
    assert 5 <= len(cars) <= 25
    assert cars[-1]["position"] >= samples[-10].position
    assert seen[0]["connected"] is False and seen[-1]["connected"] is False
