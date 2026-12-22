from __future__ import annotations

import pytest

from tennis_game import rules
from tennis_game.engine import Game, MatchState, apply_action, new_match, win_chance
from tennis_game.errors import ActionNotAllowedError, NotEnoughStaminaError
from tennis_game.rules import Action, Phase, Side
from tennis_game.score import Pair
from tennis_game.simulation import play_match
from tennis_game.strategies import SmartStrategy, SteadyStrategy
from tests.helpers import COMPUTER_WINS, PLAYER_WINS, ScriptedRandom, make_state

P, C = Side.PLAYER, Side.COMPUTER


def play(state: MatchState, action: Action, *randoms: float) -> MatchState:
    """Apply an action against a computer that always plays steady."""
    new_state, _ = apply_action(state, action, ScriptedRandom(randoms), SteadyStrategy())
    return new_state


def test_coin_toss_decides_the_first_server() -> None:
    assert new_match(ScriptedRandom([0.2])).first_server is P
    assert new_match(ScriptedRandom([0.8])).first_server is C


def test_point_goes_to_the_player_when_the_random_number_is_below_the_win_chance() -> None:
    state = make_state()  # the player serves and both play steady: 62%
    assert play(state, Action.STEADY, 0.61).score.points == Pair(1, 0)
    assert play(state, Action.STEADY, 0.62).score.points == Pair(0, 1)


@pytest.mark.parametrize(
    ("tactic", "server", "expected"),
    [
        (Action.STEADY, P, 0.62),
        (Action.STEADY, C, 0.38),
        (Action.ATTACK, P, 0.74),
        (Action.SAVE, C, 0.28),
    ],
)
def test_win_chance_depends_on_the_serve_and_the_tactic(
    tactic: Action, server: Side, expected: float
) -> None:
    state = make_state(first_server=server)
    assert win_chance(state, tactic, Action.STEADY) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("computer_tactic", "expected"),
    [(Action.ATTACK, 0.50), (Action.STEADY, 0.62), (Action.SAVE, 0.72)],
)
def test_the_computers_tactic_counts_against_the_player(
    computer_tactic: Action, expected: float
) -> None:
    assert win_chance(make_state(), Action.STEADY, computer_tactic) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("stamina", "expected"),
    [
        ((20, 20), 0.62),  # nobody is tired yet
        ((19, 100), 0.54),  # the player is tired
        ((100, 19), 0.70),  # the computer is tired
    ],
)
def test_a_tired_side_loses_win_chance(stamina: tuple[int, int], expected: float) -> None:
    state = make_state(stamina=stamina)
    assert win_chance(state, Action.STEADY, Action.STEADY) == pytest.approx(expected)


def test_win_chance_never_leaves_its_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules, "SERVE_WIN_CHANCE", 0.99)
    assert win_chance(make_state(), Action.ATTACK, Action.SAVE) == rules.MAX_WIN_CHANCE
    receiving = make_state(first_server=C)
    assert win_chance(receiving, Action.SAVE, Action.ATTACK) == rules.MIN_WIN_CHANCE


def test_attack_without_enough_stamina_is_rejected() -> None:
    state = make_state(stamina=(11, 100))
    with pytest.raises(NotEnoughStaminaError, match="you have 11, it needs 12"):
        play(state, Action.ATTACK)  # no random number needed: it fails before the draw
    assert state.stamina == Pair(11, 100)  # the old state is untouched


def test_an_exhausted_player_can_only_save_energy_or_resign() -> None:
    exhausted = make_state(stamina=(1, 100))
    assert exhausted.allowed_actions() == {Action.SAVE, Action.RESIGN}


def test_tactics_change_stamina() -> None:
    state = make_state(stamina=(50, 50))
    assert play(state, Action.ATTACK, PLAYER_WINS).stamina == Pair(38, 48)
    assert play(state, Action.SAVE, PLAYER_WINS).stamina == Pair(58, 48)


def test_stamina_never_goes_above_the_maximum() -> None:
    assert play(make_state(), Action.SAVE, PLAYER_WINS).stamina.player == rules.MAX_STAMINA


