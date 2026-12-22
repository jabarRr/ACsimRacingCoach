"""Live mode: what the car is doing now, and the gap to your best lap so far.

The steps are drawn in docs/diagrams/07-live-mode.excalidraw.
"""
import asyncio

import numpy as np
from fastapi import WebSocket, WebSocketDisconnect

from coach.align import POINTS

SEND_EVERY = 1 / 15  # seconds


class Live:
    """Keeps only the newest values. Older ones are simply replaced."""

    def __init__(self):
        self.version = 0      # goes up on every change, so senders know to send
        self.laps_saved = 0   # the page reloads its lap list when this changes
        self.last_lap = None
        self.disconnect()

    def disconnect(self):
        self.session = self.sample = self.lap_time = self.best_times = None
        self.version += 1

    def start(self, session, best_times):
        """best_times: when the best lap reached each of POINTS, or None."""
        self.disconnect()
        self.session, self.best_times = session, best_times

    def update(self, sample, lap_time):
        """lap_time: seconds since the line, or None if no lap is being recorded."""
        self.sample, self.lap_time = sample, lap_time
        self.version += 1

    def saved(self, lap, best_times=None):
        """A lap was saved. best_times is given if it is the new best."""
        self.laps_saved += 1
        self.last_lap = {"number": lap.number, "time": lap.lap_time,
                         "new_best": best_times is not None}
        if best_times is not None:
            self.best_times = best_times
        self.version += 1

    def gap(self):
        """Seconds behind the best lap at this place (minus: ahead), or None."""
        if self.lap_time is None or self.best_times is None:
            return None
        return self.lap_time - float(np.interp(self.sample.position, POINTS, self.best_times))

    def snapshot(self):
        """The message for the page."""
        message = {"connected": self.session is not None, "laps_saved": self.laps_saved,
                   "last_lap": self.last_lap, "has_best": self.best_times is not None,
                   "car": None}
        if self.sample:
            s = self.sample
            message["car"] = {"status": s.status, "in_pit": s.in_pit, "position": s.position,
                              "speed": s.speed, "gear": s.gear, "throttle": s.throttle,
                              "brake": s.brake, "lap_time": self.lap_time, "gap": self.gap()}
        return message


async def send_live(socket: WebSocket, live: Live):
    """Push the newest values to one page until it closes."""
    await socket.accept()
    sent = None
    # The page never sends anything, so the only thing to receive is "closed".
    closed = asyncio.create_task(socket.receive())
    try:
        while not closed.done():
            if live.version != sent:
                sent = live.version
                await socket.send_json(live.snapshot())
            await asyncio.wait({closed}, timeout=SEND_EVERY)
    except (WebSocketDisconnect, RuntimeError):
        pass  # it closed while we were sending
    finally:
        closed.cancel()
        await asyncio.gather(closed, return_exceptions=True)
