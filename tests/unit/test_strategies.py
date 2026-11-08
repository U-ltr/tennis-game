from __future__ import annotations

import pytest

from tennis_game.engine import Strategy
from tennis_game.rules import TACTICS, Action, Side, affordable_tactics
from tennis_game.simulation import win_rate
from tennis_game.strategies import AggressiveStrategy, SmartStrategy, SteadyStrategy
from tests.helpers import make_state

C = Side.COMPUTER


def test_smart_attacks_on_a_game_point() -> None:
    state = make_state(points=(1, 3))
    assert SmartStrategy().choose(state, C, TACTICS) is Action.ATTACK


def test_smart_saves_energy_when_tired() -> None:
    state = make_state(stamina=(100, 30))
    assert SmartStrategy().choose(state, C, TACTICS) is Action.SAVE


def test_smart_plays_steady_on_ordinary_points() -> None:
    assert SmartStrategy().choose(make_state(), C, TACTICS) is Action.STEADY


def test_smart_does_not_attack_without_stamina() -> None:
    state = make_state(points=(1, 3), stamina=(100, 5))
    assert SmartStrategy().choose(state, C, affordable_tactics(5)) is Action.SAVE


@pytest.mark.parametrize("strategy", [SteadyStrategy(), AggressiveStrategy(), SmartStrategy()])
@pytest.mark.parametrize("stamina", [0, 1, 2, 11, 12, 50, 100])
def test_strategies_only_choose_from_their_options(strategy: Strategy, stamina: int) -> None:
    options = affordable_tactics(stamina)
    state = make_state(points=(3, 2), stamina=(100, stamina))
    assert strategy.choose(state, C, options) in options


def test_choices_matter() -> None:
    """A sensible plan wins more often than always doing the same thing."""
    assert win_rate(SmartStrategy(), SteadyStrategy(), matches=500) > 0.5
    assert win_rate(SmartStrategy(), AggressiveStrategy(), matches=500) > 0.7
