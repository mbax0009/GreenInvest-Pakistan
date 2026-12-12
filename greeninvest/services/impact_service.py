from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from greeninvest.services import impact_supabase_service

_SCHEMA_VERSION = 1
_DEFAULT_MINIMUM_FEEDBACK_SAMPLE = 10
_VALID_JOURNEYS = {"recommend", "quote"}
_VALID_FEEDBACK = {"yes", "partly", "no"}
_VALID_CONSIDERATION = {"yes", "exploring", "no"}
_VALID_CHANGE_INTENT = {"yes", "maybe", "no"}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _database_path() -> Path | None:
    configured = os.getenv("GREENINVEST_IMPACT_DB_PATH", "").strip()
    if configured:
        return Path(configured).expanduser()
    if os.getenv("GREENINVEST_IMPACT_COLLECTION", "on").strip().lower() in {
        "0",
        "false",
        "no",
        "off",
    }:
        return None
    # Stateless functions do not provide durable local files. Reporting the
    # dashboard as unavailable is more honest than silently resetting its data.
    if os.getenv("GREENINVEST_SERVERLESS") == "1":
        return None
    local_app_data = os.getenv("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / "GreenInvest" / "impact-v1.sqlite3"
    xdg_data = os.getenv("XDG_DATA_HOME", "").strip()
    if xdg_data:
        return Path(xdg_data) / "greeninvest" / "impact-v1.sqlite3"
    return Path.home() / ".local" / "share" / "greeninvest" / "impact-v1.sqlite3"


def _digest(value: str) -> str:
    salt = os.getenv("GREENINVEST_IMPACT_HASH_SALT", "greeninvest-local-impact-v1")
    return hashlib.sha256(f"{salt}:{value}".encode()).hexdigest()


def _connect() -> sqlite3.Connection | None:
    path = _database_path()
    if path is None:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS impact_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        INSERT OR IGNORE INTO impact_metadata(key, value)
        VALUES ('schema_version', '1');

        CREATE TABLE IF NOT EXISTS analyses (
            analysis_hash TEXT PRIMARY KEY,
            session_hash TEXT NOT NULL,
            completed_at TEXT NOT NULL,
            city TEXT NOT NULL,
            customer_segment TEXT NOT NULL,
            journey TEXT NOT NULL,
            verdict TEXT NOT NULL,
            selected_solar_kw REAL NOT NULL,
            selected_battery_kwh REAL NOT NULL,
            system_value_pkr REAL NOT NULL,
            solar_sizes_evaluated INTEGER NOT NULL,
            battery_sizes_evaluated INTEGER NOT NULL,
            configurations_evaluated INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS analyses_session_idx ON analyses(session_hash);
        CREATE INDEX IF NOT EXISTS analyses_city_idx ON analyses(city);
        CREATE INDEX IF NOT EXISTS analyses_completed_idx ON analyses(completed_at);

        CREATE TABLE IF NOT EXISTS feedback (
            analysis_hash TEXT PRIMARY KEY REFERENCES analyses(analysis_hash) ON DELETE CASCADE,
            submitted_at TEXT NOT NULL,
            usefulness TEXT NOT NULL,
            considering_solar TEXT NOT NULL,
            improved_understanding TEXT NOT NULL,
            different_system_intent TEXT NOT NULL,
            comments TEXT NOT NULL
        );
        """
    )
    return connection


def storage_status() -> dict[str, Any]:
    if impact_supabase_service.configured():
        return {
            "enabled": True,
            "available": True,
            "scope": "central project store",
            "provider": impact_supabase_service.endpoint_description(),
            "schema_version": _SCHEMA_VERSION,
            "message": "Anonymous impact collection is connected to the central project store.",
        }
    enabled = _database_path() is not None
    return {
        "enabled": enabled,
        "scope": "this deployment",
        "schema_version": _SCHEMA_VERSION,
        "message": (
            "Anonymous impact collection is active for this deployment."
            if enabled
            else "Anonymous impact collection is not configured on this deployment."
        ),
    }


def _customer_segment(customer_type: str) -> str:
    normalized = customer_type.strip().lower()
    if normalized == "household":
        return "Residential"
    if normalized in {"commercial", "school", "office", "shop", "clinic"}:
        return "Commercial / institutional"
    if normalized in {"industrial", "small industry"}:
        return "Industrial"
    return "Other / custom"


def _verdict_group(verdict: str) -> str:
    normalized = verdict.strip().upper().replace("-", "_").replace(" ", "_")
    if normalized in {"YES", "INSTALL"}:
        return "INSTALL"
    if normalized in {"NO", "DO_NOT_INSTALL"} or "NO_FEASIBLE" in normalized:
        return "DO NOT INSTALL"
    return "CONDITIONAL"


def _minimum_feedback_sample() -> int:
    return max(
        3,
        int(
            os.getenv(
                "GREENINVEST_IMPACT_MINIMUM_FEEDBACK_SAMPLE",
                str(_DEFAULT_MINIMUM_FEEDBACK_SAMPLE),
            )
        ),
    )


def _analysis_payload(
    *,
    analysis_id: str,
    session_id: str,
    city: str,
    customer_type: str,
    journey: str,
    verdict: str,
    selected_solar_kw: float,
    selected_battery_kwh: float,
    system_value_pkr: float,
    solar_sizes_evaluated: int,
    battery_sizes_evaluated: int,
    configurations_evaluated: int,
) -> dict[str, Any]:
    return {
        "analysis_hash": _digest(analysis_id),
        "session_hash": _digest(session_id),
        "completed_at": _utc_now(),
        "city": city.strip()[:80] or "Not specified",
        "customer_segment": _customer_segment(customer_type),
        "journey": journey if journey in _VALID_JOURNEYS else "recommend",
        "verdict": _verdict_group(verdict),
        "selected_solar_kw": max(0.0, float(selected_solar_kw)),
        "selected_battery_kwh": max(0.0, float(selected_battery_kwh)),
        "system_value_pkr": max(0.0, float(system_value_pkr)),
        "solar_sizes_evaluated": max(0, int(solar_sizes_evaluated)),
        "battery_sizes_evaluated": max(0, int(battery_sizes_evaluated)),
        "configurations_evaluated": max(0, int(configurations_evaluated)),
    }


def record_analysis(
    *,
    analysis_id: str,
    session_id: str,
    city: str,
    customer_type: str,
    journey: str,
    verdict: str,
    selected_solar_kw: float,
    selected_battery_kwh: float,
    system_value_pkr: float,
    solar_sizes_evaluated: int,
    battery_sizes_evaluated: int,
    configurations_evaluated: int,
) -> bool:
    payload = _analysis_payload(
        analysis_id=analysis_id,
        session_id=session_id,
        city=city,
        customer_type=customer_type,
        journey=journey,
        verdict=verdict,
        selected_solar_kw=selected_solar_kw,
        selected_battery_kwh=selected_battery_kwh,
        system_value_pkr=system_value_pkr,
        solar_sizes_evaluated=solar_sizes_evaluated,
        battery_sizes_evaluated=battery_sizes_evaluated,
        configurations_evaluated=configurations_evaluated,
    )
    if impact_supabase_service.configured():
        return impact_supabase_service.record_analysis(payload)
    connection = _connect()
    if connection is None:
        return False
    with connection:
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO analyses (
                analysis_hash, session_hash, completed_at, city, customer_segment,
                journey, verdict, selected_solar_kw, selected_battery_kwh,
                system_value_pkr, solar_sizes_evaluated, battery_sizes_evaluated,
                configurations_evaluated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _digest(analysis_id),
                _digest(session_id),
                _utc_now(),
                city.strip()[:80] or "Not specified",
                _customer_segment(customer_type),
                journey if journey in _VALID_JOURNEYS else "recommend",
                _verdict_group(verdict),
                max(0.0, float(selected_solar_kw)),
                max(0.0, float(selected_battery_kwh)),
                max(0.0, float(system_value_pkr)),
                max(0, int(solar_sizes_evaluated)),
                max(0, int(battery_sizes_evaluated)),
                max(0, int(configurations_evaluated)),
            ),
        )
    connection.close()
    return cursor.rowcount == 1


def record_feedback(
    *,
    analysis_id: str,
    usefulness: str,
    considering_solar: str,
    improved_understanding: str,
    different_system_intent: str,
    comments: str,
    consent_anonymous_evaluation: bool,
) -> bool:
    if impact_supabase_service.configured():
        if not consent_anonymous_evaluation:
            return False
        if usefulness not in _VALID_FEEDBACK:
            raise ValueError("Unknown usefulness response.")
        if considering_solar not in _VALID_CONSIDERATION:
            raise ValueError("Unknown solar-consideration response.")
        if improved_understanding not in _VALID_FEEDBACK:
            raise ValueError("Unknown understanding response.")
        if different_system_intent not in _VALID_CHANGE_INTENT:
            raise ValueError("Unknown system-intent response.")
        return impact_supabase_service.record_feedback(
            {
                "analysis_hash": _digest(analysis_id),
                "submitted_at": _utc_now(),
                "usefulness": usefulness,
                "considering_solar": considering_solar,
                "improved_understanding": improved_understanding,
                "different_system_intent": different_system_intent,
                "comments": comments.strip()[:1500],
            }
        )
    if not consent_anonymous_evaluation:
        return False
    if usefulness not in _VALID_FEEDBACK:
        raise ValueError("Unknown usefulness response.")
    if considering_solar not in _VALID_CONSIDERATION:
        raise ValueError("Unknown solar-consideration response.")
    if improved_understanding not in _VALID_FEEDBACK:
        raise ValueError("Unknown understanding response.")
    if different_system_intent not in _VALID_CHANGE_INTENT:
        raise ValueError("Unknown system-intent response.")
    connection = _connect()
    if connection is None:
        return False
    analysis_hash = _digest(analysis_id)
    with connection:
        cursor = connection.execute(
            """
            INSERT INTO feedback (
                analysis_hash, submitted_at, usefulness, considering_solar,
                improved_understanding, different_system_intent, comments
            )
            SELECT ?, ?, ?, ?, ?, ?, ?
            WHERE EXISTS (SELECT 1 FROM analyses WHERE analysis_hash = ?)
            ON CONFLICT(analysis_hash) DO UPDATE SET
                submitted_at = excluded.submitted_at,
                usefulness = excluded.usefulness,
                considering_solar = excluded.considering_solar,
                improved_understanding = excluded.improved_understanding,
                different_system_intent = excluded.different_system_intent,
                comments = excluded.comments
            """,
            (
                analysis_hash,
                _utc_now(),
                usefulness,
                considering_solar,
                improved_understanding,
                different_system_intent,
                comments.strip()[:1500],
                analysis_hash,
            ),
        )
    connection.close()
    return cursor.rowcount == 1


def _counts(
    connection: sqlite3.Connection, table: str, column: str, limit: int | None = None
) -> list[dict[str, Any]]:
    # table and column are internal constants, never request values.
    query = f"SELECT {column} AS label, COUNT(*) AS value FROM {table} GROUP BY {column} ORDER BY value DESC, label ASC"
    parameters: tuple[int, ...] = ()
    if limit is not None:
        query += " LIMIT ?"
        parameters = (limit,)
    return [dict(row) for row in connection.execute(query, parameters).fetchall()]


def _capacity_bands(
    connection: sqlite3.Connection,
    column: str,
    bands: tuple[tuple[str, float, float | None], ...],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for label, lower, upper in bands:
        if upper is None:
            value = connection.execute(
                f"SELECT COUNT(*) FROM analyses WHERE {column} >= ?", (lower,)
            ).fetchone()[0]
        else:
            value = connection.execute(
                f"SELECT COUNT(*) FROM analyses WHERE {column} >= ? AND {column} < ?",
                (lower, upper),
            ).fetchone()[0]
        rows.append({"label": label, "value": int(value)})
    return rows


def _empty_summary() -> dict[str, Any]:
    return {
        **storage_status(),
        "updated_at": None,
        "minimum_feedback_sample": _DEFAULT_MINIMUM_FEEDBACK_SAMPLE,
        "totals": {
            "completed_analyses": 0,
            "anonymous_sessions": 0,
            "cities_represented": 0,
            "quotation_analyses": 0,
            "system_value_pkr": 0.0,
            "solar_sizes_evaluated": 0,
            "battery_sizes_evaluated": 0,
            "configurations_evaluated": 0,
            "selected_solar_kw": 0.0,
            "selected_battery_kwh": 0.0,
            "battery_backed_plans": 0,
            "feedback_responses": 0,
        },
        "distributions": {},
        "feedback": {},
        "impact_statement": None,
    }


def public_impact_summary() -> dict[str, Any]:
    """Restart just the public verdict series without changing stored analyses."""
    payload = impact_summary()
    cutoff = os.getenv("GREENINVEST_PUBLIC_VERDICTS_SINCE", "").strip()
    if not cutoff or not payload["distributions"].get("verdicts"):
        return payload
    if impact_supabase_service.configured():
        earlier = impact_supabase_service.previous_verdicts(cutoff)
        rows = [
            {"label": row["label"], "value": row["value"] - earlier[row["label"]]}
            for row in payload["distributions"]["verdicts"]
            if row["value"] > earlier[row["label"]]
        ]
    else:
        connection = _connect()
        if connection is None:
            return _empty_summary()
        try:
            rows = [
                dict(row)
                for row in connection.execute(
                    "SELECT verdict AS label, COUNT(*) AS value FROM analyses "
                    "WHERE julianday(completed_at) >= julianday(?) GROUP BY verdict",
                    (cutoff,),
                )
            ]
        finally:
            connection.close()
    return {
        **payload,
        "distributions": {**payload["distributions"], "verdicts": rows},
    }


def impact_summary() -> dict[str, Any]:
    if impact_supabase_service.configured():
        payload = impact_supabase_service.impact_summary(_minimum_feedback_sample())
        return {**storage_status(), **payload}
    connection = _connect()
    if connection is None:
        return _empty_summary()
    total_row = connection.execute(
        """
        SELECT COUNT(*) AS completed_analyses,
            COUNT(DISTINCT session_hash) AS anonymous_sessions,
            COUNT(DISTINCT city) AS cities_represented,
            COALESCE(SUM(journey = 'quote'), 0) AS quotation_analyses,
            COALESCE(SUM(system_value_pkr), 0) AS system_value_pkr,
            COALESCE(SUM(solar_sizes_evaluated), 0) AS solar_sizes_evaluated,
            COALESCE(SUM(battery_sizes_evaluated), 0) AS battery_sizes_evaluated,
            COALESCE(SUM(configurations_evaluated), 0) AS configurations_evaluated,
            COALESCE(SUM(selected_solar_kw), 0) AS selected_solar_kw,
            COALESCE(SUM(selected_battery_kwh), 0) AS selected_battery_kwh,
            COALESCE(SUM(selected_battery_kwh > 0), 0) AS battery_backed_plans
        FROM analyses
        """
    ).fetchone()
    totals = dict(total_row)
    feedback_responses = int(
        connection.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
    )
    totals["feedback_responses"] = feedback_responses
    minimum_sample = max(
        3,
        int(
            os.getenv(
                "GREENINVEST_IMPACT_MINIMUM_FEEDBACK_SAMPLE",
                str(_DEFAULT_MINIMUM_FEEDBACK_SAMPLE),
            )
        ),
    )
    improved_count = int(
        connection.execute(
            "SELECT COUNT(*) FROM feedback WHERE improved_understanding IN ('yes', 'partly')"
        ).fetchone()[0]
    )
    impact_statement = None
    if feedback_responses >= minimum_sample:
        percent = round(improved_count / feedback_responses * 100)
        impact_statement = {
            "percent": percent,
            "numerator": improved_count,
            "denominator": feedback_responses,
            "text": f"{percent}% of consenting respondents reported that GreenInvest improved their understanding of solar options.",
        }
    updated = connection.execute("SELECT MAX(completed_at) FROM analyses").fetchone()[0]
    payload = {
        **storage_status(),
        "updated_at": updated,
        "minimum_feedback_sample": minimum_sample,
        "totals": totals,
        "distributions": {
            "cities": _counts(connection, "analyses", "city", 10),
            "customer_segments": _counts(connection, "analyses", "customer_segment"),
            "verdicts": _counts(connection, "analyses", "verdict"),
            "solar_capacity_bands": _capacity_bands(
                connection,
                "selected_solar_kw",
                (
                    ("No solar", 0, 0.01),
                    ("Under 5 kW", 0.01, 5),
                    ("5-10 kW", 5, 10.01),
                    ("Above 10 kW", 10.01, None),
                ),
            ),
            "battery_capacity_bands": _capacity_bands(
                connection,
                "selected_battery_kwh",
                (
                    ("No battery", 0, 0.01),
                    ("Under 5 kWh", 0.01, 5),
                    ("5-10 kWh", 5, 10.01),
                    ("Above 10 kWh", 10.01, None),
                ),
            ),
        },
        "feedback": {
            "usefulness": _counts(connection, "feedback", "usefulness"),
            "considering_solar": _counts(connection, "feedback", "considering_solar"),
            "improved_understanding": _counts(
                connection, "feedback", "improved_understanding"
            ),
            "different_system_intent": _counts(
                connection, "feedback", "different_system_intent"
            ),
        },
        "impact_statement": impact_statement,
    }
    connection.close()
    return payload


def owner_feedback(
    *,
    city: str | None = None,
    verdict: str | None = None,
    usefulness: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    normalized_city = city.strip()[:80] if city else None
    normalized_verdict = (
        verdict if verdict in {"INSTALL", "CONDITIONAL", "DO NOT INSTALL"} else None
    )
    normalized_usefulness = usefulness if usefulness in _VALID_FEEDBACK else None
    safe_limit = min(5_000, max(1, int(limit)))
    safe_offset = max(0, int(offset))
    if impact_supabase_service.configured():
        rows = impact_supabase_service.owner_feedback(
            city=normalized_city,
            verdict=normalized_verdict,
            usefulness=normalized_usefulness,
            limit=safe_limit,
            offset=safe_offset,
        )
        total = int(rows[0].get("filtered_count", 0)) if rows else 0
        for row in rows:
            row.pop("filtered_count", None)
        return {
            **storage_status(),
            "total_filtered": total,
            "limit": safe_limit,
            "offset": safe_offset,
            "records": rows,
        }

    connection = _connect()
    if connection is None:
        return {
            **storage_status(),
            "total_filtered": 0,
            "limit": safe_limit,
            "offset": safe_offset,
            "records": [],
        }
    clauses: list[str] = []
    parameters: list[Any] = []
    for column, value in (
        ("a.city", normalized_city),
        ("a.verdict", normalized_verdict),
        ("f.usefulness", normalized_usefulness),
    ):
        if value:
            clauses.append(f"{column} = ?")
            parameters.append(value)
    separator = " AND "
    where = f"WHERE {separator.join(clauses)}" if clauses else ""
    total = int(
        connection.execute(
            f"SELECT COUNT(*) FROM feedback f JOIN analyses a USING (analysis_hash) {where}",
            parameters,
        ).fetchone()[0]
    )
    records = [
        dict(row)
        for row in connection.execute(
            f"""
            SELECT f.submitted_at, a.city, a.customer_segment, a.journey,
                a.verdict, a.selected_solar_kw, a.selected_battery_kwh,
                a.system_value_pkr, f.usefulness, f.considering_solar,
                f.improved_understanding, f.different_system_intent, f.comments
            FROM feedback f JOIN analyses a USING (analysis_hash)
            {where}
            ORDER BY f.submitted_at DESC
            LIMIT ? OFFSET ?
            """,
            (*parameters, safe_limit, safe_offset),
        ).fetchall()
    ]
    connection.close()
    return {
        **storage_status(),
        "total_filtered": total,
        "limit": safe_limit,
        "offset": safe_offset,
        "records": records,
    }
