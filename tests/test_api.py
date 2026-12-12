from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from greeninvest.api import main as api_main
from greeninvest.api import run as api_run
from greeninvest.api.main import app
from greeninvest.config.model_version import APPLICATION_VERSION, MODEL_VERSION


def test_health_and_public_metadata_contract() -> None:
    with TestClient(app) as client:
        health = client.get("/api/health")
        metadata = client.get("/api/meta")

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["application_version"] == APPLICATION_VERSION
    assert health.json()["model_version"] == MODEL_VERSION
    assert health.headers["cache-control"] == "no-store"
    assert health.headers["x-content-type-options"] == "nosniff"
    assert metadata.status_code == 200
    assert metadata.json()["application_version"] == APPLICATION_VERSION
    payload = metadata.json()
    assert payload["calculation_mode"] == "background"
    assert len(payload["cities"]) >= 100
    tariff = payload["tariff"]
    bands = tariff["residential"]["bands"]
    assert [row["base_rate_pkr_kwh"] for row in bands] == [
        3.95,
        7.74,
        9.82,
        14.37,
        16.29,
        20.88,
        25.43,
        38.41,
        47.69,
    ]
    assert tariff["residential"]["fixed_charges_pkr_month"] == {
        "Single-phase": 75.0,
        "Three-phase": 150.0,
    }
    assert tariff["commercial"][0]["regular_rate_pkr_kwh"] == 27.50
    assert tariff["commercial"][1]["peak_rate_pkr_kwh"] == 31.25
    assert tariff["industrial"][0]["regular_rate_pkr_kwh"] == 34.33
    assert tariff["industrial"][1]["fixed_charge_pkr_kw_month"] == 600.0
    assert "agricultural" not in tariff
    assert "taxes" in payload["tariff"]["additional_charges_notice"].lower()
    assert "arrears" in payload["tariff"]["additional_charges_notice"].lower()
    household = payload["seasonal_profiles"]["Household"]
    assert len(household) == 12
    assert sum(household) / 12 == pytest.approx(1.0)
    assert household[0] < 1.0
    assert household[6] > 1.0
    assert payload["seasonal_profiles"]["Custom profile"] == [1.0] * 12


