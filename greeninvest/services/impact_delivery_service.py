"""Best-effort delivery from local editions to the central impact receiver."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class ImpactDeliveryError(RuntimeError):
    """Raised when a local impact event cannot reach the central receiver."""


def receiver_url() -> str | None:
    configured = os.getenv("GREENINVEST_IMPACT_RECEIVER_URL", "").strip().rstrip("/")
    return configured or None


def configured() -> bool:
    return receiver_url() is not None


def deliver(path: str, payload: dict[str, Any], timeout: float = 3.0) -> dict[str, Any]:
    base_url = receiver_url()
    if base_url is None:
        raise ImpactDeliveryError("No central feedback receiver is configured.")
    if not base_url.startswith("https://") and not base_url.startswith(
        ("http://127.0.0.1", "http://localhost")
    ):
        raise ImpactDeliveryError("The central feedback receiver must use HTTPS.")
    request = urllib.request.Request(
        f"{base_url}/{path.lstrip('/')}",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "GreenInvest-Desktop/4.2",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        raise ImpactDeliveryError(
            f"The central feedback receiver returned HTTP {error.code}."
        ) from error
    except (OSError, TimeoutError, urllib.error.URLError) as error:
        raise ImpactDeliveryError(
            "The central feedback receiver could not be reached."
        ) from error
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ImpactDeliveryError(
            "The central feedback receiver returned an invalid response."
        ) from error
    if not isinstance(result, dict):
        raise ImpactDeliveryError(
            "The central feedback receiver returned an invalid response."
        )
    return result
