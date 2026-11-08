from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from tennis_game.engine import Turn
from tennis_game.rules import Action, MatchFormat, Side
from tennis_game.storage import GameStorage, MatchStatus
from tests.conftest import NOW

POINT = Turn(Action.STEADY, Action.ATTACK, Side.PLAYER, 0.5)


def test_creating_the_schema_twice_is_harmless(storage: GameStorage) -> None:
    storage.init_schema()
    assert storage.list_players() == []


def test_data_survives_reopening_the_database(db_path: Path) -> None:
    with GameStorage(db_path) as storage:
        storage.init_schema()
        player = storage.add_player("nik", NOW)
        match = storage.add_match(player.id, 42, MatchFormat(), NOW)
        storage.add_turn(match.id, 1, POINT, NOW)

    with GameStorage(db_path) as reopened:
        assert reopened.find_player("nik") == player
        assert reopened.get_match(match.id) == match
        assert [record.turn for record in reopened.list_turns(match.id)] == [POINT]


def test_player_names_are_unique(storage: GameStorage) -> None:
    storage.add_player("nik", NOW)
    with pytest.raises(sqlite3.IntegrityError):
        storage.add_player("nik", NOW)


def test_the_database_allows_only_one_active_match_per_player(storage: GameStorage) -> None:
    player = storage.add_player("nik", NOW)
    storage.add_match(player.id, 1, MatchFormat(), NOW)
    with pytest.raises(sqlite3.IntegrityError):
        storage.add_match(player.id, 2, MatchFormat(), NOW)


def test_a_finished_match_frees_the_place_for_a_new_one(storage: GameStorage) -> None:
    player = storage.add_player("nik", NOW)
    match = storage.add_match(player.id, 1, MatchFormat(), NOW)
    finished = storage.finish_match(match.id, Side.COMPUTER, NOW)
    assert finished.status is MatchStatus.FINISHED
    assert finished.winner is Side.COMPUTER
    assert storage.active_match(player.id) is None
    new = storage.add_match(player.id, 2, MatchFormat(), NOW)
    assert storage.active_match(player.id) == new
    assert storage.latest_match(player.id) == new


def test_turn_numbers_are_unique_within_a_match(storage: GameStorage) -> None:
    player = storage.add_player("nik", NOW)
    match = storage.add_match(player.id, 1, MatchFormat(), NOW)
    storage.add_turn(match.id, 1, POINT, NOW)
    with pytest.raises(sqlite3.IntegrityError):
        storage.add_turn(match.id, 1, POINT, NOW)


def test_a_players_matches_are_found_through_an_index(storage: GameStorage, db_path: Path) -> None:
    with closing(sqlite3.connect(db_path)) as conn:
        [plan] = conn.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM matches WHERE player_id = 1 ORDER BY id"
        ).fetchall()
    assert "matches_by_player" in plan[3]  # the fourth column describes the step


def test_a_failed_transaction_saves_nothing(storage: GameStorage) -> None:
    with pytest.raises(RuntimeError), storage.transaction():
        storage.add_player("nik", NOW)
        raise RuntimeError("something went wrong in the middle")
    assert storage.find_player("nik") is None
