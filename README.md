# Tennis Game

Python 1 final project, topic 10 (Game Bot). A short tennis set against the
computer, point by point, in the terminal or in a Telegram bot. Both use the same
database, so a match can be continued in either of them.

I have played tennis since I was five and I still play every weekend. I wanted to
understand how a match really works and to see if I could put that into a small game.

## Rules

The first to 4 games with a two-game lead wins, at 4-4 there is a tiebreak to 7.
Before every point you choose a tactic:

| Tactic | Win chance | Stamina |
|--------|-----------:|--------:|
| attack | +12%       | -12     |
| steady | 0          | -2      |
| save   | -10%       | +8      |

- The server wins 62% of points when both play steady. The computer's bonus counts against you.
- Stamina is between 0 and 100. You can't use a tactic you can't pay for. Below 20 you lose 8% of your chance.
- After games 1, 3, 5 and 7 there is a changeover: only rest (+20) or resign.
- After the match nothing is allowed.

## Setup

Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run tennis init --demo
```

## Terminal

```bash
uv run tennis new -p nik
uv run tennis act attack -p nik      # attack, steady, save, rest, resign
uv run tennis status -p nik
uv run tennis history -p nik --last 10
uv run tennis matches -p nik
uv run tennis players
```

Exit codes: 0 is success, 1 is a game error, 2 is a wrong argument.

## Telegram bot

Get a token from @BotFather, copy `.env.example` to `.env`, put the token there and run:

```bash
uv run --env-file .env tennis-bot
```

Commands: `/new`, `/status`, `/history`, `/matches`, `/help`. Moves are buttons.
To continue the match in the terminal, find your name with `uv run tennis players`.

## Settings

| Variable | Default |
|---|---|
| `TELEGRAM_BOT_TOKEN` | empty, needed only for the bot |
| `TENNIS_DB_PATH` | `data/tennis.db` |
| `TENNIS_LOG_FILE` | `logs/tennis.log` |
| `TENNIS_LOG_LEVEL` | `INFO` |

## Structure

```text
cli.py, bot/       interfaces
presentation.py    texts for both interfaces
service.py         GameService: start a match, play a move, history
engine.py, score.py, rules.py, strategies.py    the game
storage.py         SQLite
simulation.py, demo.py, config.py, logging_setup.py, errors.py
```

The database keeps the seed and the moves. The score is replayed from them every
time, and every saved result is checked. So the same seed and the same moves always
give the same match (`tests/unit/test_invariants.py`).

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

GitHub Actions runs the same commands. The tests use fixed seeds, a fixed clock, a
temporary database and fake Telegram objects.

## Course topics

| Topic | Where |
|---|---|
| OOP | frozen dataclasses `Pair`, `Score`, `MatchState`; `Game` lives for one command; two states can share one `Score` object, because it can't change |
| Composition | `GameService` gets storage, strategy, seeds and clock; `Strategy` and `RandomSource` are protocols |
| Collections | `frozenset` of allowed actions, a check is O(1); a move costs O(moves of the match) because of the replay; generator `simulate()` keeps one match in memory; `transaction()` commits or rolls back; decorator `replies_on_game_error` |
| Packages | `src` layout, commands `tennis` and `tennis-bot` |
| Dependencies | `pyproject.toml`, `uv.lock`, separate `dev` group |
| Typing | strict mypy; one `type: ignore` in a test that changes a frozen object on purpose, `cast` for fake Telegram objects |
| Errors | `GameError` for the player, everything else goes to the log; timeouts for Telegram and SQLite |
| Tests | unit, integration, end to end, Hypothesis |
| Logging | to a file, the bot also shows it in its terminal; level from a variable; the token is never printed |
| Profiling | see below |
| Git | `dev` branch, pull request to `main`, tag |

Inheritance is used only for errors: strategies have no common code, so a protocol is enough.

## Profiling

`tennis matches` replays all matches of a player, so it is the slowest command.
`uv run python scripts/profile_matches.py --matches 1000 --profile`, Apple M4:

| Matches | Moves | Time |
|--------:|------:|-----:|
| 100 | 4,655 | 0.04 s |
| 1,000 | 46,970 | 0.46 s |
| 3,000 | 141,974 | 1.63 s |

The time grows linearly and a third of it is `Score.is_big_point`. One match takes less
than a millisecond, so I did not optimise it.

## Bug

A button under an old message showed an error, but the point was already saved. The
handler called the service first and checked the message after that. A test found it:
the history had one move instead of none. Now the message is checked first. Regression
test: `test_a_button_on_an_old_message_does_not_play_a_turn`.

## Limitations

- one set, one computer opponent
- if the rules change, old matches can't be replayed
- the bot works only while it runs on a computer
- the players rest at the first changeover too, which real rules don't allow

## What I would add

More visuals. Now it looks a bit plain, like playing against a machine one move at a
time. I like it, but a game for many people would still need a lot of work.

## Credits

aiogram for the bot, ITF rules for the short set.
