"""The two kinds of message that travel from the collector to the backend.

The same JSON text is used on the WebSocket and in recording files, so a
replayed drive looks exactly like a real one.
"""
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Session:
    """Which car and track the samples after this belong to."""
    car: str
    track: str
    layout: str = ""  # empty if the track has only one, or an old recording

    @property
    def place(self):
        return f"{self.track} ({self.layout})" if self.layout else self.track


@dataclass(frozen=True)
class Sample:
    """One snapshot of the car."""
    t: float          # seconds since the collector started
    status: str       # "off", "replay", "live" or "paused"
    lap: int          # laps completed so far
    lap_time: float   # seconds since this lap started
    position: float   # how far round the track, 0.0 to 1.0
    speed: float      # km/h
    throttle: float   # 0.0 to 1.0
    brake: float      # 0.0 to 1.0
    steer: float      # steering value exactly as the game reports it
    gear: int         # -1 reverse, 0 neutral, 1 first, ...
    in_pit: bool      # in the pit box or pit lane


KINDS = {"session": Session, "sample": Sample}


def to_json(message):
    return json.dumps({"kind": type(message).__name__.lower(), **asdict(message)})


def from_json(text):
    """Turn JSON text back into a message. Raises ValueError if it is not one."""
    try:
        fields = json.loads(text)
        return KINDS[fields.pop("kind")](**fields)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"not a telemetry message: {text[:80]!r}") from error
