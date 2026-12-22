# Sim Racing Coach

Records your driving in Assetto Corsa, compares each lap with your best one, and shows where you lose time.

**Status:** planning. No code yet.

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

Editable diagram: [docs/diagrams/01-system-overview.excalidraw](docs/diagrams/01-system-overview.excalidraw) (open it at [excalidraw.com](https://excalidraw.com))

## Planned tech

- **Collector:** Python
- **Backend:** Python, FastAPI, NumPy
- **Database:** SQLite
- **Dashboard:** React, TypeScript, Vite, uPlot
- **Live data:** WebSocket
- **Tests:** pytest

## Milestones

- [ ] 1. Collector and replay
- [ ] 2. Lap detection and storage
- [ ] 3. Lap alignment
- [ ] 4. Corners and tips
- [ ] 5. Dashboard
- [ ] 6. Live mode
