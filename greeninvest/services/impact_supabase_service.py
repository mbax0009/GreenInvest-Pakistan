"""Durable server-side impact storage backed by Supabase Postgres."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from functools import lru_cache
from typing import Any


class ImpactStorageError(RuntimeError):
    """Raised when the configured central impact store cannot be reached."""


def configured() -> bool:
    return bool(_base_url() and _secret_key())


def _base_url() -> str:
    return os.getenv("GREENINVEST_IMPACT_SUPABASE_URL", "").strip().rstrip("/")


def _secret_key() -> str:
    return os.getenv("GREENINVEST_IMPACT_SUPABASE_SECRET_KEY", "").strip()


def _request(
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | list[dict[str, Any]] | None = None,
    prefer: str | None = None,
    timeout: float = 8.0,
) -> Any:
    base_url = _base_url()
    secret_key = _secret_key()
    if not base_url or not secret_key:
        raise ImpactStorageError("Central impact storage is not configured.")
    if not base_url.startswith("https://") and not base_url.startswith(
        ("http://127.0.0.1", "http://localhost")
    ):
        raise ImpactStorageError("Central impact storage must use HTTPS.")

    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {
        "Accept": "application/json",
        "apikey": secret_key,
        "User-Agent": "GreenInvest-Impact/4.2",
    }
    # Supabase's legacy service_role keys are JWTs and need to be presented as
    # the bearer identity as well as the API key. New sb_secret_* keys are
    # intentionally API-key-only and must not be treated as JWT bearer tokens.
    if secret_key.startswith("eyJ") and secret_key.count(".") == 2:
        headers["Authorization"] = f"Bearer {secret_key}"
    if body is not None:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    request = urllib.request.Request(
        f"{base_url}/rest/v1/{path.lstrip('/')}",
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        # Never include a response body or request headers: either can contain
        # deployment details that do not belong in logs or consumer errors.
        raise ImpactStorageError(
            f"Central impact storage returned HTTP {error.code}."
        ) from error
    except (OSError, TimeoutError, urllib.error.URLError) as error:
        raise ImpactStorageError(
            "Central impact storage is temporarily unavailable."
        ) from error
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ImpactStorageError(
            "Central impact storage returned an invalid response."
        ) from error


def record_analysis(payload: dict[str, Any]) -> bool:
    _request(
        "greeninvest_impact_analyses?on_conflict=analysis_hash",
        method="POST",
        payload=payload,
        prefer="resolution=ignore-duplicates,return=minimal",
    )
    return True


def record_feedback(payload: dict[str, Any]) -> bool:
    _request(
        "greeninvest_impact_feedback?on_conflict=analysis_hash",
        method="POST",
        payload=payload,
        prefer="resolution=merge-duplicates,return=minimal",
    )
    return True


def impact_summary(minimum_sample: int) -> dict[str, Any]:
    result = _request(
        "rpc/greeninvest_impact_summary",
        method="POST",
        payload={"p_minimum_sample": minimum_sample},
    )
    if isinstance(result, list) and len(result) == 1 and isinstance(result[0], dict):
        result = result[0]
    if not isinstance(result, dict):
        raise ImpactStorageError("Central impact summary has an invalid shape.")
    return result


def previous_verdicts(cutoff: str) -> Counter[str]:
    return _previous_verdicts(_base_url(), cutoff)


@lru_cache(maxsize=2)
def _previous_verdicts(base_url: str, cutoff: str) -> Counter[str]:
    """Count only the closed historical window, once per store per worker."""
    if base_url != _base_url():
        raise ImpactStorageError("Central impact store changed.")
    counts: Counter[str] = Counter()
    offset = 0
    while True:
        rows = _request(
            "greeninvest_impact_analyses?select=verdict"
            f"&completed_at=lt.{quote_filter(cutoff)}"
            f"&order=completed_at,analysis_hash&limit=500&offset={offset}"
        )
        if not isinstance(rows, list):
            raise ImpactStorageError("Historical outcomes could not be read.")
        counts.update(row["verdict"] for row in rows)
        if len(rows) < 500:
            return counts
        offset += len(rows)


def owner_feedback(
    *,
    city: str | None,
    verdict: str | None,
    usefulness: str | None,
    limit: int,
    offset: int,
) -> list[dict[str, Any]]:
    result = _request(
        "rpc/greeninvest_owner_feedback",
        method="POST",
        payload={
            "p_city": city or None,
            "p_verdict": verdict or None,
            "p_usefulness": usefulness or None,
            "p_limit": limit,
            "p_offset": offset,
        },
    )
    if not isinstance(result, list) or not all(isinstance(row, dict) for row in result):
        raise ImpactStorageError("Central owner feedback has an invalid shape.")
    return result


def endpoint_description() -> str:
    """Return only the public provider label, never a project URL or key."""

    return "Supabase Postgres"


def quote_filter(value: str) -> str:
    """Retained for operator tools that need a safe PostgREST filter value."""

    return urllib.parse.quote(value, safe="")
