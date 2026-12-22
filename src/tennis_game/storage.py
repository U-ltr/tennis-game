"""SQLite storage. All SQL of the project lives in this module."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from types import TracebackType
from typing import Self

from tennis_game.engine import Turn
from tennis_game.errors import StorageError
from tennis_game.rules import Action, MatchFormat, Side

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    id          INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL UNIQUE,
    telegram_id INTEGER UNIQUE,
    created_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (
    id              INTEGER PRIMARY KEY,
    player_id       INTEGER NOT NULL REFERENCES players (id),
    seed            INTEGER NOT NULL,
    games_to_win    INTEGER NOT NULL,
    tiebreak_points INTEGER NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('in_progress', 'finished')),
    winner          TEXT    CHECK (winner IN ('player', 'computer')),
    created_at      TEXT    NOT NULL,
    finished_at     TEXT
);

-- A player can have only one unfinished match.
CREATE UNIQUE INDEX IF NOT EXISTS one_active_match_per_player
    ON matches (player_id) WHERE status = 'in_progress';

-- Finds the matches of a player without scanning the whole table.
CREATE INDEX IF NOT EXISTS matches_by_player ON matches (player_id);

CREATE TABLE IF NOT EXISTS turns (
    match_id        INTEGER NOT NULL REFERENCES matches (id),
    turn_no         INTEGER NOT NULL,
    action          TEXT    NOT NULL,
    computer_tactic TEXT,
    point_winner    TEXT,
    win_chance      REAL,
    created_at      TEXT    NOT NULL,
    PRIMARY KEY (match_id, turn_no)
);
"""


class MatchStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    FINISHED = "finished"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ")


@dataclass(frozen=True)
class PlayerRecord:
    id: int
    name: str
    telegram_id: int | None
    created_at: datetime


@dataclass(frozen=True)
class MatchRecord:
    id: int
    player_id: int
    seed: int
    fmt: MatchFormat
    status: MatchStatus
    winner: Side | None
    created_at: datetime
    finished_at: datetime | None


@dataclass(frozen=True)
class TurnRecord:
    match_id: int
    turn_no: int
    turn: Turn
    created_at: datetime


