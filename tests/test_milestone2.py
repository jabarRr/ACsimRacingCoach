import sqlite3
from dataclasses import replace

import pytest

from coach.fake_drive import drive
from coach.laps import RECORDING, WAITING, Lap, LapDetector
from coach.messages import Sample, Session
from coach.receiver import Drive
from coach.storage import Storage, format_time

SAMPLES = [m for m in drive() if isinstance(m, Sample)]


def detect(samples):
    laps, rejected = [], []
    detector = LapDetector(laps.append, rejected.append)
    for sample in samples:
        detector.add(sample)
    return laps, rejected, detector


def middle_of(lap):
    return next(i for i, s in enumerate(SAMPLES) if s.lap == lap and s.position > 0.5)


def test_made_up_drive_gives_two_laps():
    laps, rejected, detector = detect(SAMPLES)
    assert [lap.number for lap in laps] == [1, 2]
    assert [lap.lap_time for lap in laps] == pytest.approx([69.48, 67.37], abs=0.02)
    assert rejected == []
    assert detector.state == RECORDING  # lap 3 never crosses the line
    detector.stop("the end")
    assert rejected == ["the end"]


def test_lap_times_start_at_the_line_and_keep_rising():
    lap = detect(SAMPLES)[0][0]
    times = [s.lap_time for s in lap.samples]
    assert 0 <= times[0] < 1 / 60 + 0.001
    assert times == sorted(set(times))
    assert lap.lap_time - 1 / 60 - 0.001 < times[-1] <= lap.lap_time


@pytest.mark.parametrize("change, reason", [
    ({"in_pit": True}, "pits"),
    ({"status": "paused"}, "paused"),
    ({"position": 0.1}, "jumped"),
    ({"lap": 0}, "restarted"),
])
def test_one_bad_sample_spoils_only_that_lap(change, reason):
    samples = list(SAMPLES)
    i = middle_of(1)
    samples[i] = replace(samples[i], **change)
    laps, rejected, _ = detect(samples)
    assert [lap.number for lap in laps] == [2]
    assert len(rejected) == 1 and reason in rejected[0]


def test_missing_data_spoils_the_lap():
    i = middle_of(1)
    laps, rejected, _ = detect(SAMPLES[:i] + SAMPLES[i + 30:])
    assert [lap.number for lap in laps] == [2]
    assert rejected == ["some data is missing"]


def test_a_few_lost_samples_are_fine():
    i = middle_of(1)
    laps, rejected, _ = detect(SAMPLES[:i] + SAMPLES[i + 5:])
    assert len(laps) == 2 and rejected == []


def test_pits_send_it_back_to_waiting():
    i = middle_of(1)
    _, _, detector = detect(SAMPLES[:i] + [replace(SAMPLES[i], in_pit=True)])
    assert detector.state == WAITING


def test_starting_halfway_round_waits_for_the_line():
    laps, rejected, _ = detect(SAMPLES[middle_of(1):])
    assert len(laps) == 1 and rejected == []


def test_spinning_back_over_the_line_is_not_a_lap():
    def at(tick, position):
        return replace(SAMPLES[-1], t=tick / 60, lap=1, position=position)

    laps, rejected, detector = detect([at(0, 0.999), at(1, 0.001), at(2, 0.999), at(3, 0.001)])
    assert laps == []
    assert rejected == ["the car crossed the line backwards"]
    assert detector.state == RECORDING


def test_a_hole_in_the_track_fails_the_check():
    # A 4% skip is too small to be a teleport but too big for a valid lap.
    skipped = [replace(s, position=s.position + 0.04) if 0.5 < s.position < 0.9 and s.lap == 1
               else s for s in SAMPLES]
    laps, rejected, _ = detect(skipped)
    assert [lap.number for lap in laps] == [2]
    assert rejected == ["part of the lap has no data"]


# Storage

def test_laps_survive_closing_the_database(tmp_path):
    path = tmp_path / "coach.db"
    lap = detect(SAMPLES)[0][0]
    storage = Storage(path)
    lap_id = storage.add_lap(storage.add_session(Session("car", "track")), lap)
    storage.close()

    storage = Storage(path)
    [saved] = storage.laps()
    rows = storage.samples(lap_id)
    storage.close()
    assert (saved["car"], saved["track"], saved["lap_number"]) == ("car", "track", 1)
    assert saved["lap_time"] == lap.lap_time
    assert saved["sample_count"] == len(lap.samples)
    for name in ("lap_time", "position", "speed", "throttle", "brake", "steer", "gear"):
        assert [row[name] for row in rows] == [getattr(s, name) for s in lap.samples]


def test_best_lap_is_per_car_and_track():
    storage = Storage(":memory:")
    for car, track, time in [("a", "x", 70), ("a", "x", 68), ("b", "x", 60), ("a", "y", 50)]:
        storage.add_lap(storage.add_session(Session(car, track)), Lap(1, time, []))
    assert storage.best_lap("a", "x")["lap_time"] == 68
    assert storage.best_lap("c", "x") is None


def test_layouts_are_kept_apart():
    storage = Storage(":memory:")
    for layout, time in [("club", 55), ("full", 95)]:
        storage.add_lap(storage.add_session(Session("a", "x", layout)), Lap(1, time, []))
    assert storage.best_lap("a", "x", "full")["lap_time"] == 95
    assert storage.best_lap("a", "x") is None


def test_old_database_gains_the_layout_column(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE sessions (id INTEGER PRIMARY KEY, car TEXT NOT NULL,
                               track TEXT NOT NULL, started_at TEXT NOT NULL);
        INSERT INTO sessions VALUES (1, 'a', 'x', 'then');""")
    old.close()
    for _ in range(2):  # opening it again must be harmless
        storage = Storage(path)
        storage.add_lap(1, Lap(1, 60, []))
        assert storage.best_lap("a", "x")["lap_time"] == 60
        storage.close()


def test_a_failed_save_leaves_nothing_behind():
    storage = Storage(":memory:")
    session_id = storage.add_session(Session("car", "track"))
    same_moment_twice = [SAMPLES[0], SAMPLES[0]]
    with pytest.raises(sqlite3.IntegrityError):
        storage.add_lap(session_id, Lap(1, 70, same_moment_twice))
    assert storage.laps() == []


def test_drive_saves_laps_and_skips_empty_sessions(capsys):
    storage = Storage(":memory:")
    empty = Drive(storage)
    empty.add(Session("car", "track"))
    empty.end("done")
    assert storage.db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0

    full = Drive(storage)
    for message in drive():
        full.add(message)
    full.end("the collector disconnected")
    assert [lap["lap_number"] for lap in storage.laps()] == [1, 2]
    assert storage.db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
    printed = capsys.readouterr().out
    assert printed.count("new best") == 2
    assert "Lap thrown away: the collector disconnected" in printed


def test_format_time():
    assert format_time(69.4804) == "1:09.480"
    assert format_time(59.9996) == "1:00.000"
