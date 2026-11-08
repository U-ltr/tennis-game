"""Game rules: sides, actions, phases and the numbers that balance the game.

Everything that decides what is allowed lives here, so the engine, the CLI and
the bot all read the same rules.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class Side(StrEnum):
    PLAYER = "player"
    COMPUTER = "computer"

    @property
    def other(self) -> Side:
        return Side.COMPUTER if self is Side.PLAYER else Side.PLAYER


class Action(StrEnum):
    ATTACK = "attack"
    STEADY = "steady"
    SAVE = "save"
    REST = "rest"
    RESIGN = "resign"


class Phase(StrEnum):
    POINT = "point"  # the next point is about to be played
    CHANGEOVER = "changeover"  # players change ends and rest
    FINISHED = "finished"  # the match is over, nothing is allowed


# Tactics are the actions that play a point.
TACTICS: Final = frozenset({Action.ATTACK, Action.STEADY, Action.SAVE})

ALLOWED_ACTIONS: Final[Mapping[Phase, frozenset[Action]]] = MappingProxyType(
    {
        Phase.POINT: TACTICS | {Action.RESIGN},
        Phase.CHANGEOVER: frozenset({Action.REST, Action.RESIGN}),
        Phase.FINISHED: frozenset(),
    }
)

MAX_STAMINA: Final = 100

# How one point played with a tactic changes stamina. A tactic is only possible
# when stamina stays at zero or above, so stamina never becomes negative.
STAMINA_CHANGE: Final[Mapping[Action, int]] = MappingProxyType(
    {Action.ATTACK: -12, Action.STEADY: -2, Action.SAVE: +8}
)
REST_RECOVERY: Final = 20  # both players recover this much at a changeover

# The server wins 62% of points when both players play steady.
SERVE_WIN_CHANCE: Final = 0.62
TACTIC_BONUS: Final[Mapping[Action, float]] = MappingProxyType(
    {Action.ATTACK: 0.12, Action.STEADY: 0.0, Action.SAVE: -0.10}
)
TIRED_BELOW: Final = 20  # with less stamina than this a player is tired...
TIRED_PENALTY: Final = 0.08  # ...and loses this much chance to win a point
MIN_WIN_CHANCE: Final = 0.05
MAX_WIN_CHANCE: Final = 0.95


@dataclass(frozen=True)
class MatchFormat:
    """One short set: the first to `games_to_win` games with a two-game lead wins.

    At `games_to_win` games all, a tiebreak to `tiebreak_points` (also won by two
    points) decides the set.
    """

    games_to_win: int = 4
    tiebreak_points: int = 7

    def __post_init__(self) -> None:
        if self.games_to_win < 1:
            raise ValueError("games_to_win must be at least 1")
        if self.tiebreak_points < 1:
            raise ValueError("tiebreak_points must be at least 1")


def can_afford(stamina: int, tactic: Action) -> bool:
    return stamina + STAMINA_CHANGE[tactic] >= 0


def affordable_tactics(stamina: int) -> frozenset[Action]:
    return frozenset(tactic for tactic in TACTICS if can_afford(stamina, tactic))
