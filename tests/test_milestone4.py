import pytest

from coach.fake_drive import CORNERS, TRACK_LENGTH, drive
from coach.receiver import Drive
from coach.storage import Storage
from coach.tips import make_tips, track_length

LENGTH = 3000


def one_corner(brake_at=1400, slowest=100, throttle_at=1520, steer=0.3, speeding_up=0.5):
    """A lap at 200 km/h with one corner at 1500 m. Returns (samples, lap time)."""
    samples, time = [], 0.0
    braking_ends = brake_at + (200 - slowest) * 0.8
    for metre in range(LENGTH + 1):
        if metre < brake_at:
            speed, brake, throttle = 200, 0, 1
        elif metre < braking_ends:
            speed, brake, throttle = 200 - (metre - brake_at) / 0.8, 1, 0
        elif metre < throttle_at:
            speed, brake, throttle = slowest, 0, 0.2
        else:
            speed = min(200, slowest + (metre - throttle_at) * speeding_up)
            brake, throttle = 0, 1
        samples.append(dict(position=metre / LENGTH, lap_time=time, speed=speed, brake=brake,
                            throttle=throttle, steer=steer if 1450 < metre < 1550 else 0.0))
        time += 3.6 / speed
    return samples, samples[-1]["lap_time"]


def tips_for(best=None, **new):
    return make_tips(*one_corner(**(best or {})), *one_corner(**new))


def test_braking_early():
    _, [tip] = tips_for(brake_at=1390)
    assert tip.cause == "braking"
    assert "braked 10 m too early" in tip.text


def test_slower_beats_late_throttle_because_it_comes_first():
    _, [tip] = tips_for(slowest=92, throttle_at=1530)
    assert tip.cause == "speed"
    assert "8 km/h slower" in tip.text


def test_late_throttle_when_the_rest_is_close():
    _, [tip] = tips_for(brake_at=1398, slowest=99, throttle_at=1532)
    assert tip.cause == "throttle"
    assert "12 m later" in tip.text


def test_says_so_when_no_rule_matches():
    _, [tip] = tips_for(speeding_up=0.3)
    assert tip.cause == "unclear"
    assert "isn't clear" in tip.text


def test_no_tip_for_a_tiny_loss():
    fast_corner = dict(slowest=170)
    corners, tips = tips_for(best=fast_corner, slowest=170, brake_at=1394)
    assert len(corners) == 1 and tips == []


def test_no_tip_for_being_faster():
    assert tips_for(brake_at=1410)[1] == []


def test_braking_in_a_straight_line_is_not_a_corner():
    # A little steering elsewhere, so there is something to compare with.
    samples, time = one_corner(steer=0.0)
    for sample in samples[100:200]:
        sample["steer"] = 0.3
    assert make_tips(samples, time, *one_corner(brake_at=1390))[0] == []


def test_no_steering_at_all_finds_no_corners():
    assert tips_for(best=dict(steer=0.0))[0] == []


def test_track_length():
    assert track_length(one_corner()[0]) == pytest.approx(LENGTH, rel=0.001)


@pytest.fixture(scope="module")
def made_up():
    storage = Storage(":memory:")
    session = Drive(storage)
    for message in drive(laps=4):
        session.add(message)
    laps = [(storage.samples(lap["id"]), lap["lap_time"]) for lap in storage.laps()]
    storage.close()
    return laps


def test_finds_every_corner_of_the_made_up_track(made_up):
    corners, _ = make_tips(*made_up[2], *made_up[1])
    assert len(corners) == len(CORNERS)
    for corner, (middle, _, _) in zip(corners, CORNERS):
        assert abs(corner.slowest * TRACK_LENGTH - middle) <= 35


def test_explains_the_deliberate_mistake(made_up):
    _, tips = make_tips(*made_up[2], *made_up[1])
    assert [tip.text for tip in tips] == ["Corner 2: you braked 10 m too early and lost 0.13 s"]
