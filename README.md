# Tennis Game

A turn-based tennis match against a computer opponent, made as the final project
of the Python course (topic 10, Game Bot). You play one short set, point by
point, from the command line or from a Telegram bot. Both interfaces use the
same service and the same SQLite database, so a match started in Telegram can
be continued in the terminal and the other way round.

## Rules

A match is one **short set**: the first player to win 4 games with a two-game
lead wins. At 4-4 a tiebreak to 7 points (also won by two) decides the set.
Games use normal tennis scoring: 15, 30, 40, deuce, advantage.

**Each turn is one point.** Before the point you choose a tactic, and the
computer chooses its own:

| Tactic | Chance to win the point | Stamina |
|--------|-------------------------|---------|
| attack | +12%                    | -12     |
| steady | ±0                      | -2      |
| save   | -10%                    | +8      |

- The server wins 62% of the points when both players play steady. The
  computer's bonus counts against yours: attack against attack is even.
- Stamina starts at 100 and can never go below 0. A tactic you can't afford
  isn't allowed. Below 20 stamina a player is tired and loses 8% of win chance.
- Players change ends after the first game and then after every two games. At
  a changeover both players rest and get 20 stamina back.
- You can resign at any moment of the match. After the match ends nothing is allowed.
- The computer attacks on points that can decide a game, saves energy when its
  stamina falls below 40 and plays steady otherwise.

States and the actions allowed in them:

| Phase      | Allowed actions                                   |
|------------|---------------------------------------------------|
| point      | attack, steady, save (if stamina allows), resign  |
| changeover | rest, resign                                      |
| finished   | nothing                                           |

**Key invariant:** the score is always a valid tennis score, stamina stays
between 0 and 100, and a match is fully determined by its seed and the
player's actions. The database keeps the seed, the actions and the result of
every turn, but no score and no stamina: those are always calculated by replaying
the match, and each saved result is checked on the way. The invariant is tested by
`tests/unit/test_invariants.py` (Hypothesis plays random legal matches and
checks the rules after every turn), by the scoring tests in
`tests/unit/test_score.py` and by `test_a_changed_history_is_detected`.

## Setup

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # creates .venv with the exact versions from uv.lock
uv run tennis init --demo    # creates data/tennis.db with two demo players
```

The demo data is a player `alice` with a finished match and a player `bob`
with a match in progress.

## Command-line interface

```bash
uv run tennis --help
uv run tennis new -p nik            # start a match (creates the player)
uv run tennis act attack -p nik     # attack | steady | save | rest | resign
uv run tennis status -p nik
uv run tennis history -p nik --last 10
uv run tennis matches -p nik
uv run tennis players
```

Example session:

```text
$ uv run tennis new -p nik --seed 4
Match #3: nik vs the computer
Games: you 0 - 0 computer | Points: 0-0 | Serving: you
Stamina: you 100, computer 100
Your options: attack, steady, save, resign

$ uv run tennis act attack -p nik
#1 You attack, the computer plays steady: point to you, your chance was 74%. Games 0-0, points 15-0.

Match #3: nik vs the computer
Games: you 0 - 0 computer | Points: 15-0 | Serving: you
Stamina: you 88, computer 98
Your options: attack, steady, save, resign

$ uv run tennis act attack -p nik      # later, at a changeover
error: You can't attack now: it's a changeover, rest first.
```

`--seed` fixes the random numbers, so the same seed and the same moves always
give the same match. Exit codes: `0` success, `1` a game error (unknown player,
forbidden move and so on), `2` invalid arguments or settings. Results go to
stdout, errors to stderr, logs to the log file.

## Telegram bot

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. `cp .env.example .env` and put the token into `TELEGRAM_BOT_TOKEN`.
3. Start the bot:

   ```bash
   uv run --env-file .env tennis-bot
   ```

Commands: `/start`, `/new`, `/status`, `/history`, `/matches`, `/help`. During a
match the bot keeps one message as a scoreboard and shows a button for every
action that is allowed right now.

A Telegram user becomes a player named after their username (or `tg<id>` if
they have none or the name is taken). `uv run tennis players` shows the names.

## One database for both interfaces

1. In Telegram: `/new`, then press a few buttons.
2. In the terminal: `uv run tennis players` to find your name, then
   `uv run tennis status -p <name>` and `uv run tennis act steady -p <name>`.
3. In Telegram: `/status` shows the point you played from the terminal.
4. Stop the bot and start it again: the match is still there.

`tests/e2e/test_bot.py::test_a_match_started_in_telegram_continues_in_the_cli`
checks this automatically.

## Configuration

| Variable             | Default           | Meaning                               |
|----------------------|-------------------|---------------------------------------|
| `TELEGRAM_BOT_TOKEN` | not set           | bot token, only needed for the bot    |
| `TENNIS_DB_PATH`     | `data/tennis.db`  | SQLite database shared by both apps   |
| `TENNIS_LOG_FILE`    | `logs/tennis.log` | log file                              |
| `TENNIS_LOG_LEVEL`   | `INFO`            | `DEBUG`, `INFO`, `WARNING`, `ERROR`   |

Relative paths are resolved from the current folder. For the CLI, `--db PATH`
overrides `TENNIS_DB_PATH`. `.env.example` lists the variables without secrets.

## Project structure

```text
src/tennis_game/
  rules.py          sides, actions, phases, allowed actions, balance numbers, MatchFormat
  score.py          tennis scoring: immutable Score and Pair
  engine.py         MatchState, apply_action(), Game (replay from seed and actions)
  strategies.py     computer strategies: steady, aggressive, smart
  simulation.py     bot-against-bot matches for balancing and profiling
  errors.py         expected errors with messages for the player
  storage.py        SQLite schema and all queries
  service.py        GameService: the operations both interfaces call
  presentation.py   texts shared by the CLI and the bot
  config.py         settings from environment variables
  logging_setup.py  logging configuration
  demo.py           demonstration data
  cli.py            command line (entry point `tennis`, also `python -m tennis_game`)
  bot/              Telegram bot on aiogram (entry point `tennis-bot`)
