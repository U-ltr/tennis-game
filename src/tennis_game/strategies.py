from __future__ import annotations

from tennis_game.engine import MatchState
from tennis_game.rules import Action, Side


class SteadyStrategy:
    def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action:
        return Action.STEADY if Action.STEADY in options else Action.SAVE


class AggressiveStrategy:
    def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action:
        return Action.ATTACK if Action.ATTACK in options else Action.SAVE


class SmartStrategy:
    def __init__(self, save_below: int = 40) -> None:
        self.save_below = save_below

    def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action:
        if state.score.is_big_point() and Action.ATTACK in options:
            return Action.ATTACK
        if state.stamina.of(side) < self.save_below or Action.STEADY not in options:
            return Action.SAVE
        return Action.STEADY
