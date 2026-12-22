from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Protocol

from tennis_game import rules
from tennis_game.errors import ActionNotAllowedError, NotEnoughStaminaError
from tennis_game.rules import Action, MatchFormat, Phase, Side
from tennis_game.score import Pair, Score


class RandomSource(Protocol):
    def random(self) -> float: ...


class Strategy(Protocol):
    def choose(self, state: MatchState, side: Side, options: frozenset[Action]) -> Action: ...


@dataclass(frozen=True)
class MatchState:
    fmt: MatchFormat
    first_server: Side
    score: Score
    stamina: Pair = field(default_factory=lambda: Pair(rules.MAX_STAMINA, rules.MAX_STAMINA))
    phase: Phase = Phase.POINT
    winner: Side | None = None

    @property
    def server(self) -> Side:
        games_played = self.score.games_played
        game_server = self.first_server if games_played % 2 == 0 else self.first_server.other
        if not self.score.in_tiebreak:
            return game_server
        # tiebreak serve order: A, B, B, A, A, B, B, ...
        played = self.score.points.player + self.score.points.computer
        return game_server if ((played + 1) // 2) % 2 == 0 else game_server.other

    def allowed_actions(self) -> frozenset[Action]:
        return frozenset(
            action
            for action in rules.ALLOWED_ACTIONS[self.phase]
            if action not in rules.TACTICS or rules.can_afford(self.stamina.player, action)
        )


@dataclass(frozen=True)
class Turn:
    action: Action
    computer_tactic: Action | None = None
    point_winner: Side | None = None
    win_chance: float | None = None


def new_match(rng: RandomSource, fmt: MatchFormat | None = None) -> MatchState:
    fmt = fmt or MatchFormat()
    first_server = Side.PLAYER if rng.random() < 0.5 else Side.COMPUTER
    return MatchState(fmt=fmt, first_server=first_server, score=Score(fmt))


def win_chance(state: MatchState, player_tactic: Action, computer_tactic: Action) -> float:
    serving = state.server is Side.PLAYER
    chance = rules.SERVE_WIN_CHANCE if serving else 1 - rules.SERVE_WIN_CHANCE
    chance += rules.TACTIC_BONUS[player_tactic] - rules.TACTIC_BONUS[computer_tactic]
    if state.stamina.player < rules.TIRED_BELOW:
        chance -= rules.TIRED_PENALTY
    if state.stamina.computer < rules.TIRED_BELOW:
        chance += rules.TIRED_PENALTY
    return min(max(chance, rules.MIN_WIN_CHANCE), rules.MAX_WIN_CHANCE)


def apply_action(
    state: MatchState, action: Action, rng: RandomSource, opponent: Strategy
) -> tuple[MatchState, Turn]:
    if action not in rules.ALLOWED_ACTIONS[state.phase]:
        raise ActionNotAllowedError(action, state.phase)
    if action is Action.RESIGN:
        return replace(state, phase=Phase.FINISHED, winner=Side.COMPUTER), Turn(action)
    if action is Action.REST:
        stamina = Pair(_recover(state.stamina.player), _recover(state.stamina.computer))
        return replace(state, stamina=stamina, phase=Phase.POINT), Turn(action)
    return _play_point(state, action, rng, opponent)


def _play_point(
    state: MatchState, tactic: Action, rng: RandomSource, opponent: Strategy
) -> tuple[MatchState, Turn]:
    # check everything before the random number, or the replay will differ
    if not rules.can_afford(state.stamina.player, tactic):
        raise NotEnoughStaminaError(tactic, state.stamina.player)
    options = rules.affordable_tactics(state.stamina.computer)
    computer_tactic = opponent.choose(state, Side.COMPUTER, options)
    if computer_tactic not in options:
        raise ValueError(f"the strategy chose {computer_tactic}, not one of {sorted(options)}")

    chance = win_chance(state, tactic, computer_tactic)
    point_winner = Side.PLAYER if rng.random() < chance else Side.COMPUTER
    score = state.score.point_won_by(point_winner)
    stamina = Pair(
        _spend(state.stamina.player, tactic),
        _spend(state.stamina.computer, computer_tactic),
    )
    new_state = replace(
        state,
        score=score,
        stamina=stamina,
        phase=_next_phase(state.score, score),
        winner=score.winner,
    )
    return new_state, Turn(tactic, computer_tactic, point_winner, chance)


def _spend(stamina: int, tactic: Action) -> int:
    return min(stamina + rules.STAMINA_CHANGE[tactic], rules.MAX_STAMINA)


def _recover(stamina: int) -> int:
    return min(stamina + rules.REST_RECOVERY, rules.MAX_STAMINA)


def _next_phase(before: Score, after: Score) -> Phase:
    if after.winner is not None:
        return Phase.FINISHED
    game_ended = after.games_played > before.games_played
    # change ends after games 1, 3, 5, 7
    if game_ended and after.games_played % 2 == 1:
        return Phase.CHANGEOVER
    return Phase.POINT


class Game:
    def __init__(self, seed: int, opponent: Strategy, fmt: MatchFormat | None = None) -> None:
        self._rng = random.Random(seed)
        self._opponent = opponent
        self.state = new_match(self._rng, fmt)
        self.turns: list[Turn] = []

    @classmethod
    def replay(cls, seed: int, actions: Iterable[Action], opponent: Strategy) -> Game:
        game = cls(seed, opponent)
        for action in actions:
            game.play(action)
        return game

    def play(self, action: Action) -> Turn:
        self.state, turn = apply_action(self.state, action, self._rng, self._opponent)
        self.turns.append(turn)
        return turn
