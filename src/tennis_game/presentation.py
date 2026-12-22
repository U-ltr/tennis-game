"""Plain-text views shared by the CLI and the Telegram bot.

These functions only format what the service returns. They never decide what
is allowed, so both interfaces always show the same game.
"""

from __future__ import annotations

from collections.abc import Iterator

from tennis_game.engine import MatchState
from tennis_game.rules import (
    MAX_STAMINA,
    REST_RECOVERY,
    STAMINA_CHANGE,
    Action,
    MatchFormat,
    Phase,
    Side,
)
from tennis_game.service import HistoryEntry, MatchView
from tennis_game.storage import PlayerRecord

_PLAYER_MOVES = {Action.ATTACK: "attack", Action.STEADY: "play steady", Action.SAVE: "save energy"}
_COMPUTER_MOVES = {
    Action.ATTACK: "attacks",
    Action.STEADY: "plays steady",
    Action.SAVE: "saves energy",
}


def _who(side: Side) -> str:
    return "you" if side is Side.PLAYER else "the computer"


def welcome_text(name: str) -> str:
    fmt = MatchFormat()
    return (
        f"Hi, {name}! You play one short tennis set against the computer.\n\n"
        "Each turn is one point. Choose how to play it:\n"
        f"- attack: a better chance to win the point, costs {-STAMINA_CHANGE[Action.ATTACK]}"
        " stamina\n"
        f"- steady: costs {-STAMINA_CHANGE[Action.STEADY]} stamina\n"
        f"- save energy: a worse chance, gives back {STAMINA_CHANGE[Action.SAVE]} stamina\n"
        f"Both players start with {MAX_STAMINA} stamina and rest at changeovers.\n\n"
        f"The first to {fmt.games_to_win} games with a two-game lead wins the set; "
        f"at {fmt.games_to_win}-{fmt.games_to_win} a tiebreak decides.\n\n"
        "Commands: /new, /status, /history, /matches, /help"
    )


def score_line(state: MatchState) -> str:
    games = state.score.games
    line = f"Games: you {games.player} - {games.computer} computer"
    if state.phase is Phase.FINISHED:
        return line
    if state.score.in_tiebreak:
        line += " (tiebreak)"
    return f"{line} | Points: {state.score.points_text()} | Serving: {_who(state.server)}"


def status_text(view: MatchView) -> str:
    state = view.state
    lines = [f"Match #{view.match.id}: {view.player.name} vs the computer", score_line(state)]
    if state.phase is Phase.FINISHED:
        lines.append(_result_text(view))
        return "\n".join(lines)
    lines.append(f"Stamina: you {state.stamina.player}, computer {state.stamina.computer}")
    if state.phase is Phase.CHANGEOVER:
        lines.append(f"Changeover: rest to recover {REST_RECOVERY} stamina.")
    allowed = state.allowed_actions()
    lines.append("Your options: " + ", ".join(action for action in Action if action in allowed))
    return "\n".join(lines)


def act_text(view: MatchView) -> str:
    """What the last action did, followed by the new status."""
    if view.last_entry is None:
        return status_text(view)
    return f"{turn_text(view.last_entry)}\n\n{status_text(view)}"


def turn_text(entry: HistoryEntry) -> str:
    turn = entry.turn
    if turn.action is Action.REST:
        return f"#{entry.turn_no} Changeover: both players rest."
    if turn.action is Action.RESIGN:
        return f"#{entry.turn_no} You resign."
    if turn.computer_tactic is None or turn.point_winner is None or turn.win_chance is None:
        raise ValueError(f"turn #{entry.turn_no} is a point without a result")
    return (
        f"#{entry.turn_no} You {_PLAYER_MOVES[turn.action]}, "
        f"the computer {_COMPUTER_MOVES[turn.computer_tactic]}: "
        f"point to {_who(turn.point_winner)}, your chance was {turn.win_chance:.0%}. "
        f"{_short_score(entry.state)}"
    )


def history_lines(view: MatchView, last: int | None = None) -> Iterator[str]:
    entries = view.history if last is None else view.history[-last:]
    for entry in entries:
        yield turn_text(entry)


def history_text(view: MatchView, last: int | None = None) -> str:
    header = f"Match #{view.match.id} ({view.match.status.label}), {len(view.history)} turns:"
    lines = list(history_lines(view, last)) or ["No turns yet."]
    return "\n".join([header, *lines])


def matches_text(views: list[MatchView]) -> str:
    if not views:
        return "No matches yet."
    lines = []
    for view in views:
        games = view.state.score.games
        if view.match.winner is None:
            result = "in progress"
        else:
            result = "won" if view.match.winner is Side.PLAYER else "lost"
        lines.append(
            f"#{view.match.id}  {view.match.created_at:%Y-%m-%d}  "
            f"{games.player}-{games.computer}  {result}"
        )
    return "\n".join(lines)


def players_text(players: list[PlayerRecord]) -> str:
    if not players:
        return "No players yet."
    return "\n".join(
        player.name + (" (Telegram)" if player.telegram_id is not None else "")
        for player in players
    )


def _short_score(state: MatchState) -> str:
    games = f"{state.score.games.player}-{state.score.games.computer}"
    if state.phase is Phase.FINISHED:
        return f"Final score: {games}."
    return f"Games {games}, points {state.score.points_text()}."


def _result_text(view: MatchView) -> str:
    last = view.last_entry
    if last is not None and last.turn.action is Action.RESIGN:
        return "You resigned, the computer wins the match."
    if view.state.winner is Side.PLAYER:
        return "Game, set and match: you win!"
    return "Game, set and match: the computer wins."
