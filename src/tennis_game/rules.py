from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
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
    POINT = "point"
    CHANGEOVER = "changeover"
    FINISHED = "finished"


TACTICS: Final = frozenset({Action.ATTACK, Action.STEADY, Action.SAVE})

ALLOWED_ACTIONS: Final[dict[Phase, frozenset[Action]]] = {
    Phase.POINT: TACTICS | {Action.RESIGN},
    Phase.CHANGEOVER: frozenset({Action.REST, Action.RESIGN}),
    Phase.FINISHED: frozenset(),
}

MAX_STAMINA: Final = 100

STAMINA_CHANGE: Final = {Action.ATTACK: -12, Action.STEADY: -2, Action.SAVE: 8}
REST_RECOVERY: Final = 20

# for the server, when both play steady
SERVE_WIN_CHANCE: Final = 0.62
TACTIC_BONUS: Final = {Action.ATTACK: 0.12, Action.STEADY: 0.0, Action.SAVE: -0.10}
TIRED_BELOW: Final = 20
TIRED_PENALTY: Final = 0.08
MIN_WIN_CHANCE: Final = 0.05
MAX_WIN_CHANCE: Final = 0.95


@dataclass(frozen=True)
class MatchFormat:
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
