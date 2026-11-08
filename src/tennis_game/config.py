"""Settings from environment variables, so no paths or secrets live in the code."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DB_PATH = Path("data/tennis.db")
DEFAULT_LOG_FILE = Path("logs/tennis.log")


class ConfigError(Exception):
    """A setting has an invalid value."""


@dataclass(frozen=True)
class Settings:
    db_path: Path
    log_file: Path
    log_level: str
    # repr=False keeps the token out of logs and tracebacks that print the settings.
    telegram_token: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if environ is None else environ
        level = env.get("TENNIS_LOG_LEVEL", "INFO").upper()
        if level not in logging.getLevelNamesMapping():
            raise ConfigError(f"Unknown log level '{level}' in TENNIS_LOG_LEVEL.")
        return cls(
            db_path=Path(env.get("TENNIS_DB_PATH") or DEFAULT_DB_PATH),
            log_file=Path(env.get("TENNIS_LOG_FILE") or DEFAULT_LOG_FILE),
            log_level=level,
            telegram_token=env.get("TELEGRAM_BOT_TOKEN") or None,
        )
