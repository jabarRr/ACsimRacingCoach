"""Corners and tips: finds where the corners are and why time was lost there.

The steps are drawn in docs/diagrams/05-corners-and-tips.excalidraw.

    python -m coach.tips         tips for your newest lap
    python -m coach.tips 5       tips for the lap with id 5
"""
from dataclasses import dataclass

import numpy as np

from coach.align import POINTS, choose_laps, first_visits, resample, time_gap
from coach.storage import Storage

# Finding corners
DIP = 10            # km/h the speed must fall, then rise, to count as a dip
STEERING = 0.10     # share of the lap's biggest steering that counts as turning
NEAR = 50           # metres either side of the slowest point to look for steering
MARGIN = 100        # metres before the best lap slows down to start watching

# Measuring them
BRAKE_ON = 0.1      # pedal positions, 0 to 1
THROTTLE_ON = 0.5

# Choosing a tip
MIN_LOSS = 0.05     # seconds
EARLY_BRAKING = 5   # metres
SLOWER = 3          # km/h
LATE_THROTTLE = 5   # metres


@dataclass(frozen=True)
class Corner:
    """Places on the track, each from 0 to 1. All come from the best lap."""
    number: int
    start: float    # where we start watching, a little before the braking
    slowing: float  # where the best lap starts to slow down
    slowest: float
    faster: float   # where it has clearly sped up again
    end: float      # where the next corner starts, or the finish line


@dataclass(frozen=True)
class Measured:
    """What one lap did in one corner. None: it never happened."""
    braking: float | None   # metres from the start line
    slowest: float          # km/h
    throttle: float | None  # metres from the start line


@dataclass(frozen=True)
class Tip:
    corner: int
    lost: float   # seconds
    cause: str    # "braking", "speed", "throttle" or "unclear"
    reason: str   # the cause in words

    @property
    def text(self):
        if self.cause == "unclear":
            return f"Corner {self.corner}: you lost {self.lost:.2f} s, but {self.reason}"
        return f"Corner {self.corner}: {self.reason} and lost {self.lost:.2f} s"


@dataclass(frozen=True)
class CornerReport:
    corner: Corner
    lost: float       # seconds, minus if the new lap was faster here
    new: Measured
    best: Measured
    tip: Tip | None


def track_length(samples):
    """Metres round the track: speed x time, added up over the whole lap."""
    time = np.array([s["lap_time"] for s in samples])
    speed = np.array([s["speed"] for s in samples]) / 3.6
    position = np.array([s["position"] for s in samples])
    driven = np.sum(np.diff(time) * (speed[:-1] + speed[1:]) / 2)
    return driven / (position[-1] - position[0])


def find_dips(speed):
    """Yield (start, slowest, end) indexes wherever speed falls and rises by DIP."""
    top = low = 0
    falling = False
    for i, value in enumerate(speed):
        if not falling:
            if value >= speed[top]:
                top = i
            elif value <= speed[top] - DIP:
                falling, low = True, i
        elif value < speed[low]:
            low = i
        elif value >= speed[low] + DIP:
            yield top, low, i
            falling, top = False, i


def find_corners(best, length):
    """A corner is a speed dip where the car is also steering."""
    steering = np.abs(best.steer)
    dips = []
    for top, low, end in find_dips(best.speed):
        near = np.abs(POINTS - POINTS[low]) * length <= NEAR
        if steering[near].max() > STEERING * steering.max():
            dips.append((POINTS[top], POINTS[low], POINTS[end]))

    starts = []
    for i, (slowing, _, _) in enumerate(dips):
        # Never reach back more than halfway to the corner before.
        room = slowing - (dips[i - 1][2] if i else 0)
        starts.append(slowing - min(MARGIN / length, room / 2))
    # A slow exit costs time all along the next straight, so each corner lasts
    # until the next one starts.
    return [Corner(i + 1, starts[i], *dip, end)
            for i, (dip, end) in enumerate(zip(dips, starts[1:] + [1.0]))]


def measure(samples, corner, length):
    """Measure one corner using a lap's real samples, not the estimated points."""
    inside = [s for s in samples if corner.slowing <= s["position"] <= corner.faster]
    slowest = min(inside, key=lambda s: s["speed"])
    braking = next((s["position"] * length for s in samples
                    if corner.start <= s["position"] <= slowest["position"]
                    and s["brake"] > BRAKE_ON), None)
    throttle = next((s["position"] * length for s in samples
                     if slowest["position"] <= s["position"] <= corner.end
                     and s["throttle"] > THROTTLE_ON), None)
    return Measured(braking, slowest["speed"], throttle)


def choose_cause(best, new):
    """The rules, in the order things happen in a corner. The first match wins."""
    if best.braking is not None and new.braking is not None:
        early = best.braking - new.braking
        if early >= EARLY_BRAKING:
            return "braking", f"you braked {early:.0f} m too early"
    slower = best.slowest - new.slowest
    if slower >= SLOWER:
        return "speed", f"you were {slower:.0f} km/h slower at the slowest point"
    if best.throttle is not None and new.throttle is not None:
        late = new.throttle - best.throttle
        if late >= LATE_THROTTLE:
            return "throttle", f"you got back on the throttle {late:.0f} m later"
    return "unclear", "the cause isn't clear"


def review_lap(best_samples, best_time, new_samples, new_time):
    """Compare two laps corner by corner. Returns one CornerReport for each."""
    best = resample(best_samples, best_time)
    gap = time_gap(best, resample(new_samples, new_time))
    length = track_length(best_samples)
    best_samples, new_samples = first_visits(best_samples), first_visits(new_samples)

    reports = []
    for corner in find_corners(best, length):
        lost = float(np.interp(corner.end, POINTS, gap) - np.interp(corner.start, POINTS, gap))
        ours, theirs = (measure(new_samples, corner, length),
                        measure(best_samples, corner, length))
        tip = None
        if lost >= MIN_LOSS:
            cause, reason = choose_cause(theirs, ours)
            tip = Tip(corner.number, lost, cause, reason)
        reports.append(CornerReport(corner, lost, ours, theirs, tip))
    return reports


def make_tips(best_samples, best_time, new_samples, new_time):
    """Return (corners, tips), with the most costly tip first."""
    reports = review_lap(best_samples, best_time, new_samples, new_time)
    tips = [report.tip for report in reports if report.tip]
    return [report.corner for report in reports], sorted(tips, key=lambda tip: -tip.lost)


def main():
    storage = Storage()
    best, new = choose_laps(storage, __doc__.splitlines()[0])
    corners, tips = make_tips(storage.samples(best["id"]), best["lap_time"],
                              storage.samples(new["id"]), new["lap_time"])
    print("Corners found at: " + ", ".join(f"{c.slowest:.0%}" for c in corners))
    for tip in tips:
        print(f"- {tip.text}")
    if not tips:
        print("No corner cost you enough time for a tip.")
    elsewhere = new["lap_time"] - best["lap_time"] - sum(tip.lost for tip in tips)
    if elsewhere >= MIN_LOSS:
        print(f"Another {elsewhere:.2f} s went elsewhere, such as before the first corner.")
    storage.close()


if __name__ == "__main__":
    main()