class GameStorage:
    """Players, matches and turns in one SQLite file.

    Use it in a `with` block so the connection is always closed.
    """

    def __init__(self, path: Path, timeout: float = 5.0) -> None:
        self._path = path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # isolation_level=None switches off the implicit transactions of the
            # sqlite3 module; transaction() below opens them explicitly. The timeout
            # is how long to wait when another process holds the write lock.
            self._conn = sqlite3.connect(path, timeout=timeout, isolation_level=None)
        except (OSError, sqlite3.Error) as error:
            raise StorageError(path, error) from error
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def init_schema(self) -> None:
        try:
            self._conn.executescript(SCHEMA)
        except sqlite3.Error as error:  # for example, the file is not a database
            raise StorageError(self._path, error) from error

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Run the block atomically: everything is saved, or nothing is.

        BEGIN IMMEDIATE takes the write lock at the start, so the CLI and the
        bot can't both read the same match and then both save the next turn.
        """
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        self._conn.execute("COMMIT")

    # Players

    def add_player(
        self, name: str, created_at: datetime, telegram_id: int | None = None
    ) -> PlayerRecord:
        row = self._conn.execute(
            "INSERT INTO players (name, telegram_id, created_at) VALUES (?, ?, ?) RETURNING *",
            (name, telegram_id, created_at.isoformat()),
        ).fetchone()
        return _player(row)

    def find_player(self, name: str) -> PlayerRecord | None:
        row = self._conn.execute("SELECT * FROM players WHERE name = ?", (name,)).fetchone()
        return None if row is None else _player(row)

    def find_player_by_telegram_id(self, telegram_id: int) -> PlayerRecord | None:
        row = self._conn.execute(
            "SELECT * FROM players WHERE telegram_id = ?", (telegram_id,)
        ).fetchone()
        return None if row is None else _player(row)

    def list_players(self) -> list[PlayerRecord]:
        rows = self._conn.execute("SELECT * FROM players ORDER BY name")
        return [_player(row) for row in rows]

    # Matches

    def add_match(
        self, player_id: int, seed: int, fmt: MatchFormat, created_at: datetime
    ) -> MatchRecord:
        row = self._conn.execute(
            """
            INSERT INTO matches
                (player_id, seed, games_to_win, tiebreak_points, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            RETURNING *
            """,
            (
                player_id,
                seed,
                fmt.games_to_win,
                fmt.tiebreak_points,
                MatchStatus.IN_PROGRESS.value,
                created_at.isoformat(),
            ),
        ).fetchone()
        return _match(row)

    def get_match(self, match_id: int) -> MatchRecord | None:
        row = self._conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        return None if row is None else _match(row)

    def active_match(self, player_id: int) -> MatchRecord | None:
        row = self._conn.execute(
            "SELECT * FROM matches WHERE player_id = ? AND status = ?",
            (player_id, MatchStatus.IN_PROGRESS.value),
        ).fetchone()
        return None if row is None else _match(row)

    def latest_match(self, player_id: int) -> MatchRecord | None:
        row = self._conn.execute(
            "SELECT * FROM matches WHERE player_id = ? ORDER BY id DESC LIMIT 1", (player_id,)
        ).fetchone()
        return None if row is None else _match(row)

    def list_matches(self, player_id: int) -> list[MatchRecord]:
        rows = self._conn.execute(
            "SELECT * FROM matches WHERE player_id = ? ORDER BY id", (player_id,)
        )
        return [_match(row) for row in rows]

    def finish_match(self, match_id: int, winner: Side, finished_at: datetime) -> MatchRecord:
        row = self._conn.execute(
            "UPDATE matches SET status = ?, winner = ?, finished_at = ? WHERE id = ? RETURNING *",
            (MatchStatus.FINISHED.value, winner.value, finished_at.isoformat(), match_id),
        ).fetchone()
        return _match(row)

    # Turns

    def add_turn(self, match_id: int, turn_no: int, turn: Turn, created_at: datetime) -> TurnRecord:
        self._conn.execute(
            """
            INSERT INTO turns
                (match_id, turn_no, action, computer_tactic, point_winner, win_chance, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                match_id,
                turn_no,
                turn.action.value,
                None if turn.computer_tactic is None else turn.computer_tactic.value,
                None if turn.point_winner is None else turn.point_winner.value,
                turn.win_chance,
                created_at.isoformat(),
            ),
        )
        return TurnRecord(match_id, turn_no, turn, created_at)

    def list_turns(self, match_id: int) -> list[TurnRecord]:
        rows = self._conn.execute(
            "SELECT * FROM turns WHERE match_id = ? ORDER BY turn_no", (match_id,)
        )
        return [_turn(row) for row in rows]


def _player(row: sqlite3.Row) -> PlayerRecord:
    return PlayerRecord(
        id=row["id"],
        name=row["name"],
        telegram_id=row["telegram_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _match(row: sqlite3.Row) -> MatchRecord:
    return MatchRecord(
        id=row["id"],
        player_id=row["player_id"],
        seed=row["seed"],
        fmt=MatchFormat(row["games_to_win"], row["tiebreak_points"]),
        status=MatchStatus(row["status"]),
        winner=None if row["winner"] is None else Side(row["winner"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        finished_at=(
            None if row["finished_at"] is None else datetime.fromisoformat(row["finished_at"])
        ),
    )


def _turn(row: sqlite3.Row) -> TurnRecord:
    turn = Turn(
        action=Action(row["action"]),
        computer_tactic=None if row["computer_tactic"] is None else Action(row["computer_tactic"]),
        point_winner=None if row["point_winner"] is None else Side(row["point_winner"]),
        win_chance=row["win_chance"],
    )
    return TurnRecord(
        match_id=row["match_id"],
        turn_no=row["turn_no"],
        turn=turn,
        created_at=datetime.fromisoformat(row["created_at"]),
    )
