# Decisions

## Milestone 1: collector and replay

- **The collector and backend are separate programs.** If the backend stops, the collector keeps reading and recording, and holds up to 10 minutes of samples to send later. Trade-off: two programs to start, and a few samples in transit can be lost at the moment the backend stops.
- **The game and recordings are interchangeable sources.** Both produce the same messages, so everything after them can be tested without the game. Trade-off: a replay only proves our code works, not that we read the real game correctly.
- **We open the game's shared memory with Windows calls, not Python's `mmap`.** `mmap` creates an empty block if the game is closed. Trade-off: slightly more code, and Windows only, like the game.
- **Recordings are text, one JSON message per line.** You can open and read them. Trade-off: bigger files, very roughly 1 MB per minute of driving.
