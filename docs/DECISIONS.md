# Decisions

## Milestone 1: collector and replay

- **The collector and backend are separate programs.** If the backend stops, the collector keeps reading and recording, and holds up to 10 minutes of samples to send later. Trade-off: two programs to start, and a few samples in transit can be lost at the moment the backend stops.
- **The game and recordings are interchangeable sources.** Both produce the same messages, so everything after them can be tested without the game. Trade-off: a replay only proves our code works, not that we read the real game correctly.
- **We open the game's shared memory with Windows calls, not Python's `mmap`.** `mmap` creates an empty block if the game is closed. Trade-off: slightly more code, and Windows only, like the game.
- **Recordings are text, one JSON message per line.** You can open and read them. Trade-off: bigger files, very roughly 1 MB per minute of driving.

## Milestone 2: lap detection and storage

- **Bad laps are thrown away, not saved with a warning.** Later steps can trust every lap in the database. Trade-off: a rejected lap is gone unless you were also recording to a file.
- **A new lap is spotted by track position going from 100% to 0%**, not by the game's lap counter. We haven't yet checked how the real game counts the lap out of the pits. Trade-off: we must rule out spins and teleports ourselves.
- **We time laps with our own clock**, working out when the car reached the line between two samples. The game's lap timer might reset slightly before or after the position does. Trade-off: our times may differ slightly from the game's, so we need to compare them in the real game.
- **Pausing spoils a lap.** Our clock keeps running while the game is paused. Trade-off: you lose a good lap if you pause.
- **Three tables: sessions, laps, samples.** Car and track are stored once per drive. Trade-off: queries have to join tables.
- **The best lap is looked up, not stored**, so it can never be out of date. Trade-off: a small search each time.
- **Not handled yet:** cutting a corner. Such a lap can still become your best.

## Milestone 3: lap alignment

- **Laps are compared at the same track position, not the same time.** At the same time, the two cars are in different places. Trade-off: every value has to be estimated at shared points first.
- **1,001 evenly spaced points, one every 0.1% of the track.** That is every 3 m on a 3 km track. Trade-off: on a very long track the points are further apart, about 20 m on a 20 km one.
- **Values between samples are estimated with a straight line** (linear interpolation). Real samples are about a metre apart, so the error is tiny. Trade-off: a very sudden change, like stamping on the brake, gets slightly smoothed.
- **After a spin, each place keeps the time it was first reached.** The lost time shows up where the spin happened. Trade-off: the samples from sliding backwards are left out of the comparison.
