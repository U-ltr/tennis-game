"""Telegram handler tests with a stand-in for the Telegram API.

The handlers get fake messages that only record what the bot would send, so the
tests need neither a network connection nor a token.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import pytest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from tennis_game import cli
from tennis_game.bot import handlers
from tennis_game.bot.keyboards import ActionCallback
from tennis_game.rules import Action
from tennis_game.service import GameService


@dataclass
class FakeUser:
    id: int = 1
    username: str | None = "nik"


@dataclass
class FakeMessage:
    """Records answers and edits instead of sending them to Telegram."""

    from_user: FakeUser | None = field(default_factory=FakeUser)
    answers: list[tuple[str, Any]] = field(default_factory=list)
    edits: list[tuple[str, Any]] = field(default_factory=list)

    async def answer(self, text: str, reply_markup: Any = None) -> None:
        self.answers.append((text, reply_markup))

    async def edit_text(self, text: str, reply_markup: Any = None) -> None:
        self.edits.append((text, reply_markup))


@dataclass
class FakeCallback:
    """A button press. `message` is the message the button belongs to."""

    message: FakeMessage | None
    from_user: FakeUser = field(default_factory=FakeUser)
    answers: list[str | None] = field(default_factory=list)

    async def answer(self, text: str | None = None) -> None:
        self.answers.append(text)


def as_message(fake: FakeMessage) -> Message:
    return cast(Message, fake)


def as_callback(fake: FakeCallback) -> CallbackQuery:
    return cast(CallbackQuery, fake)


def buttons(markup: InlineKeyboardMarkup) -> list[str | None]:
    return [button.callback_data for row in markup.inline_keyboard for button in row]


async def press(callback: FakeCallback, action: Action, service: GameService) -> None:
    data = ActionCallback(action=action)
    await handlers.act(as_callback(callback), callback_data=data, service=service)


async def test_start_registers_the_telegram_user(service: GameService) -> None:
    message = FakeMessage(from_user=FakeUser(42, "Nik"))
    await handlers.start(as_message(message), service=service)
    text, markup = message.answers[0]
    assert text.startswith("Hi, nik!")
    assert buttons(markup) == ["new_match"]
    assert [player.name for player in service.players()] == ["nik"]


async def test_new_match_shows_the_score_and_the_action_buttons(service: GameService) -> None:
    message = FakeMessage()
    await handlers.new_match(as_message(message), service=service)
    text, markup = message.answers[0]
    assert text.startswith("Match #1: nik vs the computer")
    assert buttons(markup) == ["act:attack", "act:steady", "act:save", "act:resign"]


async def test_a_button_plays_a_point_and_updates_the_scoreboard(service: GameService) -> None:
    message = FakeMessage()
    await handlers.new_match(as_message(message), service=service)
    callback = FakeCallback(message)
    await press(callback, Action.STEADY, service)
    text, _ = message.edits[-1]
    assert text.startswith("#1 You play steady")
    assert callback.answers == [None]  # the loading spinner on the button is stopped


async def test_game_errors_are_answered_instead_of_raised(service: GameService) -> None:
    message = FakeMessage()
    await handlers.new_match(as_message(message), service=service)
    callback = FakeCallback(message)
    await press(callback, Action.REST, service)
    assert callback.answers == ["You can't rest now: you can only rest at a changeover."]
    assert message.edits == []


async def test_status_shows_the_match_with_its_buttons(service: GameService) -> None:
    message = FakeMessage()
    await handlers.new_match(as_message(message), service=service)
    service.act("nik", Action.STEADY)
    await handlers.status(as_message(message), service=service)
    text, markup = message.answers[-1]
    assert "Stamina: you 98" in text
    assert buttons(markup) == ["act:attack", "act:steady", "act:save", "act:resign"]


async def test_status_and_history_without_a_match(service: GameService) -> None:
    message = FakeMessage()
    await handlers.status(as_message(message), service=service)
    await handlers.history(as_message(message), service=service)
    assert [text for text, _ in message.answers] == ["nik has no match in progress."] * 2


async def test_matches_shows_only_the_latest_ones(service: GameService) -> None:
    service.telegram_player(1, "nik")
    for _ in range(25):
        service.start_match("nik")
        service.act("nik", Action.RESIGN)
    message = FakeMessage()
    await handlers.matches(as_message(message), service=service)
    lines = message.answers[0][0].splitlines()
    assert len(lines) == handlers.MATCHES_SHOWN
    assert lines[-1].startswith("#25 ")


async def test_new_match_button_after_resigning(service: GameService) -> None:
    message = FakeMessage()
    await handlers.new_match(as_message(message), service=service)
    callback = FakeCallback(message)
    await press(callback, Action.RESIGN, service)
    text, markup = message.edits[-1]
    assert "You resigned" in text
    assert buttons(markup) == ["new_match"]

    await handlers.new_match_button(as_callback(callback), service=service)
    text, _ = message.edits[-1]
    assert text.startswith("Match #2")


async def test_message_without_a_user(service: GameService) -> None:
    message = FakeMessage(from_user=None)
    await handlers.new_match(as_message(message), service=service)
    assert "can't tell who you are" in message.answers[0][0]


async def test_a_button_on_an_old_message_does_not_play_a_turn(service: GameService) -> None:
    message = FakeMessage()
    await handlers.new_match(as_message(message), service=service)
    # Telegram doesn't send old messages back: the button press arrives without one.
    callback = FakeCallback(message=None)
    await press(callback, Action.STEADY, service)
    assert callback.answers == ["This message is too old, send /status to continue."]
    assert service.current_match("nik").history == ()


async def test_a_match_started_in_telegram_continues_in_the_cli(
    service: GameService, db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    message = FakeMessage(from_user=FakeUser(7, "nik"))
    await handlers.new_match(as_message(message), service=service)

    assert cli.main(["act", "save", "-p", "nik"]) == 0
    assert "#1 You save energy" in capsys.readouterr().out

    await handlers.history(as_message(message), service=service)
    assert "#1 You save energy" in message.answers[-1][0]
