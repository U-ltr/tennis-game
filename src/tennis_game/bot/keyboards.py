"""Inline keyboards: one button for every action the player can take right now."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tennis_game.engine import MatchState
from tennis_game.rules import Action, Phase

NEW_MATCH = "new_match"

LABELS = {
    Action.ATTACK: "⚡ Attack",
    Action.STEADY: "🎾 Steady",
    Action.SAVE: "🔋 Save energy",
    Action.REST: "💧 Rest",
    Action.RESIGN: "🏳 Resign",
}


class ActionCallback(CallbackData, prefix="act"):
    """Button data like 'act:attack', parsed back into an Action by aiogram."""

    action: Action


def match_keyboard(state: MatchState) -> InlineKeyboardMarkup:
    if state.phase is Phase.FINISHED:
        return new_match_keyboard()
    allowed = state.allowed_actions()
    builder = InlineKeyboardBuilder()
    for action in Action:
        if action in allowed:
            builder.button(text=LABELS[action], callback_data=ActionCallback(action=action))
    builder.adjust(3)
    return builder.as_markup()


def new_match_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🎾 New match", callback_data=NEW_MATCH)
    return builder.as_markup()
