from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from greeninvest.api.main import app


class _EmptySupabaseResponse:
    def __enter__(self) -> _EmptySupabaseResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return b"{}"


def analysis() -> dict[str, object]:
    return {
        "analysis_id": "analysis-owner-00000001",
        "session_id": "session-owner-00000001",
        "city": "Karachi",
        "customer_type": "Household",
        "journey": "recommend",
        "verdict": "YES",
        "selected_solar_kw": 8.0,
        "selected_battery_kwh": 5.0,
        "system_value_pkr": 1_750_000,
        "solar_sizes_evaluated": 25,
        "battery_sizes_evaluated": 9,
        "configurations_evaluated": 700,
    }


def feedback() -> dict[str, object]:
    return {
        "analysis_id": "analysis-owner-00000001",
        "usefulness": "yes",
        "considering_solar": "exploring",
        "improved_understanding": "partly",
        "different_system_intent": "maybe",
        "comments": "=SUM(1,2)",
        "consent_anonymous_evaluation": True,
    }


def test_owner_feedback_is_protected_and_csv_is_formula_safe(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "GREENINVEST_IMPACT_DB_PATH",
        str(tmp_path / "impact.sqlite3"),
    )
    monkeypatch.setenv("GREENINVEST_IMPACT_OWNER_TOKEN", "owner-test-token-123")
    monkeypatch.delenv("GREENINVEST_IMPACT_RECEIVER_URL", raising=False)
    with TestClient(app) as client:
        assert client.post("/api/impact/analyses", json=analysis()).status_code == 202
        saved_feedback = client.post("/api/impact/feedback", json=feedback())
        denied = client.get("/api/owner/impact")
        allowed = client.get(
            "/api/owner/impact",
            headers={"X-GreenInvest-Owner-Token": "owner-test-token-123"},
        )
        public = client.get("/api/impact/summary")
        export = client.get(
            "/api/owner/impact/export.csv",
            headers={"X-GreenInvest-Owner-Token": "owner-test-token-123"},
        )

    assert saved_feedback.json()["owner_received"] is False
    assert denied.status_code == 401
    assert allowed.status_code == 200
    payload = allowed.json()
    assert payload["feedback"]["total_filtered"] == 1
    assert payload["feedback"]["records"][0]["comments"] == "=SUM(1,2)"
    assert "comments" not in public.json()
    assert export.status_code == 200
    assert chr(39) + "=SUM(1,2)" in export.text


def test_local_edition_reports_confirmed_central_delivery(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(
        "GREENINVEST_IMPACT_DB_PATH",
        str(tmp_path / "impact.sqlite3"),
    )
    monkeypatch.setenv(
        "GREENINVEST_IMPACT_RECEIVER_URL",
        "https://impact.example",
    )

    def delivered(
        path: str,
        payload: dict[str, object],
        timeout: float = 3.0,
    ) -> dict[str, object]:
        del payload, timeout
        return {"owner_received": True, "path": path}

    monkeypatch.setattr(
        "greeninvest.services.impact_delivery_service.deliver",
        delivered,
    )
    feedback_payload = {**feedback(), "analysis": analysis()}
    with TestClient(app) as client:
        registration = client.post("/api/impact/analyses", json=analysis())
        saved_feedback = client.post("/api/impact/feedback", json=feedback_payload)

    assert registration.json()["owner_received"] is True
    assert registration.json()["delivery"] == "central"
    assert saved_feedback.json()["owner_received"] is True
    assert "project owner" in saved_feedback.json()["message"]


def test_central_store_receives_only_hashed_minimal_records(monkeypatch) -> None:
    from greeninvest.services import impact_service, impact_supabase_service

    monkeypatch.setenv(
        "GREENINVEST_IMPACT_SUPABASE_URL",
        "https://impact-project.example",
    )
    monkeypatch.setenv("GREENINVEST_IMPACT_SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.setenv("GREENINVEST_IMPACT_HASH_SALT", "central-test-salt")
    calls: list[tuple[str, dict[str, object]]] = []

    def captured(path: str, **kwargs) -> None:
        calls.append((path, kwargs))

    monkeypatch.setattr(impact_supabase_service, "_request", captured)
    assert impact_service.record_analysis(**analysis()) is True
    assert impact_service.record_feedback(**feedback()) is True

    analysis_payload = calls[0][1]["payload"]
    feedback_payload = calls[1][1]["payload"]
    assert isinstance(analysis_payload, dict)
    assert isinstance(feedback_payload, dict)
    assert len(analysis_payload["analysis_hash"]) == 64
    assert len(analysis_payload["session_hash"]) == 64
    assert "analysis_id" not in analysis_payload
    assert "session_id" not in analysis_payload
    assert set(feedback_payload) == {
        "analysis_hash",
        "submitted_at",
        "usefulness",
        "considering_solar",
        "improved_understanding",
        "different_system_intent",
        "comments",
    }


def test_legacy_service_role_key_is_sent_as_bearer_token(monkeypatch) -> None:
    from greeninvest.services import impact_supabase_service

    legacy_key = "eyJlegacy.service_role.signature"
    monkeypatch.setenv(
        "GREENINVEST_IMPACT_SUPABASE_URL",
        "https://impact-project.example",
    )
    monkeypatch.setenv("GREENINVEST_IMPACT_SUPABASE_SECRET_KEY", legacy_key)
    captured: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float) -> _EmptySupabaseResponse:
        captured["request"] = request
        captured["timeout"] = timeout
        return _EmptySupabaseResponse()

    monkeypatch.setattr(impact_supabase_service.urllib.request, "urlopen", fake_urlopen)
    impact_supabase_service._request("rpc/greeninvest_impact_summary")

    request = captured["request"]
    assert request.get_header("Apikey") == legacy_key
    assert request.get_header("Authorization") == f"Bearer {legacy_key}"


def test_new_secret_key_is_not_sent_as_bearer_token(monkeypatch) -> None:
    from greeninvest.services import impact_supabase_service

    secret_key = "sb_secret_server_only"
    monkeypatch.setenv(
        "GREENINVEST_IMPACT_SUPABASE_URL",
        "https://impact-project.example",
    )
    monkeypatch.setenv("GREENINVEST_IMPACT_SUPABASE_SECRET_KEY", secret_key)
    captured: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float) -> _EmptySupabaseResponse:
        captured["request"] = request
        captured["timeout"] = timeout
        return _EmptySupabaseResponse()

    monkeypatch.setattr(impact_supabase_service.urllib.request, "urlopen", fake_urlopen)
    impact_supabase_service._request("rpc/greeninvest_impact_summary")

    request = captured["request"]
    assert request.get_header("Apikey") == secret_key
    assert request.get_header("Authorization") is None