def test_metadata_selects_one_request_mode_for_serverless(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GREENINVEST_SERVERLESS", "1")

    with TestClient(app) as client:
        metadata = client.get("/api/meta")

    assert metadata.status_code == 200
    assert metadata.json()["calculation_mode"] == "synchronous"


def test_synchronous_calculation_returns_the_completed_job_in_one_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_result = {
        "report": {"authoritative_status": "test"},
        "downloads": {
            "configuration_json": "{}",
            "summary_csv": "",
            "concise_report_markdown": "",
            "saved_exact_plan_json": None,
        },
    }

    def complete_immediately(job_id: str, _config: object, request_key: str) -> None:
        with api_main._lock:
            record = api_main._jobs[job_id]
            record.status = "complete"
            record.stage = "Decision ready"
            record.result = expected_result
            record.elapsed_seconds = 0.1
            api_main._active_requests.pop(request_key, None)

    monkeypatch.setattr(api_main, "_calculate", complete_immediately)
    with api_main._lock:
        api_main._jobs.clear()
        api_main._result_cache.clear()
        api_main._active_requests.clear()

    with TestClient(app) as client:
        response = client.post("/api/calculations/sync", json={"config": {}})

    assert response.status_code == 200
    assert response.json()["status"] == "complete"
    assert response.json()["stage"] == "Decision ready"
    assert response.json()["result"] == expected_result


def test_advanced_analysis_endpoints_restore_sensitivity_and_monte_carlo() -> None:
    with TestClient(app) as client:
        sensitivity = client.post(
            "/api/analysis/sensitivity",
            json={"config": {}},
        )
        uncertainty = client.post(
            "/api/analysis/uncertainty",
            json={"config": {}, "simulations": 100, "random_seed": 24680},
        )

    assert sensitivity.status_code == 200
    sensitivity_payload = sensitivity.json()
    assert sensitivity_payload["rows"]
    assert sensitivity_payload["top_driver"]["NPV swing"] >= 0
    assert sensitivity_payload["base_npv_pkr"] == pytest.approx(
        sensitivity_payload["top_driver"]["Base NPV"]
    )
    assert "Base input" in sensitivity_payload["top_driver"]
    assert "Lower NPV change" in sensitivity_payload["top_driver"]
    assert "Driver" in sensitivity_payload["download_csv"]

    assert uncertainty.status_code == 200
    uncertainty_payload = uncertainty.json()
    summary = uncertainty_payload["summary"]
    assert summary["requested_runs"] == 100
    assert summary["random_seed"] == 24680
    assert summary["valid_runs"] + summary["failed_runs"] == 100
    assert isinstance(summary["driver_correlations"], list)
    assert all(-1 <= row["correlation"] <= 1 for row in summary["driver_correlations"])
    assert len(uncertainty_payload["runs_preview"]) == 20
    assert len(uncertainty_payload["assumption_definitions"]) >= 8
    assert "npv_pkr" in uncertainty_payload["downloads"]["runs_csv"]
    assert (
        "solar_resource_multiplier"
        in (uncertainty_payload["downloads"]["sampled_inputs_csv"])
    )


def test_lean_profile_releases_an_old_result_before_new_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(api_main, "_LEAN_MEMORY", True)
    old = api_main.JobRecord("old")
    old.status = "complete"
    old.result = {"report": {"large": "payload"}}
    with api_main._lock:
        api_main._jobs.clear()
        api_main._result_cache.clear()
        api_main._jobs[old.job_id] = old
        api_main._result_cache["old-key"] = (0.0, old.result)

        api_main._release_previous_results_for_lean_run_locked()

        assert not api_main._jobs
        assert not api_main._result_cache


def test_public_mode_hides_both_interactive_docs_and_openapi_schema() -> None:
    assert api_main._api_documentation_urls(public_mode=True) == (None, None)
    assert api_main._api_documentation_urls(public_mode=False) == (
        "/api/docs",
        "/openapi.json",
    )


def test_missing_or_invalid_saved_records_fail_cleanly() -> None:
    with TestClient(app) as client:
        missing = client.get("/api/calculations/not-a-real-job")
        invalid_saved_plan = client.post(
            "/api/saved-plans/inspect",
            json={"payload": {"unexpected": "record"}},
        )

    assert missing.status_code == 404
    assert "expired" in missing.json()["detail"].lower()
    assert invalid_saved_plan.status_code == 422


def test_runtime_port_prefers_hosting_platform_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GREENINVEST_PORT", "8000")
    monkeypatch.setenv("PORT", "10000")

    assert api_run.runtime_port() == 10000


def test_runtime_port_keeps_local_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("GREENINVEST_PORT", raising=False)

    assert api_run.runtime_port() == 8000


def test_frontend_build_detection_handles_missing_current_and_stale_exports(
    tmp_path,
) -> None:
    source = tmp_path / "frontend" / "app" / "page.tsx"
    index = tmp_path / "frontend" / "out" / "index.html"
    source.parent.mkdir(parents=True)
    source.write_text("export default function Page() {}", encoding="utf-8")

    assert api_run.frontend_needs_build(tmp_path)
    index.parent.mkdir(parents=True)
    index.write_text("built", encoding="utf-8")
    built_at = index.stat().st_mtime_ns
    os.utime(source, ns=(built_at + 1_000_000_000, built_at + 1_000_000_000))
    assert api_run.frontend_needs_build(tmp_path)
    source_updated_at = source.stat().st_mtime_ns
    os.utime(
        index,
        ns=(source_updated_at + 1_000_000_000, source_updated_at + 1_000_000_000),
    )
    assert not api_run.frontend_needs_build(tmp_path)


def test_local_start_selects_an_available_port(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("GREENINVEST_PORT", raising=False)
    monkeypatch.setattr(
        api_run,
        "_port_is_available",
        lambda _host, port: port == 8001,
    )

    assert api_run.available_runtime_port("127.0.0.1", 8000) == 8001


def test_first_start_installs_and_builds_the_missing_frontend(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "package.json").write_text("{}", encoding="utf-8")
    commands: list[list[str]] = []

    def complete_build(command, *, cwd, check) -> None:
        assert cwd == tmp_path
        assert check is True
        commands.append(command)
        if command[-1] == "build":
            index = tmp_path / "frontend" / "out" / "index.html"
            index.parent.mkdir(parents=True)
            index.write_text("built", encoding="utf-8")

    monkeypatch.setattr(
        api_run,
        "_pnpm_command",
        lambda: ["corepack.cmd", "pnpm"],
    )
    monkeypatch.setattr(api_run.subprocess, "run", complete_build)

    index = api_run.ensure_frontend(tmp_path)

    assert index.is_file()
    assert commands == [
        ["corepack.cmd", "pnpm", "install", "--frozen-lockfile"],
        [
            "corepack.cmd",
            "pnpm",
            "--filter",
            "@greeninvest/web",
            "build",
        ],
    ]


def test_missing_frontend_page_gives_a_working_recovery_command() -> None:
    page = api_main._frontend_not_built_html()

    assert "python -m greeninvest" in page
    assert "old downloaded copy" in page
    assert "greeninvest-pakistan.vercel.app" in page
