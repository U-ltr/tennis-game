"""Helpers shared by the tests."""

from __future__ import annotations

from collections.abc import Iterable

from tennis_game.engine import MatchState
from tennis_game.rules import MatchFormat, Phase, Side
from tennis_game.score import Pair, Score

# random() returns a number in [0, 1); the player wins a point when it is below
# the win chance, and every win chance lies between 0.05 and 0.95.
PLAYER_WINS = 0.0
COMPUTER_WINS = 0.999


class ScriptedRandom:
    """A random source that returns prepared numbers, so the test decides every outcome."""

    def __init__(self, values: Iterable[float]) -> None:
        self._values = iter(values)

    def random(self) -> float:
        try:
            return next(self._values)
        except StopIteration:
            raise AssertionError("the test did not prepare enough random numbers") from None


def make_state(
    *,
    games: tuple[int, int] = (0, 0),
    points: tuple[int, int] = (0, 0),
    stamina: tuple[int, int] = (100, 100),
    first_server: Side = Side.PLAYER,
    phase: Phase = Phase.POINT,
    fmt: MatchFormat | None = None,
) -> MatchState:
    fmt = fmt or MatchFormat()
    return MatchState(
        fmt=fmt,
        first_server=first_server,
        score=Score(fmt, Pair(*games), Pair(*points)),
        stamina=Pair(*stamina),
        phase=phase,
    )


def score_after(winners: Iterable[Side], score: Score | None = None) -> Score:
    """Play points with the given winners, starting from `score` or from 0-0."""
    score = score or Score()
    for side in winners:
        score = score.point_won_by(side)
    return score
