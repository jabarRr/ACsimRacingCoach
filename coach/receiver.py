"""Receiver: the backend's front door. Prints samples, saves finished laps and
serves the dashboard.

    python -m coach.receiver
"""
import argparse
import mimetypes
import sqlite3
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from coach.api import create_api
from coach.laps import LapDetector
from coach.messages import Session, from_json
from coach.storage import DEFAULT_DB, Storage, format_time

PRINT_EVERY = 0.5  # seconds of driving between printed lines
DASHBOARD = Path(__file__).parent.parent / "web" / "dist"
# Some Windows PCs label .js files as plain text, and browsers then refuse them.
mimetypes.add_type("text/javascript", ".js")


class Drive:
    """One collector connection: its car and track, and its lap detector."""

    def __init__(self, storage):
        self.storage = storage
        self.session = self.session_id = self.detector = None

    def add(self, message):
        if isinstance(message, Session):
            self.end("the car or track changed")
            self.session, self.session_id = message, None
            self.detector = LapDetector(self.save, self.reject)
        elif self.detector:
            self.detector.add(message)

    def save(self, lap):
        try:
            best = self.storage.best_lap(
                self.session.car, self.session.track, self.session.layout)
            if self.session_id is None:  # so drives with no valid lap leave no row
                self.session_id = self.storage.add_session(self.session)
            self.storage.add_lap(self.session_id, lap)
        except sqlite3.Error as error:
            print(f">>> Could not save lap {lap.number}: {error}", flush=True)
            return
        new_best = best is None or lap.lap_time < best["lap_time"]
        print(f">>> Saved lap {lap.number}: {format_time(lap.lap_time)}"
              f"{'  (new best)' if new_best else ''}", flush=True)

    def reject(self, reason):
        print(f">>> Lap thrown away: {reason}", flush=True)

    def end(self, reason):
        if self.detector:
            self.detector.stop(reason)


def create_app(on_message=None, storage=None):
    app = FastAPI()
    storage = storage or Storage(":memory:")
    app.include_router(create_api(storage))

    @app.websocket("/ws/ingest")
    async def ingest(socket: WebSocket):
        await socket.accept()
        print("Collector connected", flush=True)
        drive, count, last_printed = Drive(storage), 0, None
        try:
            while True:
                try:
                    message = from_json(await socket.receive_text())
                except ValueError as error:
                    print(f"Ignored a bad message: {error}", flush=True)
                    continue
                if on_message:
                    on_message(message)
                drive.add(message)
                if isinstance(message, Session):
                    print(f"Car: {message.car}   Track: {message.place}", flush=True)
                    continue
                count += 1
                if last_printed is None or abs(message.t - last_printed) >= PRINT_EVERY:
                    last_printed = message.t
                    print(describe(message), flush=True)
        except WebSocketDisconnect:
            drive.end("the collector disconnected")
            print(f"Collector disconnected after {count} samples", flush=True)

    if DASHBOARD.is_dir():  # last, so it never hides the addresses above
        app.mount("/", StaticFiles(directory=DASHBOARD, html=True))
    return app


def describe(s):
    return (f"{s.status:<6} lap {s.lap}  {s.lap_time:6.2f} s  track {s.position:6.1%}  "
            f"{s.speed:5.0f} km/h  gear {s.gear}  throttle {s.throttle:4.0%}  "
            f"brake {s.brake:4.0%}{'  PIT' if s.in_pit else ''}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=DEFAULT_DB, help="database file")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    print(f"Dashboard: http://127.0.0.1:{args.port}", flush=True)
    uvicorn.run(create_app(storage=Storage(args.db)), host="127.0.0.1", port=args.port,
                log_level="warning")
