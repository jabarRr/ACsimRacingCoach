# Sim Racing Coach

A driving coach for Assetto Corsa. It records your laps, compares each one with your best, and tells you where and why you lost time.

## What it does

- **Saves your laps** as you drive
- **Finds each corner** and gives tips, like "you braked 10 m too early and lost 0.13 s"
- **Shows charts** of speed, brake, throttle and time gap
- **Shows your gap live** in a small window on top of the game

## How it works

```mermaid
flowchart LR
    game[Assetto Corsa] --> collector[Collector]
    collector -->|60 samples per sec| receiver[Receiver]
    receiver --> detector[Lap detector]
    detector --> db[(Database)]
    db --> align[Lap alignment]
    align --> tips[Corners and tips]
    tips --> dash[Dashboard]
    receiver -.->|live| dash
```

1. The **collector** reads the car's data from the game.
2. The **lap detector** splits it into laps and saves the good ones.
3. **Lap alignment** compares two laps at the same places on the track.
4. **Tips** explain where you lost time.
5. The **dashboard** shows it all in your browser.

## Set up (once)

You need Windows and Python 3.13. In PowerShell, from this folder:

```powershell
py -3.13 -m venv "$env:LOCALAPPDATA\ACsimRacingCoach\venv"
& "$env:LOCALAPPDATA\ACsimRacingCoach\venv\Scripts\python.exe" -m pip install -r requirements.txt
```

## Run it

Open two terminals in this folder. Run this line in both:

```powershell
$py = "$env:LOCALAPPDATA\ACsimRacingCoach\venv\Scripts\python.exe"
```

1. **Terminal 1:** `& $py -m coach.receiver`
2. **Terminal 2:** `& $py -m coach.collector --record recordings/drive1.jsonl` (use a new name each time)
3. Open http://127.0.0.1:8000 in Chrome or Edge.
4. Start Assetto Corsa and drive.

**Only one screen?** Run the game in a window and press **Keep on top** in the Live panel.

**No game?** Use a made-up drive in terminal 2 instead:

```powershell
& $py -m coach.fake_drive recordings/fake4.jsonl
& $py -m coach.collector --replay recordings/fake4.jsonl --speed 10
```

## Diagrams

Open these at [excalidraw.com](https://excalidraw.com):

1. [System overview](docs/diagrams/01-system-overview.excalidraw)
2. [Lap detection](docs/diagrams/02-lap-detection.excalidraw)
3. [Database tables](docs/diagrams/03-database-tables.excalidraw)
4. [Lap alignment](docs/diagrams/04-lap-alignment.excalidraw)
5. [Corners and tips](docs/diagrams/05-corners-and-tips.excalidraw)
6. [Dashboard](docs/diagrams/06-dashboard.excalidraw)
7. [Live mode](docs/diagrams/07-live-mode.excalidraw)

The reasons behind each choice are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Built with

Python, FastAPI, NumPy, SQLite, React, TypeScript and uPlot.

## Good to know

- The tip limits, such as "5 m too early", are first guesses. They still need adjusting with real laps.
- It doesn't notice if you cut a corner.
- Run the tests with `& $py -m pytest`.
- If you change the page in `web/src`, rebuild it (needs Node): `powershell -ExecutionPolicy Bypass -File web/build.ps1`
