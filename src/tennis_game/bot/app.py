"""Entry point of the Telegram bot: the `tennis-bot` command."""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError
from aiogram.types import BotCommand
from aiogram.utils.token import TokenValidationError

from tennis_game.bot.handlers import router
from tennis_game.config import ConfigError, Settings
from tennis_game.errors import StorageError
from tennis_game.logging_setup import configure_logging
from tennis_game.service import GameService
from tennis_game.storage import GameStorage

logger = logging.getLogger(__name__)

# Must be longer than the long-polling timeout, which is 10 seconds in aiogram.
HTTP_TIMEOUT_SECONDS = 60

COMMANDS = [
    BotCommand(command="new", description="Start a new match"),
    BotCommand(command="status", description="Show the current match"),
    BotCommand(command="history", description="Show the last turns"),
    BotCommand(command="matches", description="List your matches"),
    BotCommand(command="help", description="How to play"),
]


async def run(settings: Settings, token: str, session: BaseSession | None = None) -> None:
    """Run the bot until it is stopped. Tests pass their own `session` instead of HTTP."""
    session = session or AiohttpSession(timeout=HTTP_TIMEOUT_SECONDS)
    # `async with` closes the HTTP session even when the start fails, for
    # example when Telegram rejects the token.
    with GameStorage(settings.db_path) as storage:
        storage.init_schema()
        async with Bot(token, session=session) as bot:
            # The first request to Telegram: a wrong token fails here.
            await bot.set_my_commands(COMMANDS)
            dispatcher = Dispatcher()
            dispatcher.include_router(router)
            logger.info("Bot started, database: %s", settings.db_path)
            # Keyword arguments of start_polling reach the handlers: that is
            # how every handler gets the same `service`.
            await dispatcher.start_polling(bot, service=GameService(storage))


def main() -> int:
    try:
        settings = Settings.from_env()
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if settings.telegram_token is None:
        print(
            "error: TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env, put the token "
            "from @BotFather there and run: uv run --env-file .env tennis-bot",
            file=sys.stderr,
        )
        return 1
    configure_logging(settings.log_level, settings.log_file, console=True)
    try:
        asyncio.run(run(settings, settings.telegram_token))
    except StorageError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except (TokenValidationError, TelegramUnauthorizedError):
        print("error: Telegram rejected the token, check TELEGRAM_BOT_TOKEN.", file=sys.stderr)
        return 1
    except TelegramNetworkError as error:
        print(f"error: can't reach Telegram: {error}", file=sys.stderr)
        return 1
    return 0
