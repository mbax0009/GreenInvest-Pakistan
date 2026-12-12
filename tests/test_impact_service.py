from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from greeninvest.api.main import app
from greeninvest.services import impact_service


def event(
    analysis_id: str = "analysis-000000000001", session_id: str = "session-000000000001"
) -> dict[str, object]:
    return {
        "analysis_id": analysis_id,
        "session_id": session_id,
        "city": "Lahore",
        "customer_type": "Household",
        "journey": "quote",
        "verdict": "YES_WITH_CONDITIONS",
        "selected_solar_kw": 7.5,
        "selected_battery_kwh": 5.0,
        "system_value_pkr": 1_250_000,
        "solar_sizes_evaluated": 21,
        "battery_sizes_evaluated": 8,
        "configurations_evaluated": 640,
    }


def test_impact_store_is_idempotent_and_returns_aggregates_only(
    monkeypatch, tmp_path: Path
) -> None:
    database = tmp_path / "impact.sqlite3"
    monkeypatch.setenv("GREENINVEST_IMPACT_DB_PATH", str(database))
    monkeypatch.setenv("GREENINVEST_IMPACT_MINIMUM_FEEDBACK_SAMPLE", "3")

    assert impact_service.record_analysis(**event())
    assert not impact_service.record_analysis(**event())
    assert impact_service.record_analysis(**event("analysis-000000000002"))

    summary = impact_service.impact_summary()
    assert summary["enabled"] is True
    assert summary["totals"] == {
        "completed_analyses": 2,
        "anonymous_sessions": 1,
        "cities_represented": 1,
        "quotation_analyses": 2,
        "system_value_pkr": 2_500_000.0,
        "solar_sizes_evaluated": 42,
        "battery_sizes_evaluated": 16,
        "configurations_evaluated": 1_280,
        "selected_solar_kw": 15.0,
        "selected_battery_kwh": 10.0,
        "battery_backed_plans": 2,
        "feedback_responses": 0,
    }
    assert summary["distributions"]["verdicts"] == [
        {"label": "CONDITIONAL", "value": 2}
    ]
    assert "comments" not in summary

    with sqlite3.connect(database) as connection:
        analysis_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(analyses)")
        }
        assert "name" not in analysis_columns
        assert "email" not in analysis_columns
        assert "ip_address" not in analysis_columns
        stored = connection.execute(
            "SELECT analysis_hash, session_hash FROM analyses LIMIT 1"
        ).fetchone()
    assert stored[0] != "analysis-000000000001"
    assert stored[1] != "session-000000000001"


def test_feedback_requires_consent_and_claim_requires_minimum_sample(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GREENINVEST_IMPACT_DB_PATH", str(tmp_path / "impact.sqlite3"))
    monkeypatch.setenv("GREENINVEST_IMPACT_MINIMUM_FEEDBACK_SAMPLE", "3")
    for index in range(3):
        analysis_id = f"analysis-00000000000{index}"
        assert impact_service.record_analysis(
            **event(analysis_id, f"session-00000000000{index}")
        )
        assert impact_service.record_feedback(
            analysis_id=analysis_id,
            usefulness="yes" if index < 2 else "partly",
            considering_solar="exploring",
            improved_understanding="yes" if index < 2 else "partly",
            different_system_intent="maybe",
            comments=f"Synthetic feedback {index}",
            consent_anonymous_evaluation=True,
        )
    assert not impact_service.record_feedback(
        analysis_id="analysis-000000000001",
        usefulness="no",
        considering_solar="no",
        improved_understanding="no",
        different_system_intent="no",
        comments="Not consented",
        consent_anonymous_evaluation=False,
    )
    summary = impact_service.impact_summary()
    assert summary["impact_statement"] == {
        "percent": 100,
        "numerator": 3,
        "denominator": 3,
        "text": "100% of consenting respondents reported that GreenInvest improved their understanding of solar options.",
    }


def test_impact_api_reports_disabled_storage_honestly(monkeypatch) -> None:
    monkeypatch.delenv("GREENINVEST_IMPACT_DB_PATH", raising=False)
    monkeypatch.setenv("GREENINVEST_SERVERLESS", "1")
    with TestClient(app) as client:
        summary = client.get("/api/impact/summary")
        registration = client.post("/api/impact/analyses", json=event())
    assert summary.status_code == 200
    assert summary.headers["cache-control"] == "no-store"
    assert summary.json()["enabled"] is False
    assert summary.json()["totals"]["completed_analyses"] == 0
    assert registration.status_code == 202
    assert registration.json() == {
        "enabled": False,
        "scope": "this deployment",
        "schema_version": 1,
        "message": "Anonymous impact collection is not configured on this deployment.",
        "recorded": False,
    }


def test_verdict_labels_are_stable_when_an_event_is_forwarded():
    for raw, expected in [
        ("YES", "INSTALL"),
        ("YES, WITH CONDITIONS", "CONDITIONAL"),
        ("MAYBE", "CONDITIONAL"),
        ("NOT ENOUGH INFORMATION", "CONDITIONAL"),
        ("NO", "DO NOT INSTALL"),
        ("NO FEASIBLE COMBINED PLAN", "DO NOT INSTALL"),
    ]:
        assert impact_service._verdict_group(raw) == expected
        assert impact_service._verdict_group(expected) == expected
