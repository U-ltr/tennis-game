"""Property-based tests: Hypothesis plays thousands of random but legal matches.

Whatever the player does, the rules below must always hold.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tennis_game.engine import Game, MatchState
from tennis_game.errors import GameError
from tennis_game.rules import MAX_STAMINA, Action, Phase
from tennis_game.strategies import SmartStrategy


def check_invariants(state: MatchState) -> None:
    n = state.fmt.games_to_win
    assert 0 <= state.stamina.player <= MAX_STAMINA
    assert 0 <= state.stamina.computer <= MAX_STAMINA
    assert state.score.games.player <= n + 1
    assert state.score.games.computer <= n + 1
    assert (state.phase is Phase.FINISHED) == (state.winner is not None)
    if state.phase is Phase.FINISHED:
        assert state.allowed_actions() == frozenset()
    else:
        assert Action.RESIGN in state.allowed_actions()


@settings(max_examples=150, deadline=None)
@given(
    seed=st.integers(min_value=0, max_value=2**32),
    choices=st.lists(st.integers(min_value=0, max_value=99), max_size=150),
)
def test_any_legal_sequence_keeps_the_rules(seed: int, choices: list[int]) -> None:
    game = Game(seed, SmartStrategy())
    played: list[Action] = []
    for choice in choices:
        allowed = [action for action in Action if action in game.state.allowed_actions()]
        if not allowed:
            break
        # Resign only rarely, otherwise most generated matches would be very short.
        if choice == 0 or allowed == [Action.RESIGN]:
            action = Action.RESIGN
        else:
            options = [action for action in allowed if action is not Action.RESIGN]
            action = options[choice % len(options)]

        for forbidden in set(Action) - set(allowed):
            before = game.state
            with pytest.raises(GameError):
                game.play(forbidden)
            assert game.state is before

        game.play(action)
        played.append(action)
        check_invariants(game.state)

    # The match is fully defined by its seed and the actions.
    assert Game.replay(seed, played, SmartStrategy()).state == game.state
