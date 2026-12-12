from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from greeninvest.config.model_version import MODEL_VERSION
from greeninvest.services.comparison_service import generate_comparison
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.services.report_service import (
    configuration_json,
    report_json,
    summary_csv,
)
from greeninvest.services.research_service import (
    portfolio_sensitivity,
    quality_report,
    with_output_metadata,
)
from greeninvest.services.scenario_service import build_analysis_bundle
from greeninvest.services.simulation_service import (
    assumption_table,
    run_sensitivity,
    run_uncertainty,
)
from greeninvest.ui.formatting import format_estimated_price
from greeninvest.ui.state import default_plan_config

ROOT = Path(__file__).resolve().parents[1]


def test_low_confidence_prices_are_rounded_and_labelled_as_approximate() -> None:
    assert (
        format_estimated_price(1_643_219, "Low")
        == "estimated PKR 15.0 lakh–PKR 18.0 lakh"
    )
    assert format_estimated_price(1_643_219, "Moderate") == "PKR 16.4 lakh"


def test_all_research_outputs_receive_v3_metadata_and_configuration_identity() -> None:
    source = pd.DataFrame(
        [
            {
                "configuration_hash": "config-a",
                "cash_npv_pkr": 100_000,
                "upfront_cost_pkr": 500_000,
            },
            {
                "configuration_hash": "config-b",
                "cash_npv_pkr": 200_000,
                "upfront_cost_pkr": 600_000,
            },
        ]
    )

    for derived in (quality_report(source), portfolio_sensitivity(source)):
        output = with_output_metadata(derived)
        assert output["model_version"].notna().all()
        assert output["schema_version"].eq("3.0").all()
        assert output["tariff_version"].notna().all()
        assert output["cost_data_version"].notna().all()
        assert output["solar_resource_data_version"].notna().all()
        assert output["generated_timestamp_utc"].notna().all()
        assert output["configuration_hash"].notna().all()
        assert output["configuration_hash_kind"].eq("source-set-sha256").all()


@pytest.fixture
def loaded():
    cities = load_city_data(ROOT / "data" / "city_pvout.csv")
    costs = load_cost_data(ROOT / "data" / "default_costs.csv")
    config = default_plan_config(cities, costs)
    bundle = build_analysis_bundle(config, cities, costs)
    return cities, costs, config, bundle


def test_default_plan_builds_without_generated_outputs(loaded) -> None:
    _, _, config, bundle = loaded

    assert bundle.config.estimate_mode == config.estimate_mode
    assert bundle.config.monthly_consumption_kwh == config.quick_monthly_consumption_kwh
    assert bundle.config.load_data_source == "Average monthly estimate"
    assert bundle.config.appliance_inventory_hash
    assert bundle.selected.identifiers.configuration_hash
    assert bundle.decision.recommended_actions
    assert bundle.decision.confidence_reasons


def test_comparison_has_friendly_labels_and_constraints(loaded) -> None:
    cities, costs, config, bundle = loaded
    frame = generate_comparison(config, bundle, cities, costs)

    assert "Primary recommendation" in set(frame["Role"])
    assert "Your selected configuration" not in set(frame["Role"])
    assert all(
        value == "PASS" or "diagnostic alternative" in value
        for value in frame["Mandatory compliance"]
    )
    assert frame["Failed mandatory requirements"].notna().all()
    assert {
        "Average bill (PKR/month)",
        "Peak bill (PKR/month)",
        "Peak month",
        "Configuration hash",
        "Result hash",
        "Violation evidence",
    } <= set(frame.columns)


def test_report_downloads_identify_selected_configuration(loaded) -> None:
    _, _, _, bundle = loaded
    payload = json.loads(configuration_json(bundle))
    public_report = json.loads(report_json(bundle, "2026-01-01T00:00:00+05:00"))
    csv_text = summary_csv(bundle)

    assert payload["model_version"] == MODEL_VERSION
    assert (
        payload["configuration_hash"] == bundle.selected.identifiers.configuration_hash
    )
    assert MODEL_VERSION in csv_text
    assert bundle.selected.identifiers.configuration_hash in csv_text
    assert public_report["risks"] == [
        {
            "affected_result": risk.affected_result,
            "approximate_impact": risk.approximate_impact,
            "category": risk.category,
            "issue": risk.issue,
            "metric": risk.metric,
            "response": risk.response,
            "status": risk.status,
            "why_it_matters": risk.why_it_matters,
        }
        for risk in bundle.risks
    ]
    assert len(public_report["validation"]) == len(bundle.validation)
    assert "sizing" in public_report
    assert "recommendation_context" in public_report
    assert "backup_ladder" in public_report
    assert "future_strategies" in public_report
    battery = public_report["battery_analysis"]
    assert battery["evaluation_role"] == "primary recommendation"
    assert battery["formula"]["required_delivered_energy_kwh"] == pytest.approx(
        battery["formula"]["critical_load_kw"] * battery["formula"]["target_hours"]
    )
    assert battery["formula"]["required_nominal_battery_kwh"] >= 0
    assert battery["power_checks"]["minimum_inverter_continuous_kw"] >= 0
    assert battery["backup"]["expected_soc_case"] is not None
    assert battery["recharge"]["maximum_recharge_days"] > 0
    if battery["incremental_finance"] is not None:
        assert battery["lcos"]["discounted_delivered_energy_kwh"] >= 0
    tariff = public_report["tariff_assumptions"]
    assert tariff["customer_category"] == "Residential"
    assert len(tariff["schedule"]) == 9
    assert tariff["schedule"][-1]["upper_kwh"] is None
    assert tariff["schedule"][-1]["fixed_grid_charge_pkr"] == 75
    assert "taxes" in tariff["disclosure"].casefold()


def test_uncertainty_discloses_runs_seed_and_sampled_inputs(loaded) -> None:
    _, _, config, _ = loaded
    result = run_uncertainty(
        config,
        1_550,
        simulations=100,
        random_seed=42,
    )

    assert result.valid_runs + result.failed_runs == 100
    assert result.random_seed == 42
    assert len(result.runs) == 100
    assert len(result.assumptions) == result.valid_runs
    assert "solar_resource_multiplier" in result.runs
    assert result.standard_error_percentage_points >= 0
    assert all(-1 <= value <= 1 for _, value in result.driver_correlations)
    assert tuple(name for name, _ in result.driver_correlations[:4]) == (
        result.leading_drivers
    )


def test_simulation_assumption_table_is_auditable() -> None:
    table = assumption_table()

    assert {
        "Variable",
        "Distribution",
        "Lower",
        "Central",
        "Upper",
        "Rationale",
        "Correlation group",
    } <= set(table.columns)
    assert table["Rationale"].str.len().gt(0).all()


def test_sensitivity_returns_only_supported_drivers(loaded) -> None:
    _, _, config, _ = loaded
    frame = run_sensitivity(config, 1_550)

    assert not frame.empty
    assert frame["NPV swing"].ge(0).all()
    assert {
        "Input unit",
        "Base input",
        "Lower input",
        "Upper input",
        "Lower NPV change",
        "Upper NPV change",
    } <= set(frame.columns)
    assert frame["Base input"].ge(0).all()
    assert frame["Lower input"].le(frame["Upper input"]).all()
    assert "self_consumption_case" not in frame.columns
