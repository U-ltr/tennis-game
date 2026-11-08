"""Bot-against-bot matches, used to balance the rules and to profile the engine."""

from __future__ import annotations

from collections.abc import Iterator

from tennis_game import rules
from tennis_game.engine import Game, MatchState, Strategy
from tennis_game.rules import Action, MatchFormat, Phase, Side


def choose_action(state: MatchState, strategy: Strategy) -> Action:
    """The player's action when a strategy plays for them: rest at changeovers, else a tactic."""
    if state.phase is Phase.CHANGEOVER:
        return Action.REST
    return strategy.choose(state, Side.PLAYER, rules.affordable_tactics(state.stamina.player))


def play_match(
    player: Strategy, computer: Strategy, seed: int, fmt: MatchFormat | None = None
) -> Game:
    game = Game(seed, computer, fmt)
    while game.state.phase is not Phase.FINISHED:
        game.play(choose_action(game.state, player))
    return game


def simulate(
    player: Strategy,
    computer: Strategy,
    matches: int,
    first_seed: int = 0,
    fmt: MatchFormat | None = None,
) -> Iterator[Game]:
    """Play matches with consecutive seeds.

    It is a generator: each match is created only when the caller asks for it,
    so thousands of matches never sit in memory at the same time.
    """
    for seed in range(first_seed, first_seed + matches):
        yield play_match(player, computer, seed, fmt)


def win_rate(
    player: Strategy,
    computer: Strategy,
    matches: int,
    first_seed: int = 0,
    fmt: MatchFormat | None = None,
) -> float:
    if matches < 1:
        raise ValueError("matches must be at least 1")
    games = simulate(player, computer, matches, first_seed, fmt)
    wins = sum(1 for game in games if game.state.winner is Side.PLAYER)
    return wins / matches
