"""Application service: the operations both interfaces call.

The CLI and the Telegram bot never touch the engine or SQL directly; they call
these methods. That is why a match started in one interface can be continued
in the other.
"""

from __future__ import annotations

import logging
import re
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from tennis_game.engine import Game, MatchState, Strategy, Turn
from tennis_game.errors import (
    ActiveMatchExistsError,
    CorruptedHistoryError,
    GameError,
    InvalidPlayerNameError,
    MatchNotFoundError,
    NoActiveMatchError,
    PlayerNotFoundError,
)
from tennis_game.rules import Action, MatchFormat
from tennis_game.storage import GameStorage, MatchRecord, PlayerRecord, TurnRecord
from tennis_game.strategies import SmartStrategy

logger = logging.getLogger(__name__)

NAME_PATTERN = re.compile(r"[a-z0-9_-]{1,32}")


@dataclass(frozen=True)
class HistoryEntry:
    turn_no: int
    turn: Turn
    state: MatchState  # the state right after this turn


@dataclass(frozen=True)
class MatchView:
    """Everything an interface needs to show one match."""

    player: PlayerRecord
    match: MatchRecord
    state: MatchState
    history: tuple[HistoryEntry, ...]

    @property
    def last_entry(self) -> HistoryEntry | None:
        return self.history[-1] if self.history else None


def normalize_name(name: str) -> str:
    normalized = name.strip().lower()
    if not NAME_PATTERN.fullmatch(normalized):
        raise InvalidPlayerNameError(name)
    return normalized


def _new_seed() -> int:
    return secrets.randbelow(2**31)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class GameService:
    def __init__(
        self,
        storage: GameStorage,
        *,
        opponent: Strategy | None = None,
        fmt: MatchFormat | None = None,
        new_seed: Callable[[], int] = _new_seed,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._storage = storage
        self._opponent = opponent or SmartStrategy()
        self._fmt = fmt or MatchFormat()
        self._new_seed = new_seed
        self._clock = clock

    # Players

    def players(self) -> list[PlayerRecord]:
        return self._storage.list_players()

    def telegram_player(self, telegram_id: int, username: str | None) -> PlayerRecord:
        """Find the player of a Telegram user, creating one on the first visit."""
        with self._storage.transaction():
            player = self._storage.find_player_by_telegram_id(telegram_id)
            if player is not None:
                return player
            name = f"tg{telegram_id}"
            if username:
                candidate = username.lower()
                if NAME_PATTERN.fullmatch(candidate) and not self._storage.find_player(candidate):
                    name = candidate
            player = self._storage.add_player(name, self._clock(), telegram_id=telegram_id)
        logger.info("New Telegram player %s", player.name)
        return player

    # Matches

    def start_match(self, player_name: str, seed: int | None = None) -> MatchView:
        name = normalize_name(player_name)
        with self._storage.transaction():
            player = self._storage.find_player(name)
            if player is None:
                player = self._storage.add_player(name, self._clock())
            active = self._storage.active_match(player.id)
            if active is not None:
                raise ActiveMatchExistsError(name, active.id)
            if seed is None:
                seed = self._new_seed()
            match = self._storage.add_match(player.id, seed, self._fmt, self._clock())
        logger.info("Match %d started for %s with seed %d", match.id, name, seed)
        return self._view(player, match, [])

    def current_match(self, player_name: str) -> MatchView:
        player = self._find_player(player_name)
        match = self._storage.active_match(player.id)
        if match is None:
            raise NoActiveMatchError(player.name)
        return self._view(player, match, self._storage.list_turns(match.id))

    def act(self, player_name: str, action: Action) -> MatchView:
        """Play one action in the player's current match and save the turn."""
        with self._storage.transaction():
            player = self._find_player(player_name)
            match = self._storage.active_match(player.id)
            if match is None:
                raise NoActiveMatchError(player.name)
            game, history = self._replay(match, self._storage.list_turns(match.id))
            turn = game.play(action)
            turn_no = len(history) + 1
            self._storage.add_turn(match.id, turn_no, turn, self._clock())
            history.append(HistoryEntry(turn_no, turn, game.state))
            if game.state.winner is not None:
                match = self._storage.finish_match(match.id, game.state.winner, self._clock())
        logger.info("Match %d turn %d: %s", match.id, turn_no, action)
        if game.state.winner is not None:
            logger.info("Match %d won by %s", match.id, game.state.winner)
        return MatchView(player, match, game.state, tuple(history))

    def history(self, player_name: str, match_id: int | None = None) -> MatchView:
        """A match with all its turns: the given one, or the player's latest."""
        player = self._find_player(player_name)
        if match_id is None:
            match = self._storage.latest_match(player.id)
            if match is None:
                raise NoActiveMatchError(player.name)
        else:
            match = self._storage.get_match(match_id)
            if match is None or match.player_id != player.id:
                raise MatchNotFoundError(match_id)
        return self._view(player, match, self._storage.list_turns(match.id))

    def matches(self, player_name: str) -> list[MatchView]:
        player = self._find_player(player_name)
        return [
            self._view(player, match, self._storage.list_turns(match.id))
            for match in self._storage.list_matches(player.id)
        ]

    # Helpers

    def _find_player(self, player_name: str) -> PlayerRecord:
        name = normalize_name(player_name)
        player = self._storage.find_player(name)
        if player is None:
            raise PlayerNotFoundError(name)
        return player

    def _view(
        self, player: PlayerRecord, match: MatchRecord, records: Sequence[TurnRecord]
    ) -> MatchView:
        game, history = self._replay(match, records)
        return MatchView(player, match, game.state, tuple(history))

    def _replay(
        self, match: MatchRecord, records: Sequence[TurnRecord]
    ) -> tuple[Game, list[HistoryEntry]]:
        """Rebuild the match from the saved actions and check every saved result."""
        game = Game(match.seed, self._opponent, match.fmt)
        history: list[HistoryEntry] = []
        for record in records:
            try:
                turn = game.play(record.turn.action)
            except GameError as error:
                logger.error("Match %d can't replay turn %d", match.id, record.turn_no)
                raise CorruptedHistoryError(match.id, record.turn_no) from error
            if turn != record.turn:
                logger.error(
                    "Match %d turn %d differs from the saved one", match.id, record.turn_no
                )
                raise CorruptedHistoryError(match.id, record.turn_no)
            history.append(HistoryEntry(record.turn_no, turn, game.state))
        return game, history
