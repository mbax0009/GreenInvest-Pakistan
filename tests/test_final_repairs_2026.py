from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from greeninvest.core.confidence import assess_confidence
from greeninvest.core.models import (
    BatteryPurpose,
    PriceSource,
    RequirementMode,
    SavedPlanKind,
)
from greeninvest.services.candidate_service import (
    evaluate_compact_candidate_grid,
    evaluate_selected_plan,
)
from greeninvest.services.cost_catalogue_service import load_cost_catalogue
from greeninvest.services.cost_service import estimate_equipment_cost
from greeninvest.services.data_service import city_details, load_city_data
from greeninvest.services.profile_service import default_plan_config
from greeninvest.services.saved_plan_service import build_saved_exact_plan
from greeninvest.services.scenario_service import (
    build_analysis_bundle,
    build_recommendation_config,
)

ROOT = Path(__file__).resolve().parents[1]
CITIES = load_city_data(ROOT / "data" / "city_pvout.csv")
COSTS = load_cost_catalogue(ROOT / "data" / "default_costs.csv")


def test_large_backup_recommendation_scales_battery_power() -> None:
    base = default_plan_config(CITIES, COSTS)
    pvout = float(city_details(CITIES, base.city)["pvout_kwh_per_kw_year"])
    requirements = replace(
        base,
        critical_load_kw=5.9,
        critical_surge_load_kw=8.0,
        backup_hours_required=12.0,
        backup_requirement_mode=RequirementMode.MANDATORY,
        battery_purpose=BatteryPurpose.FINANCIAL_AND_BACKUP,
        budget_requirement_mode=RequirementMode.NOT_REQUIRED,
    )
    optimizer = build_recommendation_config(requirements, pvout, COSTS)
    assert optimizer.battery_size_kwh >= 150
    assert optimizer.battery_max_discharge_kw == optimizer.battery_size_kwh
    assert optimizer.battery_charge_power_kw == optimizer.battery_size_kwh

    selected = evaluate_selected_plan(
        optimizer,
        pvout,
        COSTS,
        solar_resource_confidence="B",
    )
    summaries, _, _ = evaluate_compact_candidate_grid(
        optimizer,
        pvout,
        COSTS,
        solar_resource_confidence="B",
        selected=selected,
        solar_sizes=(20.0, 50.0, 100.0),
        battery_sizes=(150.0, 157.5, 165.0),
        inverter_sizes=(8.0, 10.0, 20.0),
    )
    assert any(item.mandatory_met for item in summaries)


def test_generic_component_pricing_includes_installed_scope() -> None:
    base = default_plan_config(CITIES, COSTS)
    pvout = float(city_details(CITIES, base.city)["pvout_kwh_per_kw_year"])
    optimizer = build_recommendation_config(base, pvout, COSTS)
    estimate = estimate_equipment_cost(
        optimizer,
        COSTS,
        solar_size_kw=5.7,
        battery_size_kwh=0.0,
        inverter_size_kw=5.0,
    )
    component_map = dict(estimate.components)
    assert component_map["Solar panels"] == 235_125
    assert component_map["PV inverter"] > 0
    assert component_map["Structure, balance of system and installation"] > 0
    pv = next(
        row for row in estimate.price_evidence if row.equipment_type == "pv_inverter"
    )
    assert pv.requested_size == 6  # 5.7 kWp rounds up to a standard 6 kW inverter.
    assert estimate.total_cost_pkr == 625_760


def test_saved_comparison_plan_rebuilds_exact_decision_evidence() -> None:
    bundle = build_analysis_bundle(default_plan_config(CITIES, COSTS), CITIES, COSTS)
    alternative = max(
        (item.plan for item in bundle.retained_evaluations),
        key=lambda plan: plan.system_size_kw,
    )
    record = build_saved_exact_plan(
        name="Exact comparison",
        kind=SavedPlanKind.COMPARISON_ALTERNATIVE,
        bundle=bundle,
        plan=alternative,
        saved_at="2026-08-01T12:00:00+05:00",
        calculation_timestamp="2026-08-01T12:00:00+05:00",
    )
    consumer = record.snapshot.decision.consumer_decision
    assert consumer is not None
    assert consumer.solar_decision.recommended_size_kw == alternative.system_size_kw
    assert record.snapshot.bill_target is not None
    assert record.snapshot.bill_target.evaluation_configuration_hash == (
        alternative.identifiers.configuration_hash
    )
    assert record.snapshot.recommendations is not None
    assert record.snapshot.recommendations.financial_plan is None
    assert record.snapshot.recommendations.cheapest_bill_target_plan is None
    assert record.snapshot.sizing.recommended is None
    assert record.snapshot.sizing.primary_objective_label == (
        "Saved exact plan (not re-optimized)"
    )


