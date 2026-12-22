import numpy as np
import pytest

from coach.align import POINTS, load, print_comparison, resample, time_gap
from coach.fake_drive import drive
from coach.receiver import Drive
from coach.storage import Storage


def lap(points, lap_time):
    """A tiny lap from (position, time) pairs."""
    return resample([dict(position=p, lap_time=t, speed=100 * p, throttle=1, brake=0, steer=0)
                     for p, t in points], lap_time)


def at(values, position):
    return values[round(position * 1000)]


def test_estimates_between_samples():
    aligned = lap([(0.29, 12.0), (0.31, 13.0)], 40.0)
    assert at(aligned.time, 0.30) == pytest.approx(12.5)
    assert at(aligned.speed, 0.30) == pytest.approx(30)


def test_worked_example_from_the_diagram():
    best = lap([(0.25, 10), (0.5, 22), (0.75, 31)], 40)
    new = lap([(0.25, 10), (0.499, 22.95), (0.501, 23.05), (0.75, 32)], 41)
    gap = time_gap(best, new)
    assert [at(gap, p) for p in (0, 0.25, 0.5, 0.75, 1)] == pytest.approx([0, 0, 1, 1, 1])


def test_faster_lap_has_a_negative_gap():
    assert time_gap(lap([(0.5, 20)], 40), lap([(0.5, 19)], 38))[-1] == pytest.approx(-2)


def test_spin_counts_as_time_lost_where_it_happened():
    clean = lap([(0.25, 10), (0.5, 20), (0.75, 30)], 40)
    # Reaches 50%, slides back to 49%, and gets going again 5 seconds later.
    spun = lap([(0.25, 10), (0.5, 20), (0.49, 22), (0.5, 25), (0.501, 25.04), (0.75, 35)], 45)
    gap = time_gap(clean, spun)
    assert np.all(np.diff(spun.time) > 0)
    assert at(gap, 0.5) == pytest.approx(0)
    assert at(gap, 0.501) == pytest.approx(5, abs=0.01)
    assert at(gap, 1) == pytest.approx(5)


@pytest.fixture(scope="module")
def stored():
    storage = Storage(":memory:")
    session = Drive(storage)
    for message in drive(laps=4):
        session.add(message)
    yield storage, storage.laps()
    storage.close()


def test_finds_the_deliberate_mistake(stored):
    storage, laps = stored
    assert [row["lap_number"] for row in laps] == [1, 2, 3]
    _, mistake, clean = laps
    assert storage.best_lap("fake_car", "fake_track")["id"] == clean["id"]
    gap = time_gap(load(storage, clean), load(storage, mistake))
    assert gap[-1] == pytest.approx(mistake["lap_time"] - clean["lap_time"])
    # Lap 2 brakes early for the corner at 1300 m, which is 43% round.
    before, after = at(gap, 0.35), at(gap, 0.46)
    assert abs(before) < 0.01
    assert after - before > 0.05
    assert gap[-1] == pytest.approx(after, abs=0.02)


def test_lap_compared_with_itself_has_no_gap(stored):
    storage, laps = stored
    aligned = load(storage, laps[0])
    assert np.all(time_gap(aligned, aligned) == 0)
    assert len(aligned.speed) == len(POINTS)


def test_printed_comparison_names_the_section(stored, capsys):
    storage, laps = stored
    print_comparison(load(storage, laps[2]), load(storage, laps[1]))
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 11
    assert "lost" in next(line for line in lines if line.startswith(" 40%"))
