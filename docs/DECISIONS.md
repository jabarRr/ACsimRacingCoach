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
- **Track layouts are kept apart.** Added after the first real drive: many tracks have several layouts, and comparing laps across them is meaningless. Trade-off: laps saved before this have no layout, so on tracks with several they won't be compared with newer ones.
- **The best lap is looked up, not stored**, so it can never be out of date. Trade-off: a small search each time.
- **Not handled yet:** cutting a corner. Such a lap can still become your best.

## Milestone 3: lap alignment

- **Laps are compared at the same track position, not the same time.** At the same time, the two cars are in different places. Trade-off: every value has to be estimated at shared points first.
- **1,001 evenly spaced points, one every 0.1% of the track.** That is every 3 m on a 3 km track. Trade-off: on a very long track the points are further apart, about 20 m on a 20 km one.
- **Values between samples are estimated with a straight line** (linear interpolation). Real samples are about a metre apart, so the error is tiny. Trade-off: a very sudden change, like stamping on the brake, gets slightly smoothed.
- **After a spin, each place keeps the time it was first reached.** The lost time shows up where the spin happened. Trade-off: the samples from sliding backwards are left out of the comparison.

## Milestone 4: corners and tips

- **Corners are found from the best lap: a speed dip of 10 km/h or more, while steering.** This works on any track with no setup. Trade-off: flat-out corners are missed, and so is a corner whose dip runs across the finish line.
- **Tips come from fixed rules, not an AI model.** Every tip traces back to numbers you can check. Trade-off: it can only name causes we wrote a rule for.
- **Under 0.05 s lost means no tip, and the first matching rule wins:** braking, then slowest speed, then throttle. An early mistake often causes the later ones. Trade-off: a second, separate mistake in the same corner stays hidden.
- **If no rule matches, it says the cause isn't clear.** Trade-off: less helpful than a guess, but never misleading. Braking too late may end up here.
- **A corner's time loss includes the straight after it**, because a slow exit costs time all the way down. Trade-off: a mistake on the straight gets blamed on the corner.
- **Track length is worked out from speed x time**, so old recordings work too. Trade-off: it is an estimate; on the made-up track it was within 1 m of 3000 m.
- **All the limits are starting guesses**, listed at the top of `coach/tips.py`. They need adjusting with real laps.

## Milestone 5: dashboard

- **The backend does all the maths; the page only asks and draws.** It is written and tested once. Trade-off: the page is useless without the backend running.
- **The backend also serves the page**, so there is one program to start and one address to open. Trade-off: the page has to be built before the backend can serve it.
- **The built page (`web/dist`) is kept in Git**, so a PC without Node only needs `git pull`. Trade-off: it must be rebuilt whenever the page changes, or it goes out of date.
- **Four charts share one track-position axis.** Speed, gap and pedals use different units, so each gets its own chart, and one crosshair reads them all. Trade-off: more scrolling than one crowded chart.
- **The lap list updates when you return to the tab or press Refresh laps**, not by itself. Milestone 6 adds live updates.

## Milestone 6: live mode

- **The backend pushes values over a WebSocket; the page never asks.** Less delay than polling. Trade-off: the page has to reconnect when the connection drops.
- **About 15 updates a second, always the newest values.** Old values are skipped, not queued, because only "now" matters. Trade-off: the page doesn't show every sample, but the saved lap keeps them all.
- **The best lap is held in memory** and replaced when you beat it, so the database isn't read for each update. Trade-off: a little memory.
- **A small window can stay on top of the game**, for driving with one screen. Trade-off: it needs Chrome or Edge, and the game must run in a window; other browsers get an ordinary small window.
