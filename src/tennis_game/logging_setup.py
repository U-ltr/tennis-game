from __future__ import annotations

import logging.config
from pathlib import Path
from typing import Any


def configure_logging(level: str, log_file: Path, *, console: bool = False) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers: dict[str, dict[str, Any]] = {
        "file": {
            "class": "logging.FileHandler",
            "filename": str(log_file),
            "encoding": "utf-8",
            "formatter": "plain",
        },
    }
    if console:
        handlers["console"] = {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
            "formatter": "plain",
        }
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
            },
            "handlers": handlers,
            "root": {"level": level, "handlers": list(handlers)},
        }
    )
