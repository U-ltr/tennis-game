from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from tennis_game.errors import (
    ActionNotAllowedError,
    ActiveMatchExistsError,
    CorruptedHistoryError,
    InvalidPlayerNameError,
    MatchNotFoundError,
    NoActiveMatchError,
    PlayerNotFoundError,
)
from tennis_game.rules import Action, MatchFormat, Phase, Side
from tennis_game.score import Pair
from tennis_game.service import GameService
from tennis_game.simulation import choose_action
from tennis_game.storage import GameStorage, MatchStatus
from tennis_game.strategies import AggressiveStrategy, SmartStrategy


def test_starting_a_match_creates_the_player(service: GameService) -> None:
    view = service.start_match("Nik")
    assert view.player.name == "nik"  # names are stored in lower case
    assert view.match.status is MatchStatus.IN_PROGRESS
    assert view.match.seed == 100
    assert view.state.score.games == Pair(0, 0)
    assert view.history == ()


def test_a_player_cannot_have_two_matches_in_progress(service: GameService) -> None:
    service.start_match("nik")
    with pytest.raises(ActiveMatchExistsError, match="already has a match in progress"):
        service.start_match("nik")


def test_unknown_player(service: GameService) -> None:
    with pytest.raises(PlayerNotFoundError, match="Unknown player 'ghost'"):
        service.current_match("ghost")


@pytest.mark.parametrize("name", ["", "   ", "two words", "x" * 33, "имя", "nik!"])
def test_invalid_player_names_are_rejected(service: GameService, name: str) -> None:
    with pytest.raises(InvalidPlayerNameError):
        service.start_match(name)


def test_act_saves_the_turn(service: GameService, storage: GameStorage) -> None:
    service.start_match("nik")
    view = service.act("nik", Action.STEADY)
    assert len(view.history) == 1
    saved = storage.list_turns(view.match.id)
    assert [record.turn for record in saved] == [view.history[0].turn]


def test_a_rejected_action_saves_nothing(service: GameService, storage: GameStorage) -> None:
    view = service.start_match("nik")
    with pytest.raises(ActionNotAllowedError):
        service.act("nik", Action.REST)
    assert storage.list_turns(view.match.id) == []


def test_the_match_continues_after_a_restart(db_path: Path) -> None:
    with GameStorage(db_path) as storage:
        storage.init_schema()
        service = GameService(storage)
        service.start_match("nik")
        service.act("nik", Action.STEADY)
        before = service.act("nik", Action.ATTACK)

    with GameStorage(db_path) as storage:  # a new connection, like a new run of the program
        after = GameService(storage).current_match("nik")

    assert after.state == before.state
    assert after.history == before.history


def test_resigning_finishes_the_match(service: GameService) -> None:
    service.start_match("nik")
    view = service.act("nik", Action.RESIGN)
    assert view.match.status is MatchStatus.FINISHED
    assert view.match.winner is Side.COMPUTER
    with pytest.raises(NoActiveMatchError):
        service.act("nik", Action.STEADY)
    service.start_match("nik")  # now a new match can start


def test_a_whole_match_through_the_service(service: GameService) -> None:
    strategy = SmartStrategy()
    view = service.start_match("nik")
    while view.state.phase is not Phase.FINISHED:
        view = service.act("nik", choose_action(view.state, strategy))
    assert view.match.status is MatchStatus.FINISHED
    assert view.match.winner is view.state.winner
    assert [entry.turn_no for entry in view.history] == list(range(1, len(view.history) + 1))
    assert service.matches("nik")[0].state == view.state


def test_history_of_an_older_match(service: GameService) -> None:
    first = service.start_match("nik")
    service.act("nik", Action.STEADY)
    service.act("nik", Action.RESIGN)
    service.start_match("nik")
    old = service.history("nik", first.match.id)
    assert [entry.turn.action for entry in old.history] == [Action.STEADY, Action.RESIGN]
    assert service.history("nik").match.id != first.match.id  # the latest one by default


def test_other_players_matches_are_not_shown(service: GameService) -> None:
    other = service.start_match("alice")
    service.start_match("nik")
    with pytest.raises(MatchNotFoundError):
        service.history("nik", other.match.id)


def test_a_changed_history_is_detected(service: GameService, db_path: Path) -> None:
    service.start_match("nik")
    for _ in range(3):
        service.act("nik", Action.STEADY)

    # Someone edits the database by hand and gives point 2 to the other side.
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "UPDATE turns SET point_winner = CASE point_winner "
            "WHEN 'player' THEN 'computer' ELSE 'player' END WHERE turn_no = 2"
        )
    conn.close()

    with pytest.raises(CorruptedHistoryError, match="at turn 2"):
        service.current_match("nik")


def test_a_match_keeps_its_format_after_a_restart(storage: GameStorage) -> None:
    short = MatchFormat(games_to_win=1, tiebreak_points=3)
    assert GameService(storage, fmt=short).start_match("nik").match.fmt == short
    # A service with the default format still restores the match with the saved one.
    assert GameService(storage).current_match("nik").state.fmt == short


def test_the_computer_strategy_can_be_replaced(storage: GameStorage) -> None:
    service = GameService(storage, opponent=AggressiveStrategy())
    service.start_match("nik")
    view = service.act("nik", Action.STEADY)
    assert view.history[0].turn.computer_tactic is Action.ATTACK


def test_a_telegram_user_always_gets_the_same_player(service: GameService) -> None:
    first = service.telegram_player(111, "Nik_P")
    again = service.telegram_player(111, "Nik_P")
    assert first == again
    assert first.name == "nik_p"
    assert first.telegram_id == 111


def test_telegram_name_falls_back_when_it_is_taken(service: GameService) -> None:
    service.start_match("nik")  # a CLI player called nik
    assert service.telegram_player(222, "nik").name == "tg222"


def test_telegram_user_without_a_username(service: GameService) -> None:
    assert service.telegram_player(333, None).name == "tg333"
