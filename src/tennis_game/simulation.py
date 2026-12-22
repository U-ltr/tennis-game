from __future__ import annotations

from collections.abc import Iterator

from tennis_game import rules
from tennis_game.engine import Game, MatchState, Strategy
from tennis_game.rules import Action, Phase, Side


def choose_action(state: MatchState, strategy: Strategy) -> Action:
    if state.phase is Phase.CHANGEOVER:
        return Action.REST
    return strategy.choose(state, Side.PLAYER, rules.affordable_tactics(state.stamina.player))


def play_match(player: Strategy, computer: Strategy, seed: int) -> Game:
    game = Game(seed, computer)
    while game.state.phase is not Phase.FINISHED:
        game.play(choose_action(game.state, player))
    return game


def simulate(player: Strategy, computer: Strategy, matches: int) -> Iterator[Game]:
    for seed in range(matches):
        yield play_match(player, computer, seed)


def win_rate(player: Strategy, computer: Strategy, matches: int) -> float:
    if matches < 1:
        raise ValueError("matches must be at least 1")
    games = simulate(player, computer, matches)
    wins = sum(1 for game in games if game.state.winner is Side.PLAYER)
    return wins / matches
