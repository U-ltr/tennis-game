"""Telegram handlers: they turn updates into service calls and the results into messages."""

from __future__ import annotations

import functools
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any, Protocol, cast

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InaccessibleMessage, Message, User

from tennis_game import presentation
from tennis_game.bot.keyboards import NEW_MATCH, ActionCallback, match_keyboard, new_match_keyboard
from tennis_game.errors import GameError
from tennis_game.service import GameService

router = Router(name="tennis")

# A Telegram message holds at most 4096 characters, so long lists are cut.
HISTORY_TURNS = 15
MATCHES_SHOWN = 20


class _Answerable(Protocol):
    """Both Message and CallbackQuery have answer(text)."""

    def answer(self, text: str) -> Awaitable[Any]: ...


def replies_on_game_error[H: Callable[..., Awaitable[None]]](handler: H) -> H:
    """Answer expected game errors with their message instead of failing the update.

    Without it every handler would need the same try/except block.
    """

    @functools.wraps(handler)
    async def wrapper(event: _Answerable, *args: Any, **kwargs: Any) -> None:
        try:
            await handler(event, *args, **kwargs)
        except GameError as error:
            await event.answer(str(error))

    return cast(H, wrapper)


def _player_name(user: User | None, service: GameService) -> str:
    if user is None:
        raise GameError("I can't tell who you are, please message the bot directly.")
    return service.telegram_player(user.id, user.username).name


@router.message(CommandStart())
@router.message(Command("help"))
@replies_on_game_error
async def start(message: Message, service: GameService) -> None:
    name = _player_name(message.from_user, service)
    await message.answer(presentation.welcome_text(name), reply_markup=new_match_keyboard())


@router.message(Command("new"))
@replies_on_game_error
async def new_match(message: Message, service: GameService) -> None:
    view = service.start_match(_player_name(message.from_user, service))
    await message.answer(presentation.status_text(view), reply_markup=match_keyboard(view.state))


@router.callback_query(F.data == NEW_MATCH)
@replies_on_game_error
async def new_match_button(callback: CallbackQuery, service: GameService) -> None:
    message = _button_message(callback)
    view = service.start_match(_player_name(callback.from_user, service))
    await message.edit_text(presentation.status_text(view), reply_markup=match_keyboard(view.state))
    await _stop_spinner(callback)


@router.message(Command("status"))
@replies_on_game_error
async def status(message: Message, service: GameService) -> None:
    view = service.current_match(_player_name(message.from_user, service))
    await message.answer(presentation.status_text(view), reply_markup=match_keyboard(view.state))


@router.callback_query(ActionCallback.filter())
@replies_on_game_error
async def act(callback: CallbackQuery, callback_data: ActionCallback, service: GameService) -> None:
    message = _button_message(callback)
    view = service.act(_player_name(callback.from_user, service), callback_data.action)
    await message.edit_text(presentation.act_text(view), reply_markup=match_keyboard(view.state))
    await _stop_spinner(callback)


@router.message(Command("history"))
@replies_on_game_error
async def history(message: Message, service: GameService) -> None:
    view = service.history(_player_name(message.from_user, service))
    await message.answer(presentation.history_text(view, last=HISTORY_TURNS))


@router.message(Command("matches"))
@replies_on_game_error
async def matches(message: Message, service: GameService) -> None:
    views = service.matches(_player_name(message.from_user, service))
    await message.answer(presentation.matches_text(views[-MATCHES_SHOWN:]))


@router.message()
async def unknown(message: Message) -> None:
    await message.answer("Use the buttons, or send /help to see the commands.")


def _button_message(callback: CallbackQuery) -> Message:
    """The message with the pressed button; the bot edits it as a live scoreboard.

    Handlers call this before the service: if the message can't be edited, the
    move must not be made either (see the bug story in the README).
    """
    message = callback.message
    if message is None or isinstance(message, InaccessibleMessage):
        raise GameError("This message is too old, send /status to continue.")
    return message


async def _stop_spinner(callback: CallbackQuery) -> None:
    """Tell Telegram that the press is handled, so the button stops loading.

    A button pressed while the bot was off can be too old for an answer. The
    move is saved and shown by then, so there is nothing left to do.
    """
    with suppress(TelegramBadRequest):
        await callback.answer()
