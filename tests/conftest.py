from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from itertools import count
from pathlib import Path

import pytest

from tennis_game.service import GameService
from tennis_game.storage import GameStorage

NOW = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test gets its own database and log file and never sees a real token."""
    monkeypatch.setenv("TENNIS_DB_PATH", str(tmp_path / "tennis.db"))
    monkeypatch.setenv("TENNIS_LOG_FILE", str(tmp_path / "tennis.log"))
    monkeypatch.setenv("TENNIS_LOG_LEVEL", "INFO")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "tennis.db"


@pytest.fixture
def log_file(tmp_path: Path) -> Path:
    return tmp_path / "tennis.log"


@pytest.fixture
def storage(db_path: Path) -> Iterator[GameStorage]:
    with GameStorage(db_path) as storage:
        storage.init_schema()
        yield storage


@pytest.fixture
def service(storage: GameStorage) -> GameService:
    """A service with predictable seeds (100, 101, ...) and a frozen clock."""
    seeds = count(100)
    return GameService(storage, new_seed=lambda: next(seeds), clock=lambda: NOW)
