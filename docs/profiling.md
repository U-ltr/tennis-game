# Profiling

## What and why

The game never stores a match state: every command rebuilds the match from its
seed and the saved actions (see `GameService._replay`). For one match this is
cheap, but `tennis matches` (and `/matches` in the bot) replays **every** match
of the player, so its cost grows with the whole history. That makes it the
workflow most likely to become slow.

## How to reproduce

```bash
uv run python scripts/profile_matches.py --matches 100
uv run python scripts/profile_matches.py --matches 1000
uv run python scripts/profile_matches.py --matches 3000
uv run python scripts/profile_matches.py --matches 1000 --profile
```

The script fills a temporary database with simulated matches (SmartStrategy
against SmartStrategy, seeds 0, 1, 2, ...), so the data is the same on every run.
Then it times `GameService.matches()`, the call behind `tennis matches`.

Machine: Apple M4, macOS 27.0.1, Python 3.12.13.

## Results

| Matches | Turns   | Time    | Per turn |
|--------:|--------:|--------:|---------:|
| 100     | 4,655   | 0.040 s | 8.6 µs   |
| 1,000   | 46,970  | 0.461 s | 9.8 µs   |
| 3,000   | 141,974 | 1.632 s | 11.5 µs  |

The time grows linearly with the number of turns, about 10 µs per turn.

cProfile for 1,000 matches, sorted by own time (cProfile itself roughly doubles
the time, so only the proportions matter):

| Function | Calls | Own time | Total time | What it is |
|---|---:|---:|---:|---|
| `score.py:63(<genexpr>)` | 125,445 | 0.146 s | 0.339 s | `Score.is_big_point`, asked by the computer's strategy before every point |
| `dataclasses.replace` | 84,205 | 0.084 s | 0.161 s | new immutable states after every turn |
| `engine._play_point` | 43,879 | 0.083 s | 0.928 s | playing one point (includes the two above) |
| `storage._turn` | 46,970 | 0.059 s | 0.123 s | turning SQLite rows into `Turn` objects |
| `storage.list_turns` | 1,000 | 0.037 s | 0.166 s | the SQL query per match |

## Conclusion

- An action in a normal match replays about 50 turns, which takes well under a
  millisecond, so `act` and `status` don't need any optimisation.
- A player with 1,000 finished matches waits about half a second for the list of
  matches. Someone who plays a match every day has about 30 matches after a
  month, which the table puts at roughly 15 ms. So this is not a problem, and I
  did not optimise it.
- If it ever becomes a problem, the profile shows where to look. A third of the
  time goes into the computer's `is_big_point` checks during the replay. The real
  fix would be to stop replaying for the list at all: save the final score in
  the `matches` table when a match ends, which makes the list O(matches) instead
  of O(turns).
