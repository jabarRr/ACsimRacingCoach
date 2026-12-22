"""API: the questions the dashboard can ask the backend.

    GET /api/laps                    every saved lap
    GET /api/laps/5/comparison       lap 5 against the best lap there

The steps are drawn in docs/diagrams/06-dashboard.excalidraw.
"""
from dataclasses import asdict

import numpy as np
from fastapi import APIRouter, HTTPException

from coach.align import POINTS, resample, time_gap
from coach.tips import review_lap, track_length


def create_api(storage):
    api = APIRouter(prefix="/api")

    # These are "async" so they run on the thread that opened the database.
    @api.get("/laps")
    async def laps():
        return list_laps(storage)

    @api.get("/laps/{lap_id}/comparison")
    async def comparison(lap_id: int):
        lap = next((row for row in storage.laps() if row["id"] == lap_id), None)
        if lap is None:
            raise HTTPException(404, f"No lap with id {lap_id}")
        return compare(storage, lap)

    return api


def list_laps(storage):
    rows = storage.laps()
    best = {}
    for row in rows:
        place = (row["car"], row["track"], row["layout"])
        if place not in best or row["lap_time"] < best[place]["lap_time"]:
            best[place] = row
    best_ids = {row["id"] for row in best.values()}
    return [{**{name: row[name] for name in ("id", "session_id", "car", "track", "layout",
                                             "started_at", "lap_number", "lap_time")},
             "is_best": row["id"] in best_ids} for row in rows]


def compare(storage, lap):
    best = storage.best_lap(lap["car"], lap["track"], lap["layout"])
    lap_samples, best_samples = storage.samples(lap["id"]), storage.samples(best["id"])
    ours, theirs = (resample(lap_samples, lap["lap_time"]),
                    resample(best_samples, best["lap_time"]))
    length = track_length(best_samples)

    def numbers(values, digits=3):
        return np.round(values, digits).tolist()

    def summary(row):
        return {"id": row["id"], "number": row["lap_number"], "time": row["lap_time"]}

    corners = []
    for report in review_lap(best_samples, best["lap_time"], lap_samples, lap["lap_time"]):
        places = {name: getattr(report.corner, name) * length
                  for name in ("start", "slowest", "faster", "end")}
        corners.append({"number": report.corner.number, **places, "lost": report.lost,
                        "lap": asdict(report.new), "best": asdict(report.best),
                        "tip": asdict(report.tip) if report.tip else None})
    return {
        "lap": summary(lap), "best": summary(best), "is_best": lap["id"] == best["id"],
        "metres": numbers(POINTS * length, 1),
        "gap": numbers(time_gap(theirs, ours)),
        **{name: {"lap": numbers(getattr(ours, name)), "best": numbers(getattr(theirs, name))}
           for name in ("speed", "brake", "throttle")},
        "corners": corners,
    }
