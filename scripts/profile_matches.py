"""Profile the slowest everyday command: listing all matches of a player.

Every match is rebuilt from its seed and saved actions, so `tennis matches`
replays the whole history of the player. This script fills a temporary
database with simulated matches and measures that command.

    uv run python scripts/profile_matches.py --matches 1000
    uv run python scripts/profile_matches.py --matches 1000 --profile
"""

from __future__ import annotations

import argparse
import cProfile
import pstats
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from tennis_game.rules import MatchFormat
from tennis_game.service import GameService
from tennis_game.simulation import simulate
from tennis_game.storage import GameStorage
from tennis_game.strategies import SmartStrategy

PLAYER = "profiler"
NOW = datetime(2026, 11, 8, tzinfo=UTC)


def fill_database(storage: GameStorage, matches: int) -> int:
    """Save `matches` finished matches for one player and return the number of turns."""
    turns = 0
    with storage.transaction():
        player = storage.add_player(PLAYER, NOW)
        games = simulate(SmartStrategy(), SmartStrategy(), matches)
        for seed, game in enumerate(games):
            match = storage.add_match(player.id, seed, MatchFormat(), NOW)
            for turn_no, turn in enumerate(game.turns, start=1):
                storage.add_turn(match.id, turn_no, turn, NOW)
            assert game.state.winner is not None
            storage.finish_match(match.id, game.state.winner, NOW)
            turns += len(game.turns)
    return turns


def main() -> None:
    parser = argparse.ArgumentParser(description="Profile `tennis matches` on a big history.")
    parser.add_argument("--matches", type=int, default=1000, help="matches in the history")
    parser.add_argument("--profile", action="store_true", help="also print a cProfile report")
    parser.add_argument("--top", type=int, default=15, help="functions in the report")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as folder, GameStorage(Path(folder) / "p.db") as storage:
        storage.init_schema()
        turns = fill_database(storage, args.matches)
        service = GameService(storage)

        started = time.perf_counter()
        views = service.matches(PLAYER)
        elapsed = time.perf_counter() - started
        print(
            f"{len(views)} matches, {turns} turns: listed in {elapsed:.3f} s "
            f"({elapsed / turns * 1_000_000:.1f} µs per turn)"
        )

        if args.profile:
            profiler = cProfile.Profile()
            with profiler:
                service.matches(PLAYER)
            stats = pstats.Stats(profiler).strip_dirs().sort_stats("tottime")
            stats.print_stats(args.top)


if __name__ == "__main__":
    main()
