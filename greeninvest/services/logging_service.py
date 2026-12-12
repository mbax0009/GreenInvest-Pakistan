from __future__ import annotations

import json
import logging
from typing import Any

LOGGER = logging.getLogger("greeninvest")


def configure_logging() -> None:
    if LOGGER.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)


def log_exception(event: str, **context: Any) -> None:
    LOGGER.exception(
        json.dumps(
            {"event": event, **context},
            default=str,
            sort_keys=True,
        )
    )
