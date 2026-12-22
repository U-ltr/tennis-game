"""The texts both interfaces show. The states are built by hand, without a database."""

from __future__ import annotations

from dataclasses import replace

import pytest

from tennis_game import presentation
from tennis_game.engine import MatchState, Turn
from tennis_game.rules import Action, MatchFormat, Phase, Side
from tennis_game.service import HistoryEntry, MatchView
from tennis_game.storage import MatchRecord, MatchStatus, PlayerRecord
from tests.conftest import NOW
from tests.helpers import make_state

P, C = Side.PLAYER, Side.COMPUTER


def make_view(
    state: MatchState, match_id: int = 1, history: tuple[HistoryEntry, ...] = ()
) -> MatchView:
    status = MatchStatus.IN_PROGRESS if state.winner is None else MatchStatus.FINISHED
    match = MatchRecord(match_id, 1, 42, MatchFormat(), status, state.winner, NOW, None)
    return MatchView(PlayerRecord(1, "nik", None, NOW), match, state, history)


def finished(games: tuple[int, int], winner: Side) -> MatchState:
    return replace(make_state(games=games, phase=Phase.FINISHED), winner=winner)


def test_status_before_a_point() -> None:
    state = make_state(games=(2, 1), points=(1, 2), stamina=(64, 71), first_server=C)
    assert presentation.status_text(make_view(state)) == (
        "Match #1: nik vs the computer\n"
        "Games: you 2 - 1 computer | Points: 15-30 | Serving: you\n"
        "Stamina: you 64, computer 71\n"
        "Your options: attack, steady, save, resign"
    )


def test_status_at_a_changeover() -> None:
    text = presentation.status_text(make_view(make_state(games=(1, 0), phase=Phase.CHANGEOVER)))
    assert "Changeover: rest to recover 20 stamina." in text
    assert text.endswith("Your options: rest, resign")


def test_status_in_a_tiebreak() -> None:
    text = presentation.status_text(make_view(make_state(games=(4, 4), points=(6, 5))))
    assert "Games: you 4 - 4 computer (tiebreak) | Points: 6-5" in text


@pytest.mark.parametrize(
    ("winner", "result"),
    [
        (P, "Game, set and match: you win!"),
        (C, "Game, set and match: the computer wins."),
    ],
)
def test_the_final_status_names_the_winner(winner: Side, result: str) -> None:
    text = presentation.status_text(make_view(finished((4, 2), winner)))
    assert text.endswith(result)
    assert "Your options" not in text


def test_the_list_of_matches_shows_every_result() -> None:
    views = [
        make_view(finished((4, 2), P), match_id=1),
        make_view(finished((1, 4), C), match_id=2),
        make_view(make_state(games=(3, 3)), match_id=3),
    ]
    assert presentation.matches_text(views).splitlines() == [
        "#1  2026-11-08  4-2  won",
        "#2  2026-11-08  1-4  lost",
        "#3  2026-11-08  3-3  in progress",
    ]


@pytest.mark.parametrize(
    ("turn", "text"),
    [
        (
            Turn(Action.ATTACK, Action.SAVE, P, 0.84),
            "#7 You attack, the computer saves energy: point to you, your chance was 84%.",
        ),
        (
            Turn(Action.SAVE, Action.ATTACK, C, 0.40),
            "#7 You save energy, the computer attacks: point to the computer, your chance was 40%.",
        ),
        (Turn(Action.REST), "#7 Changeover: both players rest."),
        (Turn(Action.RESIGN), "#7 You resign."),
    ],
)
def test_every_kind_of_turn_is_described(turn: Turn, text: str) -> None:
    entry = HistoryEntry(7, turn, make_state(points=(1, 0)))
    assert presentation.turn_text(entry).startswith(text)


def test_a_long_history_can_be_cut_to_the_last_turns() -> None:
    state = make_state(points=(1, 0))
    entries = tuple(HistoryEntry(number, Turn(Action.REST), state) for number in (1, 2, 3))
    lines = presentation.history_text(make_view(state, history=entries), last=2).splitlines()
    assert lines[0] == "Match #1 (in progress), 3 turns:"  # the header counts all of them
    assert [line.split()[0] for line in lines[1:]] == ["#2", "#3"]


def test_empty_lists_say_so() -> None:
    assert presentation.history_text(make_view(make_state())).endswith("No turns yet.")
    assert presentation.matches_text([]) == "No matches yet."
    assert presentation.players_text([]) == "No players yet."