def test_component_price_edits_change_total_without_bos_cancellation(
    tmp_path: Path,
) -> None:
    base = default_plan_config(CITIES, COSTS)

    def edited_catalogue(*, panel_rate: float, pv_5kw: float):
        frame = pd.read_csv(
            ROOT / "data" / "default_costs.csv",
            dtype=str,
            keep_default_na=False,
        )
        frame.loc[
            frame["record_id"] == "MARKET-PANEL-RATE-001",
            "cost_per_unit_pkr",
        ] = str(panel_rate)
        frame.loc[
            frame["record_id"] == "MARKET-PV-005",
            "total_cost_pkr",
        ] = str(pv_5kw)
        path = tmp_path / f"costs-{panel_rate}-{pv_5kw}.csv"
        frame.to_csv(path, index=False)
        return load_cost_catalogue(path)

    low_panel = estimate_equipment_cost(
        base,
        edited_catalogue(panel_rate=20, pv_5kw=170_000),
        solar_size_kw=5.7,
        battery_size_kwh=0,
        inverter_size_kw=5,
    )
    normal = estimate_equipment_cost(
        base,
        edited_catalogue(panel_rate=41.25, pv_5kw=170_000),
        solar_size_kw=5.7,
        battery_size_kwh=0,
        inverter_size_kw=5,
    )
    high_inverter = estimate_equipment_cost(
        base,
        edited_catalogue(panel_rate=41.25, pv_5kw=300_000),
        solar_size_kw=5.7,
        battery_size_kwh=0,
        inverter_size_kw=5,
    )

    assert low_panel.total_cost_pkr < normal.total_cost_pkr
    assert high_inverter.total_cost_pkr > normal.total_cost_pkr
    assert (
        dict(low_panel.components)["Structure, balance of system and installation"]
        == dict(normal.components)["Structure, balance of system and installation"]
    )


def test_mandatory_backup_has_real_same_solar_solar_only_counterfactual() -> None:
    config = replace(
        default_plan_config(CITIES, COSTS),
        critical_load_kw=5.9,
        critical_surge_load_kw=8.0,
        backup_hours_required=12.0,
        backup_requirement_mode=RequirementMode.MANDATORY,
        battery_purpose=BatteryPurpose.FINANCIAL_AND_BACKUP,
        budget_requirement_mode=RequirementMode.NOT_REQUIRED,
        allow_custom_commercial_storage=True,
    )
    bundle = build_analysis_bundle(config, CITIES, COSTS)
    assert bundle.selected is not None
    assert bundle.selected.battery_size_kwh > 0
    assert bundle.solar_only is not None
    assert bundle.solar_only.battery_size_kwh == 0
    assert bundle.solar_only.system_size_kw == bundle.selected.system_size_kw
    assert bundle.decision.decision_code != "MORE_INFORMATION_REQUIRED"


def test_financial_role_is_highest_npv_and_no_target_role_is_absent() -> None:
    bundle = build_analysis_bundle(default_plan_config(CITIES, COSTS), CITIES, COSTS)
    assert bundle.recommendations is not None
    financial = bundle.recommendations.financial_plan
    assert financial is not None
    assert financial.cash_npv_pkr == max(
        item.plan.cash_npv_pkr for item in bundle.retained_evaluations if item.priced
    )
    assert bundle.recommendations.cheapest_bill_target_plan is None
    assert bundle.bill_target is not None
    assert bundle.bill_target.target_solar_size_kw is None


def test_confidence_can_rise_above_low_when_evidence_improves() -> None:
    config = replace(
        default_plan_config(CITIES, COSTS),
        load_data_source="Detailed appliance inventory",
        city_monthly_profile_confidence="Medium",
        tariff_manual_override=True,
        battery_required=False,
    )
    confidence = assess_confidence(
        config,
        solar_resource_confidence="A",
        catalogue_supported=True,
        price_source=PriceSource.INTERPOLATED_CATALOGUE,
        price_confidence="Medium",
    )
    assert confidence.overall.level == "Moderate"
