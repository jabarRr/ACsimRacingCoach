"""Makes up a drive so we can work without the game: leave the pits, then drive.

    python -m coach.fake_drive recordings/fake.jsonl

The file ends just before lap 4 finishes, so laps 1 to 3 get saved.
Lap 2 brakes 12 m early for corner 2. Later milestones should find that mistake.
"""
import math
import sys
from pathlib import Path

from coach.messages import Sample, Session, to_json
from coach.sources import RATE

TRACK_LENGTH = 3000  # metres
# (metres from the start line, slowest speed in km/h, steering direction)
CORNERS = [(600, 90, 1), (1300, 130, -1), (2000, 70, 1), (2600, 110, -1)]
CORNER_HALF = 30      # metres either side of a corner's middle at its slowest speed
TOP_SPEED = 250 / 3.6
BRAKING = 11.0        # metres per second, per second
EARLY = {(2, 1): 12}  # (lap, corner index): metres braked too early


def speed_limit(metres, lap):
    """Fastest speed here that still lets the car slow for the next corners."""
    limit = TOP_SPEED
    for index, (middle, slowest, _) in enumerate(CORNERS):
        start = middle - CORNER_HALF - EARLY.get((lap, index), 0)
        for offset in (0, TRACK_LENGTH):  # look past the finish line too
            if metres > middle + CORNER_HALF and offset == 0:
                continue
            to_corner = max(0, start + offset - metres)
            limit = min(limit, math.sqrt((slowest / 3.6) ** 2 + 2 * BRAKING * to_corner))
    return limit


def steering(metres):
    for middle, _, direction in CORNERS:
        distance = abs(metres - middle)
        if distance < 60:
            return direction * 0.4 * math.cos(math.pi / 2 * distance / 60)
    return 0.0


def drive(laps=3):
    yield Session("fake_car", "fake_track")
    step = 1 / RATE
    metres, speed, lap, lap_start, tick = TRACK_LENGTH * 0.95, 15.0, 0, 0.0, 0
    while lap <= laps:
        t = tick * step
        in_pit = lap == 0 and metres < TRACK_LENGTH * 0.98
        limit = 60 / 3.6 if in_pit else speed_limit(metres, lap)
        target = min(limit, speed + 8 * (1 - speed / (TOP_SPEED * 1.1)) * step)
        change = (target - speed) / step
        speed = target
        yield Sample(
            t=round(t, 4), status="live", lap=lap, lap_time=round(t - lap_start, 3),
            position=metres / TRACK_LENGTH, speed=speed * 3.6,
            throttle=1.0 if change > 0.1 else 0.0 if change < -0.1 else 0.4,
            brake=min(1.0, max(0.0, -change / BRAKING)),
            steer=steering(metres), gear=min(6, 1 + int(speed * 3.6 / 45)), in_pit=in_pit)
        metres += speed * step
        tick += 1
        if metres >= TRACK_LENGTH:
            metres -= TRACK_LENGTH
            lap += 1
            lap_start = tick * step


def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "recordings/fake.jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as file:
            for message in drive(laps=4):
                file.write(to_json(message) + "\n")
    except FileExistsError:
        sys.exit(f"{path} already exists, pick a new name")
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
