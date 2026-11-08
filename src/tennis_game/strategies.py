"""Strategies choose a tactic for one side.

The computer opponent uses one of them, and simulations use them for both
sides. None of them inherits from Strategy: a matching choose() method is
enough for the Protocol.
"""

from __future__ import annotations

from tennis_game.engine import MatchState
from tennis_game.rules import Action, Side


class SteadyStrategy:
    """Always plays steady and saves energy only when it has to."""

    def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action:
        return Action.STEADY if Action.STEADY in options else Action.SAVE


class AggressiveStrategy:
    """Attacks whenever it can afford it, otherwise saves energy for the next attack."""

    def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action:
        return Action.ATTACK if Action.ATTACK in options else Action.SAVE


class SmartStrategy:
    """Attacks on points that can decide a game and saves energy when tired."""

    def __init__(self, save_below: int = 40) -> None:
        self.save_below = save_below

    def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action:
        if state.score.is_big_point() and Action.ATTACK in options:
            return Action.ATTACK
        if state.stamina.of(side) < self.save_below or Action.STEADY not in options:
            return Action.SAVE
        return Action.STEADY
