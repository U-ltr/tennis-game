"""Command-line interface. Run `tennis --help` to see the commands."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from tennis_game import presentation
from tennis_game.config import ConfigError, Settings
from tennis_game.demo import load_demo_data
from tennis_game.errors import GameError
from tennis_game.logging_setup import configure_logging
from tennis_game.rules import Action
from tennis_game.service import GameService
from tennis_game.storage import GameStorage

logger = logging.getLogger(__name__)

MAX_SEED = 2**63 - 1  # the largest integer SQLite can store


def seed_value(text: str) -> int:
    """argparse type for --seed: a whole number that fits into SQLite."""
    try:
        seed = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a whole number") from None
    if not 0 <= seed <= MAX_SEED:
        raise argparse.ArgumentTypeError(f"must be between 0 and {MAX_SEED}")
    return seed


def positive_int(text: str) -> int:
    """argparse type for ids and counts."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a whole number") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tennis",
        description="Play a short tennis set against the computer, one point at a time.",
    )
    parser.add_argument(
        "--db", type=Path, help="SQLite database file (default: $TENNIS_DB_PATH or data/tennis.db)"
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    # Shared by every command that works with one player.
    player = argparse.ArgumentParser(add_help=False)
    player.add_argument("-p", "--player", required=True, help="player name")

    init = commands.add_parser("init", help="create the database")
    init.add_argument("--demo", action="store_true", help="also load demonstration data")

    new = commands.add_parser("new", parents=[player], help="start a new match")
    new.add_argument("--seed", type=seed_value, help="fix the random seed to get the same match")

    commands.add_parser("status", parents=[player], help="show the current match")

    act = commands.add_parser("act", parents=[player], help="play your next move")
    act.add_argument("action", choices=[action.value for action in Action], help="what to do")

    history = commands.add_parser("history", parents=[player], help="show the turns of a match")
    history.add_argument("--match", type=positive_int, help="match id (default: the latest)")
    history.add_argument("--last", type=positive_int, help="show only the last N turns")

    commands.add_parser("matches", parents=[player], help="list the player's matches")
    commands.add_parser("players", help="list all players")
    return parser


def run(args: argparse.Namespace, service: GameService, db_path: Path) -> str:
    """Run one command and return the text to print."""
    match args.command:
        case "init":
            lines = [f"Database is ready: {db_path}"]
            if args.demo:
                lines.extend(load_demo_data(service))
            return "\n".join(lines)
        case "new":
            return presentation.status_text(service.start_match(args.player, args.seed))
        case "status":
            return presentation.status_text(service.current_match(args.player))
        case "act":
            return presentation.act_text(service.act(args.player, Action(args.action)))
        case "history":
            view = service.history(args.player, args.match)
            return presentation.history_text(view, args.last)
        case "matches":
            return presentation.matches_text(service.matches(args.player))
        case "players":
            return presentation.players_text(service.players())
    raise AssertionError(f"unknown command {args.command}")  # argparse rejects these earlier


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = Settings.from_env()
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    configure_logging(settings.log_level, settings.log_file)
    db_path = args.db or settings.db_path
    try:
        with GameStorage(db_path) as storage:
            storage.init_schema()
            output = run(args, GameService(storage), db_path)
    except GameError as error:
        logger.info("Command %s rejected: %s", args.command, error)
        print(f"error: {error}", file=sys.stderr)
        return 1
    except Exception:
        logger.exception("Command %s failed", args.command)
        print(f"error: unexpected failure, details are in {settings.log_file}", file=sys.stderr)
        return 1
    print(output)
    return 0