def test_changeover_after_the_first_game() -> None:
    after = play(make_state(points=(3, 0)), Action.STEADY, PLAYER_WINS)
    assert after.score.games == Pair(1, 0)
    assert after.phase is Phase.CHANGEOVER
    assert after.allowed_actions() == {Action.REST, Action.RESIGN}


def test_no_changeover_after_the_second_game() -> None:
    after = play(make_state(games=(1, 0), points=(3, 0)), Action.STEADY, PLAYER_WINS)
    assert after.phase is Phase.POINT


def test_tactics_are_rejected_at_a_changeover() -> None:
    state = make_state(games=(1, 0), phase=Phase.CHANGEOVER)
    with pytest.raises(ActionNotAllowedError, match="rest first"):
        play(state, Action.ATTACK)


def test_rest_is_only_allowed_at_a_changeover() -> None:
    with pytest.raises(ActionNotAllowedError, match="only rest at a changeover"):
        play(make_state(), Action.REST)


def test_rest_recovers_both_players_up_to_the_maximum() -> None:
    state = make_state(games=(1, 0), stamina=(30, 90), phase=Phase.CHANGEOVER)
    after = play(state, Action.REST)
    assert after.stamina == Pair(50, 100)
    assert after.phase is Phase.POINT


def test_resigning_ends_the_match() -> None:
    after = play(make_state(), Action.RESIGN)
    assert after.phase is Phase.FINISHED
    assert after.winner is C


def test_winning_the_last_point_ends_the_match() -> None:
    after = play(make_state(games=(3, 1), points=(3, 0)), Action.STEADY, PLAYER_WINS)
    assert after.phase is Phase.FINISHED
    assert after.winner is P


def test_nothing_is_allowed_after_the_match() -> None:
    finished = play(make_state(), Action.RESIGN)
    assert finished.allowed_actions() == frozenset()
    for action in Action:
        with pytest.raises(ActionNotAllowedError, match="the match is over"):
            play(finished, action)


@pytest.mark.parametrize(
    ("games", "server"),
    [((0, 0), P), ((1, 0), C), ((1, 1), P), ((2, 1), C), ((3, 3), P)],
)
def test_serve_changes_after_every_game(games: tuple[int, int], server: Side) -> None:
    assert make_state(games=games, first_server=P).server is server


def test_tiebreak_serve_order() -> None:
    # The player served the first game, so after eight games it is the player's turn again.
    state = make_state(games=(4, 4), first_server=P)
    servers = []
    for point in range(8):
        servers.append(state.server)
        # Alternate the winners so that the tiebreak doesn't end.
        state = play(state, Action.STEADY, PLAYER_WINS if point % 2 == 0 else COMPUTER_WINS)
    assert servers == [P, C, C, P, P, C, C, P]


def test_a_match_replays_from_its_seed_and_actions() -> None:
    original = play_match(SmartStrategy(), SmartStrategy(), seed=7)
    actions = [turn.action for turn in original.turns]
    replayed = Game.replay(7, actions, SmartStrategy())
    assert replayed.state == original.state
    assert replayed.turns == original.turns


def test_a_rejected_action_changes_nothing() -> None:
    game = Game(seed=3, opponent=SmartStrategy())
    before = game.state
    with pytest.raises(ActionNotAllowedError):
        game.play(Action.REST)
    assert game.state is before
    assert game.turns == []
    # The rejected action did not use a random number, so the match goes on
    # exactly as if it had never happened.
    game.play(Action.STEADY)
    assert game.state == Game.replay(3, [Action.STEADY], SmartStrategy()).state


def test_games_do_not_share_their_turn_lists() -> None:
    first = Game(1, SteadyStrategy())
    second = Game(1, SteadyStrategy())
    first.play(Action.STEADY)
    assert len(first.turns) == 1
    assert second.turns == []


def test_the_computer_strategy_must_choose_an_affordable_tactic() -> None:
    class AlwaysAttack:
        def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action:
            return Action.ATTACK

    state = make_state(stamina=(100, 0))
    with pytest.raises(ValueError, match="the strategy chose attack"):
        apply_action(state, Action.STEADY, ScriptedRandom([]), AlwaysAttack())
