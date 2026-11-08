from __future__ import annotations

import dataclasses

import pytest

from tennis_game.rules import MatchFormat, Side
from tennis_game.score import Pair, Score
from tests.helpers import score_after

P, C = Side.PLAYER, Side.COMPUTER


@pytest.mark.parametrize(
    ("winners", "text"),
    [
        ([], "0-0"),
        ([P], "15-0"),
        ([P, P], "30-0"),
        ([P, P, P], "40-0"),
        ([C, P, C], "15-30"),
        ([P, P, P, C, C, C], "40-40"),
        ([P, P, P, C, C, C, P], "AD-40"),
        ([P, P, P, C, C, C, C], "40-AD"),
        ([P, P, P, C, C, C, P, C], "40-40"),
    ],
)
def test_points_are_named_like_in_tennis(winners: list[Side], text: str) -> None:
    assert score_after(winners).points_text() == text


def test_four_points_in_a_row_win_a_game() -> None:
    score = score_after([P, P, P, P])
    assert score.games == Pair(1, 0)
    assert score.points == Pair(0, 0)


def test_a_game_needs_a_two_point_lead() -> None:
    deuce = score_after([P, P, P, C, C, C])
    assert score_after([P], deuce).games == Pair(0, 0)  # only an advantage
    assert score_after([P, P], deuce).games == Pair(1, 0)
    assert score_after([P, C, C, C], deuce).games == Pair(0, 1)


def test_four_games_with_a_two_game_lead_win_the_set() -> None:
    score = score_after([P] * 4, Score(games=Pair(3, 2)))
    assert score.games == Pair(4, 2)
    assert score.winner is P


def test_four_three_is_not_enough_to_win_the_set() -> None:
    four_three = score_after([P] * 4, Score(games=Pair(3, 3)))
    assert four_three.games == Pair(4, 3)
    assert four_three.winner is None
    assert score_after([P] * 4, four_three).winner is P  # 5-3


def test_tiebreak_starts_at_four_all() -> None:
    score = score_after([C] * 4, Score(games=Pair(4, 3)))
    assert score.games == Pair(4, 4)
    assert score.in_tiebreak
    assert score_after([P], score).points_text() == "1-0"  # tiebreak points are plain numbers


def test_tiebreak_needs_seven_points_and_a_two_point_lead() -> None:
    six_all = score_after([P, C] * 6, Score(games=Pair(4, 4)))
    assert six_all.points == Pair(6, 6)
    seven_six = score_after([P], six_all)
    assert seven_six.winner is None
    final = score_after([P], seven_six)
    assert final.winner is P
    assert final.games == Pair(5, 4)


def test_winning_the_tiebreak_seven_love_ends_the_set() -> None:
    final = score_after([C] * 7, Score(games=Pair(4, 4)))
    assert final.winner is C
    assert final.games == Pair(4, 5)


def test_no_points_after_the_set_is_over() -> None:
    final = score_after([P] * 16)
    assert final.winner is P
    with pytest.raises(ValueError, match="already finished"):
        final.point_won_by(C)


def test_scores_are_immutable_values() -> None:
    start = Score()
    after = start.point_won_by(P)
    assert start == Score()  # equal by value, and the old score did not change
    assert after != start
    with pytest.raises(dataclasses.FrozenInstanceError):
        start.winner = P  # type: ignore[misc]


@pytest.mark.parametrize(
    ("winners", "expected"),
    [
        ([], False),
        ([C, C], False),
        ([P, P, P], True),  # game point
        ([C, C, C], True),  # break point when the player serves
        ([P, P, P, C, C, C], False),  # deuce: nobody can win the game with one point
        ([P, P, P, C, C, C, C], True),  # advantage
    ],
)
def test_big_points(winners: list[Side], expected: bool) -> None:
    assert score_after(winners).is_big_point() is expected


def test_six_five_in_a_tiebreak_is_a_big_point() -> None:
    six_five = score_after([P, C] * 5 + [P], Score(games=Pair(4, 4)))
    assert six_five.points == Pair(6, 5)
    assert six_five.is_big_point()


def test_match_format_can_be_shorter() -> None:
    fmt = MatchFormat(games_to_win=1, tiebreak_points=3)
    one_love = score_after([P] * 4, Score(fmt))
    assert one_love.winner is None  # 1-0 is not a two-game lead
    tiebreak = score_after([C] * 4, one_love)
    assert tiebreak.in_tiebreak
    assert score_after([P] * 3, tiebreak).winner is P


@pytest.mark.parametrize("fmt", [{"games_to_win": 0}, {"tiebreak_points": 0}])
def test_match_format_is_validated(fmt: dict[str, int]) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        MatchFormat(**fmt)
