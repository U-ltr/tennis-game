"""Expected errors.

Both interfaces catch GameError and show its message to the user, so every
message here is written for a player, not for a developer.
"""

from __future__ import annotations

from pathlib import Path

from tennis_game.rules import STAMINA_CHANGE, Action, Phase


class GameError(Exception):
    """An expected error: wrong input, a forbidden move or an unusable database."""


class InvalidPlayerNameError(GameError):
    def __init__(self, name: str) -> None:
        super().__init__(f"Invalid player name '{name}': use 1-32 letters, digits, '_' or '-'.")


class PlayerNotFoundError(GameError):
    def __init__(self, name: str) -> None:
        super().__init__(f"Unknown player '{name}'. Start a match to create the player.")


class NoActiveMatchError(GameError):
    def __init__(self, name: str) -> None:
        super().__init__(f"{name} has no match in progress.")


class ActiveMatchExistsError(GameError):
    def __init__(self, name: str, match_id: int) -> None:
        super().__init__(
            f"{name} already has a match in progress (#{match_id}). Finish it or resign first."
        )


class MatchNotFoundError(GameError):
    def __init__(self, match_id: int) -> None:
        super().__init__(f"Match #{match_id} not found for this player.")


_PHASE_HINTS = {
    Phase.POINT: "you can only rest at a changeover",
    Phase.CHANGEOVER: "it's a changeover, rest first",
    Phase.FINISHED: "the match is over",
}


class ActionNotAllowedError(GameError):
    def __init__(self, action: Action, phase: Phase) -> None:
        super().__init__(f"You can't {action} now: {_PHASE_HINTS[phase]}.")


class NotEnoughStaminaError(GameError):
    def __init__(self, tactic: Action, stamina: int) -> None:
        needed = -STAMINA_CHANGE[tactic]
        super().__init__(f"Not enough stamina to {tactic}: you have {stamina}, it needs {needed}.")


class StorageError(GameError):
    def __init__(self, path: Path, reason: Exception) -> None:
        super().__init__(f"Can't use the database '{path}': {reason}.")


class CorruptedHistoryError(GameError):
    def __init__(self, match_id: int, turn_no: int) -> None:
        super().__init__(
            f"The saved history of match #{match_id} doesn't replay at turn {turn_no}: "
            "the data or the rules were changed."
        )
