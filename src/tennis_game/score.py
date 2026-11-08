"""Tennis scoring for one short set. No randomness and no game logic here."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from tennis_game.rules import MatchFormat, Side

POINTS_TO_WIN_GAME = 4
POINT_NAMES = ("0", "15", "30", "40")


@dataclass(frozen=True)
class Pair:
    """Two counters, one per side.

    It is immutable: every change returns a new Pair, so two states can safely
    share the same object.
    """

    player: int = 0
    computer: int = 0

    def of(self, side: Side) -> int:
        return self.player if side is Side.PLAYER else self.computer

    def add(self, side: Side, amount: int = 1) -> Pair:
        if side is Side.PLAYER:
            return Pair(self.player + amount, self.computer)
        return Pair(self.player, self.computer + amount)


@dataclass(frozen=True)
class Score:
    fmt: MatchFormat = field(default_factory=MatchFormat)
    games: Pair = field(default_factory=Pair)
    points: Pair = field(default_factory=Pair)  # points in the current game, or in the tiebreak
    winner: Side | None = None

    @property
    def games_played(self) -> int:
        return self.games.player + self.games.computer

    @property
    def in_tiebreak(self) -> bool:
        n = self.fmt.games_to_win
        return self.winner is None and self.games == Pair(n, n)

    @property
    def points_to_win(self) -> int:
        return self.fmt.tiebreak_points if self.in_tiebreak else POINTS_TO_WIN_GAME

    def point_won_by(self, side: Side) -> Score:
        if self.winner is not None:
            raise ValueError("the set is already finished")
        points = self.points.add(side)
        if self._wins(points, side):
            return self._game_won_by(side)
        return replace(self, points=points)

    def is_big_point(self) -> bool:
        """True when the next point can win the game (or the tiebreak) for either side."""
        return any(self._wins(self.points.add(side), side) for side in Side)

    def points_text(self) -> str:
        """Points of the current game, the player's first: '30-15', '40-40', 'AD-40'."""
        mine, theirs = self.points.player, self.points.computer
        if self.in_tiebreak:
            return f"{mine}-{theirs}"
        if mine >= 3 and theirs >= 3:
            if mine == theirs:
                return "40-40"
            return "AD-40" if mine > theirs else "40-AD"
        return f"{POINT_NAMES[mine]}-{POINT_NAMES[theirs]}"

    def _wins(self, points: Pair, side: Side) -> bool:
        lead = points.of(side) - points.of(side.other)
        return points.of(side) >= self.points_to_win and lead >= 2

    def _game_won_by(self, side: Side) -> Score:
        games = self.games.add(side)
        lead = games.of(side) - games.of(side.other)
        # Winning the tiebreak counts as winning a game and always ends the set.
        set_won = self.in_tiebreak or (games.of(side) >= self.fmt.games_to_win and lead >= 2)
        return Score(self.fmt, games, Pair(), winner=side if set_won else None)