tests/
  unit/             scoring, engine, strategies, property-based invariants
  integration/      SQLite storage, the service, simultaneous moves
  e2e/              CLI runs, Telegram handlers with a fake Telegram
scripts/profile_matches.py
docs/profiling.md
```

How the parts depend on each other (arrows point to what is used):

```text
   cli.py          bot/handlers.py
       \               /
        presentation.py
               |
          service.py
          /        \
   engine.py     storage.py --> SQLite
   score.py
   rules.py
   strategies.py
```

The engine knows nothing about SQLite, Telegram or the command line, so the
rules are tested without any of them.

## Checks

```bash
uv run ruff check .          # linter
uv run ruff format --check . # formatter
uv run mypy                  # strict type checking of src, tests and scripts
uv run pytest                # unit, integration and end-to-end tests
```

GitHub Actions runs the same four commands on every push and pull request
(`.github/workflows/ci.yml`).

## Tests

- **Unit** (`tests/unit`): scoring (deuce, advantage, 4-3, tiebreak), win chances,
  stamina, changeovers, serve order in the tiebreak, actions after the match,
  strategies, replay from a seed, the texts for the player, the settings.
- **Property-based** (`test_invariants.py`): Hypothesis generates sequences of
  legal moves; after every move the invariants must hold, every forbidden action
  must be rejected without changing the state, and the replay must give the same match.
- **Integration** (`tests/integration`): SQLite storage, the service, a restart
  with a new connection, a hand-edited history, four simultaneous moves from
  four connections.
- **End-to-end** (`tests/e2e`): the CLI through `main()` and through
  `python -m tennis_game`; the bot handlers with fake `Message` and
  `CallbackQuery` objects instead of the Telegram API.

Randomness, seeds and time are passed in from outside (`ScriptedRandom`, fixed
seeds, a frozen clock), so the tests don't depend on luck, the network or the
current date. Only Hypothesis tries new examples on every run; when one fails, it
prints the smallest example that still fails. Every test gets its own temporary
database and log file.

## Profiling

`tennis matches` replays every match of the player, so its cost grows with the
history. It takes 0.04 s for 100 matches and 0.46 s for 1,000 matches (47,000
turns, about 10 µs per turn). The usual commands replay one match and take less
than a millisecond, so nothing was optimised. Details, the cProfile report and
the conclusion are in [docs/profiling.md](docs/profiling.md).

## The bug I investigated

**Symptom.** Pressing a button under an old bot message showed "This message is
too old", but the point had been played anyway: the next `/status` showed one
more turn.

**Cause.** Telegram sometimes delivers a button press without its message, for
example when the message is too old. The `act` handler first called
`service.act()`, which saved the turn, and only then found out that it could
not edit the message, and raised the error.

**How it was found.** While writing the bot tests I added a test for a button
press without a message. It failed: the error text was right, but
`service.current_match("nik").history` contained one turn instead of none.

**Fix.** The handlers now get the message first (`_button_message`) and call the
service only if the message can be edited.

**Regression test:** `test_a_button_on_an_old_message_does_not_play_a_turn` in
`tests/e2e/test_bot.py`. The commit is "Fix: a button on an old message played a
turn and reported an error".

## Design decisions

- **Store the actions, not the state.** A match is the seed plus the list of the
  player's actions. Replaying them restores everything, and comparing the
  replayed results with the saved ones detects changed data.
- **Immutable values and one mutable object.** `Pair`, `Score`, `MatchState` and
  `Turn` are frozen dataclasses compared by value. `Game` is the only object that
  changes: it holds the current state and the random generator.
- **Object lifecycles and references.** `GameStorage` lives inside a `with`
  block, which closes the connection. A `Game` lives for one command: it is
  rebuilt from the database, plays one move and is thrown away. States are values:
  `replace(state, phase=...)` creates a new `MatchState`, but its `score` and
  `stamina` still refer to the same objects as in the old state. Sharing them is
  safe because nobody can change them.
- **Randomness and the opponent are dependencies.** The engine takes any object
  with `random()` and any object with `choose()` (both are `Protocol`s), so the
  tests can script every point.
- **Atomic moves.** `GameService.act()` reads the match and saves the next turn
  inside `BEGIN IMMEDIATE`, so two interfaces acting at once can't save two
  turns with the same number. A test with four threads checks it; with a plain
  `BEGIN` three of the four moves fail with "database is locked".
- **One match in progress per player** is checked by the service and enforced
  by a partial unique index in SQLite.
- **Thin interfaces.** The CLI and the bot only parse input and format output.
  In the bot, a decorator (`replies_on_game_error`) turns game errors into
  replies instead of repeating `try/except` in every handler.
- **Small dependencies.** `argparse` and `sqlite3` from the standard library are
  enough here; the only runtime dependency is `aiogram` for the bot.
- **Features I did not use on purpose.** There is no class hierarchy apart from
  the exceptions: strategies only need a `choose()` method, so a `Protocol` is
  simpler than a base class. The core is synchronous; only the bot is
  asynchronous, because aiogram is.

## How the course topics are used

| Topic | Where in the project |
|---|---|
| Object model and OOP | Frozen dataclasses with value equality (`Pair`, `Score`, `MatchState`, `Turn`); invariants checked in `MatchFormat.__post_init__` and the engine; `default_factory` and separate turn lists avoid shared state (`test_games_do_not_share_their_turn_lists`); lifecycles and an example with references are described in the design decisions |
| Composition and polymorphism | `GameService` is composed of storage, a strategy, a seed source and a clock; `Strategy` and `RandomSource` are Protocols with several implementations (`SteadyStrategy`, `AggressiveStrategy`, `SmartStrategy`; `random.Random`, `ScriptedRandom`); `StrEnum` for sides, actions and phases; inheritance only for exceptions |
| Collections and protocols | `frozenset` for allowed actions (O(1) lookup), read-only rule tables with `MappingProxyType`, tuples for history; generators `simulate()` and `history_lines()`; an iterator inside `ScriptedRandom`; context managers `GameStorage` and `transaction()`; decorators `@dataclass`, `@property`, `@contextmanager`, `replies_on_game_error`. Costs: `act` is O(turns of one match), `matches` is O(all turns of the player), every SQL lookup goes through a primary key or an index (checked with `EXPLAIN QUERY PLAN`) |
| Modules and packages | `src` layout, package `tennis_game` with the `bot` subpackage, entry points `tennis` and `tennis-bot`, `python -m tennis_game`; nothing runs on import |
| Environments and dependencies | `pyproject.toml`, `uv.lock`, `requires-python >= 3.12`, `.python-version`; development tools in a separate `dev` dependency group |
| Typing and analysis | `mypy --strict` for src, tests and scripts; `ruff` as linter and formatter; configuration in `pyproject.toml`. Exceptions: one `# type: ignore[misc]` in a test that checks that a frozen dataclass can't be changed, and `cast` for the fake Telegram objects in tests and inside the bot decorator |
| Errors and resources | `GameError` hierarchy with messages for players; low-level errors are translated with `raise ... from` (`StorageError`, `CorruptedHistoryError`); argparse validation; exit codes 0/1/2; connections closed by context managers; transactions roll back on errors; Telegram HTTP timeout 60 s, SQLite lock timeout 5 s, subprocess timeout in the tests |
| Testing and debugging | pytest with fixtures, unit, integration and end-to-end tests, Hypothesis, fakes for randomness and Telegram; the bug story above with its regression test |
| Logging | `logging.config.dictConfig`, the level from `TENNIS_LOG_LEVEL`, logs to a file and never to stdout; the token is never logged (`Settings` hides it from `repr`) |
| Profiling | `scripts/profile_matches.py` and [docs/profiling.md](docs/profiling.md) |
| Git | Work happens on the `dev` branch and reaches `main` through a reviewed pull request; CI runs on every push and pull request; the final version is tagged |

## Limitations

- One short set against one computer opponent; there is no multiplayer.
- The CLI is a local tool and can play for any player name. The bot identifies
  players by their Telegram id.
- A Telegram player keeps the name given at the first visit, even if the
  username changes later.
- Changing the rules or the balance numbers changes how old matches replay; they
  are then reported as a changed history. There is no versioning of the rules.
- `tennis matches` replays all matches of the player (see Profiling).
- The bot calls SQLite synchronously from async handlers. That is fine for a
  small bot but would need a thread pool for many users.
- Timestamps are stored in UTC; there are no time zones.
- Changeovers are simplified: the players also rest at the first one, which the
  official rules don't allow, and they don't change ends during the tiebreak.

## Credits

- [aiogram](https://aiogram.dev/) for the Telegram bot.
- pytest, pytest-asyncio, Hypothesis, mypy, ruff and uv for development.
- Short-set scoring follows the ITF Rules of Tennis (alternative scoring methods).
