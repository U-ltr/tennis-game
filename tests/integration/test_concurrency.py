from __future__ import annotations

import threading
from pathlib import Path

from tennis_game.rules import Action
from tennis_game.service import GameService
from tennis_game.storage import GameStorage

MOVES = 4  # four points can't finish a game early enough to forbid saving energy


def test_simultaneous_moves_are_saved_one_after_another(db_path: Path) -> None:
    """The CLI and the bot may act at the same moment, each with its own connection.

    Every move must still be saved, each with its own turn number.
    """
    with GameStorage(db_path) as storage:
        storage.init_schema()
        GameService(storage).start_match("nik", seed=11)

    start = threading.Barrier(MOVES)
    errors: list[Exception] = []

    def move() -> None:
        with GameStorage(db_path, timeout=10) as storage:
            service = GameService(storage)
            start.wait()  # all threads call act() at the same moment
            try:
                service.act("nik", Action.SAVE)
            except Exception as error:
                errors.append(error)

    threads = [threading.Thread(target=move) for _ in range(MOVES)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    with GameStorage(db_path) as storage:
        view = GameService(storage).current_match("nik")
    assert [entry.turn_no for entry in view.history] == [1, 2, 3, 4]
