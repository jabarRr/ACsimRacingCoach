"""Lap alignment: puts two laps on the same track positions and finds the gap.

The idea is drawn in docs/diagrams/04-lap-alignment.excalidraw.

    python -m coach.align        compares your newest lap with your best
    python -m coach.align 5      compares the lap with id 5 with your best
"""
import argparse
import sys
from dataclasses import dataclass

import numpy as np

from coach.storage import Storage, format_time

POINTS = np.linspace(0, 1, 1001)  # every 0.1% of the track, both ends included
CHANNELS = ("speed", "throttle", "brake", "steer")


@dataclass(frozen=True)
class AlignedLap:
    """A lap's values at each of POINTS."""
    time: np.ndarray  # seconds since the line
    speed: np.ndarray
    throttle: np.ndarray
    brake: np.ndarray
    steer: np.ndarray


def first_visits(samples):
    """Keep only samples that reach new ground.

    After a spin the car can cover the same ground twice. This gives each place
    one time: when it was first reached.
    """
    kept, furthest = [], 0.0
    for sample in samples:
        if sample["position"] > furthest:
            furthest = sample["position"]
            kept.append(sample)
    return kept


def resample(samples, lap_time):
    """Estimate a lap's values at POINTS from the samples either side of each."""
    samples = first_visits(samples)

    def column(name):
        return np.array([s[name] for s in samples])

    position = column("position")

    # We know the exact time at both ends, even though no sample landed there.
    time = np.interp(POINTS, np.concatenate(([0.0], position, [1.0])),
                     np.concatenate(([0.0], column("lap_time"), [lap_time])))
    return AlignedLap(time, *(np.interp(POINTS, position, column(name)) for name in CHANNELS))


def time_gap(best, new):
    """Seconds the new lap is behind the best at each of POINTS (minus: ahead)."""
    return new.time - best.time


def load(storage, lap):
    return resample(storage.samples(lap["id"]), lap["lap_time"])


def print_comparison(best, new, sections=10):
    gap = time_gap(best, new)
    print("track        best      new      gap   in this section")
    edges = np.linspace(0, len(POINTS) - 1, sections + 1).astype(int)
    for start, end in zip(edges, edges[1:]):
        change = gap[end] - gap[start]
        verdict = "same" if abs(change) < 0.01 else "lost" if change > 0 else "gained"
        amount = "" if verdict == "same" else f" {abs(change):.2f} s"
        print(f"{POINTS[start]:4.0%}-{POINTS[end]:4.0%} {best.time[end]:7.2f}  {new.time[end]:7.2f}  "
              f"{round(gap[end], 2) + 0.0:+7.2f}   {verdict}{amount}")


def choose_laps(storage, description):
    """Read the lap id from the command line. Return (best, new), or stop."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("lap_id", type=int, nargs="?", help="see: python -m coach.storage")
    args = parser.parse_args()
    laps = {lap["id"]: lap for lap in storage.laps()}
    if not laps:
        sys.exit("No laps saved yet")
    new = laps.get(args.lap_id or max(laps))
    if new is None:
        sys.exit(f"No lap with id {args.lap_id}")
    best = storage.best_lap(new["car"], new["track"], new["layout"])
    print(f"{new['car']} at {new['track']} {new['layout']}")
    print(f"Best: id {best['id']}  {format_time(best['lap_time'])}")
    print(f"New:  id {new['id']}  {format_time(new['lap_time'])}\n")
    if best["id"] == new["id"]:
        sys.exit("This is your best lap. Give the id of another lap to compare with it.")
    return best, new


def main():
    storage = Storage()
    best, new = choose_laps(storage, __doc__.splitlines()[0])
    print_comparison(load(storage, best), load(storage, new))
    storage.close()


if __name__ == "__main__":
    main()
