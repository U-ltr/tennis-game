"""Demonstration data, so there is something to look at right after setup."""

from __future__ import annotations

from tennis_game.rules import Phase
from tennis_game.service import GameService, MatchView
from tennis_game.simulation import choose_action
from tennis_game.strategies import SmartStrategy

# (player, seed, turns to play); None means play the match to the end.
DEMO_PLAYERS: tuple[tuple[str, int, int | None], ...] = (
    ("alice", 1001, None),
    ("bob", 2002, 15),
)


def load_demo_data(service: GameService) -> list[str]:
    """Create 'alice' with a finished match and 'bob' with a match in progress.

    Players that already exist are skipped, so it is safe to run this twice.
    """
    existing = {player.name for player in service.players()}
    lines = []
    for name, seed, turns in DEMO_PLAYERS:
        if name in existing:
            lines.append(f"Demo player {name} already exists, skipped.")
            continue
        view = _play(service, name, seed, turns)
        games = view.state.score.games
        lines.append(
            f"Demo player {name}: match #{view.match.id}, {len(view.history)} turns, "
            f"games {games.player}-{games.computer}, {view.match.status.label}."
        )
    return lines


def _play(service: GameService, name: str, seed: int, turns: int | None) -> MatchView:
    strategy = SmartStrategy()
    view = service.start_match(name, seed)
    while view.state.phase is not Phase.FINISHED and (turns is None or len(view.history) < turns):
        view = service.act(name, choose_action(view.state, strategy))
    return view
