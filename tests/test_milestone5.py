import asyncio
import json
import urllib.error
import urllib.request

import pytest
import uvicorn

from coach.fake_drive import drive
from coach.laps import Lap
from coach.messages import Session
from coach.receiver import DASHBOARD, Drive, create_app
from coach.storage import Storage


def ask(storage, *paths):
    """Start the real server, fetch each path, and return (status, type, body) for each."""
    def fetch(address):
        try:
            with urllib.request.urlopen(address, timeout=5) as reply:
                return reply.status, reply.headers["content-type"], reply.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers["content-type"], error.read()

    async def run():
        server = uvicorn.Server(uvicorn.Config(
            create_app(storage=storage), host="127.0.0.1", port=0, log_level="error"))
        task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        replies = [await asyncio.to_thread(fetch, f"http://127.0.0.1:{port}{path}")
                   for path in paths]
        server.should_exit = True
        await task
        return replies

    return asyncio.run(run())


@pytest.fixture(scope="module")
def storage():
    storage = Storage(":memory:")
    session = Drive(storage)
    for message in drive(laps=4):
        session.add(message)
    yield storage
    storage.close()


def test_lap_list_marks_one_best_per_place(storage):
    [(status, _, body)] = ask(storage, "/api/laps")
    assert status == 200
    assert [(lap["lap_number"], lap["is_best"]) for lap in json.loads(body)] == [
        (1, False), (2, False), (3, True)]


def test_each_layout_has_its_own_best():
    storage = Storage(":memory:")
    for layout, time in [("club", 55), ("full", 95), ("full", 97)]:
        storage.add_lap(storage.add_session(Session("a", "x", layout)), Lap(1, time, []))
    [(_, _, body)] = ask(storage, "/api/laps")
    assert [lap["is_best"] for lap in json.loads(body)] == [True, True, False]


def test_comparison_has_what_the_page_draws(storage):
    (status, _, body), (_, _, best_body) = ask(
        storage, "/api/laps/2/comparison", "/api/laps/3/comparison")
    answer = json.loads(body)
    assert status == 200
    assert (answer["lap"]["number"], answer["best"]["number"], answer["is_best"]) == (2, 3, False)
    lines = [answer["metres"], answer["gap"]] + [
        answer[name][which] for name in ("speed", "brake", "throttle") for which in ("lap", "best")]
    assert {len(line) for line in lines} == {1001}
    assert answer["metres"][-1] == pytest.approx(3000, abs=2)
    assert answer["gap"][-1] == pytest.approx(0.134, abs=0.002)
    assert [corner["tip"] and corner["tip"]["reason"] for corner in answer["corners"]] == [
        None, "you braked 10 m too early", None, None]

    best = json.loads(best_body)
    assert best["is_best"] and set(best["gap"]) == {0}
    assert not any(corner["tip"] for corner in best["corners"])


def test_unknown_lap_is_a_404(storage):
    [(status, _, body)] = ask(storage, "/api/laps/99/comparison")
    assert status == 404 and b"No lap with id 99" in body


@pytest.mark.skipif(not DASHBOARD.is_dir(), reason="dashboard not built")
def test_serves_the_page_and_its_script(storage):
    script = next((DASHBOARD / "assets").glob("*.js")).name
    page, code, laps = ask(storage, "/", f"/assets/{script}", "/api/laps")
    assert page[0] == 200 and script.encode() in page[2]
    assert code[0] == 200 and "javascript" in code[1]
    assert laps[0] == 200
