"""Lap detector: turns the endless stream of samples into complete laps.

It is a state machine, drawn in docs/diagrams/02-lap-detection.excalidraw.
WAITING and RECORDING are the two states it rests in. CHECKING happens in an
instant, as the car crosses the line.
"""
from dataclasses import dataclass, replace

from coach.messages import Sample

WAITING, RECORDING = "waiting", "recording"

MAX_SILENCE = 0.25   # seconds between samples before we call it missing data
MAX_JUMP = 0.05      # moving further than this in one step means a teleport
MAX_HOLE = 0.02      # largest stretch of track a valid lap may have no samples for


@dataclass(frozen=True)
class Lap:
    number: int
    lap_time: float
    samples: list[Sample]  # lap_time in each is measured from the line


class LapDetector:
    def __init__(self, on_lap, on_reject=lambda reason: None):
        self.on_lap = on_lap
        self.on_reject = on_reject
        self.state = WAITING
        self.samples = []
        self.started = 0.0    # when the car crossed the line to start this lap
        self.number = 0       # how many times the car has crossed the line
        self.previous = None  # the last usable sample

    @property
    def lap_time(self):
        """Seconds since the line on the current lap, or None while WAITING."""
        return self.previous.t - self.started if self.state == RECORDING else None

    def add(self, sample):
        before, self.previous = self.previous, sample

        problem = self.find_problem(before, sample)
        if problem:
            self.stop(problem)
            if sample.status != "live" or sample.in_pit:
                self.previous = None
            return

        if before and sample.position - before.position < -0.5:  # 100% to 0%
            self.cross_line(before, sample)
        if self.state == RECORDING:
            self.samples.append(replace(sample, lap_time=sample.t - self.started))

    def find_problem(self, before, sample):
        """Why the current lap cannot be used, or None if all is well."""
        if sample.status != "live":
            return f"the game is {sample.status}"
        if sample.in_pit:
            return "the car is in the pits"
        if before is None:
            return None
        if sample.t <= before.t or sample.lap < before.lap:
            return "the session restarted"
        if sample.t - before.t > MAX_SILENCE:
            return "some data is missing"
        moved = sample.position - before.position
        if moved > 0.5:
            return "the car crossed the line backwards"
        if moved < -0.5:
            moved += 1  # crossed the line forwards
        if abs(moved) > MAX_JUMP:
            return "the car jumped to another place"
        return None

    def cross_line(self, before, sample):
        # The line falls between two samples, so work out when it was reached.
        share = (1 - before.position) / (sample.position + 1 - before.position)
        crossed = before.t + share * (sample.t - before.t)
        if self.state == RECORDING:
            self.check(crossed)
        self.state = RECORDING
        self.samples = []
        self.started = crossed
        self.number += 1

    def check(self, finished):
        """CHECKING: only a full lap with no holes counts."""
        positions = [0.0, *sorted(s.position for s in self.samples), 1.0]
        if max(b - a for a, b in zip(positions, positions[1:])) > MAX_HOLE:
            self.on_reject("part of the lap has no data")
        else:
            self.on_lap(Lap(self.number, finished - self.started, self.samples))

    def stop(self, reason):
        """Throw away the lap in progress and wait for the line."""
        if self.state == RECORDING:
            self.on_reject(reason)
        self.state = WAITING
        self.samples = []
