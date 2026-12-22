# Sim Racing Coach

Records your driving in Assetto Corsa, compares each lap with your best one, and shows where you lose time.

**Status:** all six milestones are coded. A first drive in the real game was recorded and saved successfully. Live mode has only been tested with made-up laps.

## How it works

```mermaid
flowchart LR
    game[Assetto Corsa] -->|shared memory| collector[Collector]
    replay[Replay tool] -.->|recorded samples| collector
    collector -->|60 samples per sec| receiver[Receiver]
    receiver --> detector[Lap detector]
    detector -->|valid laps| db[(SQLite)]
    db -->|this lap + best lap| align[Lap alignment]
    align -->|time gap| tips[Corners and tips]
    tips --> dash[Dashboard]
    receiver -.->|live values| dash
```

1. The collector reads the car's data from the game 60 times a second.
2. The backend splits those samples into laps and saves the valid ones.
3. Each lap is compared with your best lap at the same track positions.
4. The dashboard shows the time gap, charts and tips.

Editable diagrams are in [docs/diagrams](docs/diagrams) (open them at [excalidraw.com](https://excalidraw.com)). The reasons behind each choice are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Planned tech

- **Collector:** Python
- **Backend:** Python, FastAPI, NumPy
- **Database:** SQLite
- **Dashboard:** React, TypeScript, Vite, uPlot
- **Live data:** WebSocket
- **Tests:** pytest

## Try it (Windows, PowerShell)

Set up once, with Python 3.13 installed. The libraries go outside this folder so OneDrive doesn't sync them.

```powershell
py -3.13 -m venv "$env:LOCALAPPDATA\ACsimRacingCoach\venv"
& "$env:LOCALAPPDATA\ACsimRacingCoach\venv\Scripts\python.exe" -m pip install -r requirements.txt
```

In each new terminal, from this folder:

```powershell
$py = "$env:LOCALAPPDATA\ACsimRacingCoach\venv\Scripts\python.exe"
```

Terminal 1, the backend: `& $py -m coach.receiver`

Terminal 2, one of these:

```powershell
# Without the game: make up a drive, then replay it at 10x speed
& $py -m coach.fake_drive recordings/fake.jsonl
& $py -m coach.collector --replay recordings/fake.jsonl --speed 10

# With Assetto Corsa running: record a real drive (Ctrl+C to stop)
& $py -m coach.collector --record recordings/drive1.jsonl
```

**Dashboard:** with the backend running, open http://127.0.0.1:8000

**One screen?** Run the game in a window, then press **Keep on top** in the dashboard's Live panel (Chrome or Edge) for a small window that stays above the game.

The same information is available in the terminal. See your saved laps and their ids: `& $py -m coach.storage`

Compare a lap with your best: `& $py -m coach.align 2` (2 is the lap's id; leave it out for your newest lap)

Get tips for a lap: `& $py -m coach.tips 2`

Tests: `& $py -m pytest`

Only if you change the page itself (needs Node): `powershell -ExecutionPolicy Bypass -File web/build.ps1`

## Milestones

- [ ] 1. Collector and replay (code done, needs a check in the real game)
- [ ] 2. Lap detection and storage (code done, needs a check in the real game)
- [x] 3. Lap alignment
- [ ] 4. Corners and tips (code done, limits need adjusting with real laps)
- [x] 5. Dashboard
- [ ] 6. Live mode (code done, needs a check in the real game)
