"""Starting the bot, with a stand-in for the Telegram HTTP API."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.methods.base import TelegramMethod, TelegramType

from tennis_game.bot import app
from tennis_game.config import Settings

WELL_FORMED_TOKEN = "123456789:AAFakeTokenForTestsOnly_abcdefghijk"


class RejectingSession(BaseSession):
    """Answers every request the way Telegram answers a wrong token."""

    def __init__(self) -> None:
        super().__init__()
        self.closed = False

    async def make_request(
        self, bot: Bot, method: TelegramMethod[TelegramType], timeout: int | None = None
    ) -> TelegramType:
        raise TelegramUnauthorizedError(method=method, message="Unauthorized")

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes, None]:
        raise NotImplementedError
        yield b""  # makes this function an async generator, like the original

    async def close(self) -> None:
        self.closed = True


async def test_the_http_session_is_closed_when_the_start_fails(tmp_path: Path) -> None:
    settings = Settings(
        db_path=tmp_path / "tennis.db", log_file=tmp_path / "tennis.log", log_level="INFO"
    )
    session = RejectingSession()
    with pytest.raises(TelegramUnauthorizedError):
        await app.run(settings, WELL_FORMED_TOKEN, session=session)
    assert session.closed


def test_the_bot_needs_a_token(capsys: pytest.CaptureFixture[str]) -> None:
    assert app.main() == 1
    assert "TELEGRAM_BOT_TOKEN is not set" in capsys.readouterr().err


def test_an_unusable_database_is_reported_before_calling_telegram(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", WELL_FORMED_TOKEN)
    monkeypatch.setenv("TENNIS_DB_PATH", str(tmp_path))  # a folder, not a file
    assert app.main() == 1
    assert "Can't use the database" in capsys.readouterr().err


def test_a_malformed_token_is_reported(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "not-a-token")
    assert app.main() == 1
    assert "Telegram rejected the token" in capsys.readouterr().err
