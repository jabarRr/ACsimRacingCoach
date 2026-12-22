"""Storage: keeps finished laps in one SQLite file.

The tables are drawn in docs/diagrams/03-database-tables.excalidraw.

    python -m coach.storage      lists the saved laps
"""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

# Outside the project folder, because OneDrive can lock a file it is syncing.
DEFAULT_DB = Path(os.environ["LOCALAPPDATA"]) / "ACsimRacingCoach" / "coach.db"

TABLES = """
CREATE TABLE IF NOT EXISTS sessions (
    id         INTEGER PRIMARY KEY,
    car        TEXT NOT NULL,
    track      TEXT NOT NULL,
    started_at TEXT NOT NULL,
    layout     TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS laps (
    id         INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    lap_number INTEGER NOT NULL,
    lap_time   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS samples (
    lap_id   INTEGER NOT NULL REFERENCES laps(id),
    lap_time REAL NOT NULL,
    position REAL NOT NULL,
    speed    REAL NOT NULL,
    throttle REAL NOT NULL,
    brake    REAL NOT NULL,
    steer    REAL NOT NULL,
    gear     INTEGER NOT NULL,
    PRIMARY KEY (lap_id, lap_time)
) WITHOUT ROWID;
"""


class Storage:
    def __init__(self, path=DEFAULT_DB):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row  # lets us write row["lap_time"]
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(TABLES)
        columns = [row["name"] for row in self.db.execute("PRAGMA table_info(sessions)")]
        if "layout" not in columns:  # a database made before layouts were saved
            self.db.execute("ALTER TABLE sessions ADD COLUMN layout TEXT NOT NULL DEFAULT ''")

    def add_session(self, session):
        with self.db:
            return self.db.execute(
                "INSERT INTO sessions (car, track, layout, started_at) VALUES (?, ?, ?, ?)",
                (session.car, session.track, session.layout,
                 datetime.now(timezone.utc).isoformat(timespec="seconds"))).lastrowid

    def add_lap(self, session_id, lap):
        with self.db:  # all or nothing: never half a lap
            lap_id = self.db.execute(
                "INSERT INTO laps (session_id, lap_number, lap_time) VALUES (?, ?, ?)",
                (session_id, lap.number, lap.lap_time)).lastrowid
            self.db.executemany(
                "INSERT INTO samples VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(lap_id, s.lap_time, s.position, s.speed, s.throttle, s.brake,
                  s.steer, s.gear) for s in lap.samples])
        return lap_id

    def best_lap(self, car, track, layout=""):
        """The fastest lap for this car, track and layout, or None."""
        return self.db.execute(
            """SELECT laps.* FROM laps JOIN sessions ON sessions.id = laps.session_id
               WHERE car = ? AND track = ? AND layout = ?
               ORDER BY lap_time, laps.id LIMIT 1""",
            (car, track, layout)).fetchone()

    def laps(self):
        return self.db.execute(
            """SELECT laps.*, car, track, layout, started_at,
                      (SELECT COUNT(*) FROM samples WHERE lap_id = laps.id) AS sample_count
               FROM laps JOIN sessions ON sessions.id = laps.session_id
               ORDER BY laps.id""").fetchall()

    def samples(self, lap_id):
        return self.db.execute(
            "SELECT * FROM samples WHERE lap_id = ? ORDER BY lap_time", (lap_id,)).fetchall()

    def close(self):
        self.db.close()


def format_time(seconds):
    minutes, thousandths = divmod(round(seconds * 1000), 60_000)
    return f"{minutes}:{thousandths / 1000:06.3f}"


if __name__ == "__main__":
    storage = Storage()
    for lap in storage.laps():
        print(f"id {lap['id']}  session {lap['session_id']}  {lap['car']} at {lap['track']} {lap['layout']}  "
              f"lap {lap['lap_number']}  {format_time(lap['lap_time'])}  "
              f"{lap['sample_count']} samples")
    storage.close()
