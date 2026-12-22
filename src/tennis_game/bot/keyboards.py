from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tennis_game.rules import Action, Phase
from tennis_game.service import MatchView

NEW_MATCH = "new_match"

LABELS = {
    Action.ATTACK: "⚡ Attack",
    Action.STEADY: "🎾 Steady",
    Action.SAVE: "🔋 Save energy",
    Action.REST: "💧 Rest",
    Action.RESIGN: "🏳 Resign",
}


class ActionCallback(CallbackData, prefix="act"):
    match_id: int
    action: Action


def match_keyboard(view: MatchView) -> InlineKeyboardMarkup:
    if view.state.phase is Phase.FINISHED:
        return new_match_keyboard()
    allowed = view.state.allowed_actions()
    builder = InlineKeyboardBuilder()
    for action in Action:
        if action in allowed:
            data = ActionCallback(match_id=view.match.id, action=action)
            builder.button(text=LABELS[action], callback_data=data)
    builder.adjust(3)
    return builder.as_markup()


def new_match_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🎾 New match", callback_data=NEW_MATCH)
    return builder.as_markup()
