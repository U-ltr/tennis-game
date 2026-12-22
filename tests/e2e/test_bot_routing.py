"""Updates through the real aiogram dispatcher, with a recording stand-in for the Telegram API.

The other bot tests call the handlers directly. These send whole updates
through the dispatcher, so they also check the filters, the button data and
how the service reaches the handlers through the decorator.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.methods.base import TelegramMethod, TelegramType
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from tennis_game.bot.handlers import router
from tennis_game.service import GameService

TOKEN = "123456789:AAFakeTokenForTestsOnly_abcdefghijk"
USER = User(id=7, is_bot=False, first_name="Nik", username="nik")
CHAT = Chat(id=7, type="private")
SENT_AT = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)


class RecordingSession(BaseSession):
    """Keeps every request the bot makes and answers it with True."""

    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        self.press_is_too_old = False

    async def make_request(
        self, bot: Bot, method: TelegramMethod[TelegramType], timeout: int | None = None
    ) -> TelegramType:
        if self.press_is_too_old and isinstance(method, AnswerCallbackQuery):
            raise TelegramBadRequest(method=method, message="query is too old")
        self.requests.append(method)
        return cast(TelegramType, True)  # the handlers don't look at what the API returns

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
        pass


@pytest.fixture(scope="module")
def dispatcher() -> Dispatcher:
    # A router can belong to only one dispatcher, so all tests share this one.
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher


@pytest.fixture
def session() -> RecordingSession:
    return RecordingSession()


@pytest.fixture
def bot(session: RecordingSession) -> Bot:
    return Bot(TOKEN, session=session)


def text_update(text: str, update_id: int = 1) -> Update:
    message = Message(message_id=update_id, date=SENT_AT, chat=CHAT, from_user=USER, text=text)
    return Update(update_id=update_id, message=message)


def button_update(data: str, update_id: int = 2) -> Update:
    scoreboard = Message(message_id=100, date=SENT_AT, chat=CHAT, text="scoreboard")
    query = CallbackQuery(
        id=str(update_id), from_user=USER, chat_instance="chat", data=data, message=scoreboard
    )
    return Update(update_id=update_id, callback_query=query)


async def test_the_new_command_starts_a_match(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession, service: GameService
) -> None:
    await dispatcher.feed_update(bot, text_update("/new"), service=service)
    [request] = session.requests
    assert isinstance(request, SendMessage)
    assert request.text.startswith("Match #1: nik vs the computer")


async def test_a_button_plays_a_point(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession, service: GameService
) -> None:
    await dispatcher.feed_update(bot, text_update("/new"), service=service)
    await dispatcher.feed_update(bot, button_update("act:steady"), service=service)
    edit, answer = session.requests[1:]
    assert isinstance(edit, EditMessageText)
    assert edit.text is not None  # aiogram types text as optional for edits
    assert edit.text.startswith("#1 You play steady")
    assert isinstance(answer, AnswerCallbackQuery)
    assert answer.text is None


async def test_a_forbidden_button_is_answered_with_the_reason(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession, service: GameService
) -> None:
    await dispatcher.feed_update(bot, text_update("/new"), service=service)
    await dispatcher.feed_update(bot, button_update("act:rest"), service=service)
    answer = session.requests[-1]
    assert isinstance(answer, AnswerCallbackQuery)
    assert answer.text == "You can't rest now: you can only rest at a changeover."


async def test_a_button_pressed_while_the_bot_was_off_plays_one_point(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession, service: GameService
) -> None:
    await dispatcher.feed_update(bot, text_update("/new"), service=service)
    # After a restart the bot gets the old press, but Telegram no longer takes an answer to it.
    session.press_is_too_old = True
    await dispatcher.feed_update(bot, button_update("act:steady"), service=service)
    assert isinstance(session.requests[-1], EditMessageText)
    assert len(service.current_match("nik").history) == 1


async def test_other_text_gets_a_hint(
    dispatcher: Dispatcher, bot: Bot, session: RecordingSession, service: GameService
) -> None:
    await dispatcher.feed_update(bot, text_update("hello"), service=service)
    [request] = session.requests
    assert isinstance(request, SendMessage)
    assert "/help" in request.text
