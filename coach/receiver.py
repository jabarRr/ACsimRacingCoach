"""Receiver: the backend's front door. For now it only prints what arrives.

    python -m coach.receiver
"""
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from coach.messages import Session, from_json

PRINT_EVERY = 0.5  # seconds of driving between printed lines


def create_app(on_message=None):
    app = FastAPI()

    @app.websocket("/ws/ingest")
    async def ingest(socket: WebSocket):
        await socket.accept()
        print("Collector connected", flush=True)
        count, last_printed = 0, None
        try:
            while True:
                try:
                    message = from_json(await socket.receive_text())
                except ValueError as error:
                    print(f"Ignored a bad message: {error}", flush=True)
                    continue
                if on_message:
                    on_message(message)
                if isinstance(message, Session):
                    print(f"Car: {message.car}   Track: {message.track}", flush=True)
                    continue
                count += 1
                if last_printed is None or abs(message.t - last_printed) >= PRINT_EVERY:
                    last_printed = message.t
                    print(describe(message), flush=True)
        except WebSocketDisconnect:
            print(f"Collector disconnected after {count} samples", flush=True)

    return app


def describe(s):
    return (f"{s.status:<6} lap {s.lap}  {s.lap_time:6.2f} s  track {s.position:6.1%}  "
            f"{s.speed:5.0f} km/h  gear {s.gear}  throttle {s.throttle:4.0%}  "
            f"brake {s.brake:4.0%}{'  PIT' if s.in_pit else ''}")


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=8000, log_level="warning")
