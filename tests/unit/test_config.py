from __future__ import annotations

from pathlib import Path

from tennis_game.config import DEFAULT_DB_PATH, DEFAULT_LOG_FILE, Settings


def test_defaults_when_nothing_is_set() -> None:
    assert Settings.from_env({}) == Settings(DEFAULT_DB_PATH, DEFAULT_LOG_FILE, "INFO", None)


def test_values_come_from_the_environment() -> None:
    settings = Settings.from_env(
        {
            "TENNIS_DB_PATH": "other/games.db",
            "TENNIS_LOG_FILE": "other/game.log",
            "TENNIS_LOG_LEVEL": "debug",
            "TELEGRAM_BOT_TOKEN": "123:abc",
        }
    )
    assert settings == Settings(Path("other/games.db"), Path("other/game.log"), "DEBUG", "123:abc")


def test_an_empty_token_counts_as_missing() -> None:
    # .env.example contains the line TELEGRAM_BOT_TOKEN= without a value.
    assert Settings.from_env({"TELEGRAM_BOT_TOKEN": ""}).telegram_token is None


def test_the_token_never_shows_up_when_settings_are_printed() -> None:
    settings = Settings.from_env({"TELEGRAM_BOT_TOKEN": "123:secret"})
    assert "secret" not in repr(settings)
    assert "secret" not in f"{settings}"
