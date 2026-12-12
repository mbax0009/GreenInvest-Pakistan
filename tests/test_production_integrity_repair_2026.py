from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from greeninvest.core.bill_targets import build_bill_target_result
from greeninvest.core.billing import billing_balance_error, calculate_billing
from greeninvest.core.confidence import assess_confidence
from greeninvest.core.constraints import (
    evaluate_constraints,
    failed_mandatory_constraints,
    failed_preference_constraints,
)
from greeninvest.core.models import (
    ApplianceEntry,
    BatteryPurpose,
    BillTargetMode,
    BillTargetRequirementMode,
    DecisionMode,
    EstimateMode,
    ExportSettlementRule,
    MonthlyEnergy,
    PriceSource,
    PrimaryGoal,
    RequirementMode,
    SavedPlanKind,
    SystemArchitecture,
)
from greeninvest.services.candidate_service import (
    build_recommendation_bundle,
    build_sizing_summary,
    evaluate_candidate_grid,
    evaluate_selected_plan,
)
from greeninvest.services.cost_catalogue_service import load_cost_catalogue
from greeninvest.services.data_service import city_details, load_city_data
from greeninvest.services.load_profile_service import (
    build_detailed_load_profile,
    future_monthly_energy_for_year,
)
from greeninvest.services.plan_contract_service import (
    build_authoritative_plan_contract,
    evaluation_for_plan,
)
from greeninvest.services.profile_service import default_plan_config
from greeninvest.services.report_service import (
    concise_report_markdown,
    configuration_json,
    report_json,
    summary_csv,
)
from greeninvest.services.saved_plan_service import (
    UNVERIFIED_HISTORICAL_RECORD,
    VERIFIED_FROZEN_CALCULATION,
    _payload_hash,
    _record_payload_for_hash,
    build_saved_exact_plan,
    imported_saved_plan_config,
    imported_saved_plan_payload,
    saved_plan_json,
)
from greeninvest.services.scenario_service import (
    _optimizer_seed_config,
    build_analysis_bundle,
)

ROOT = Path(__file__).resolve().parents[1]
CITIES = ROOT / "data" / "city_pvout.csv"
COSTS = ROOT / "data" / "default_costs.csv"


@pytest.fixture(scope="module")
def reference_data():
    return load_city_data(CITIES), load_cost_catalogue(COSTS)


def _small_grid(config, cities, costs):
    details = city_details(cities, config.city)
    pvout = float(details["pvout_kwh_per_kw_year"])
    selected = evaluate_selected_plan(
        config,
        pvout,
        costs,
        solar_resource_confidence="Low",
    )
    evaluations, counts = evaluate_candidate_grid(
        config,
        pvout,
        costs,
        solar_resource_confidence="Low",
        selected=selected,
        solar_sizes=(3.0, 5.0, 8.0),
        battery_sizes=(0.0, 5.0, 10.0),
        inverter_sizes=(3.0, 5.0, 8.0),
        use_safe_pruning=False,
    )
    return pvout, selected, evaluations, counts


def _base_requirements(cities, costs):
    return replace(
        default_plan_config(cities, costs),
        pv_inverter_rating_kw=0.0,
        backup_requirement_mode=RequirementMode.NOT_REQUIRED,
        budget_requirement_mode=RequirementMode.NOT_REQUIRED,
        export_requirement_mode=RequirementMode.NOT_REQUIRED,
        grid_import_requirement_mode=RequirementMode.NOT_REQUIRED,
        payback_requirement_mode=RequirementMode.NOT_REQUIRED,
        bill_coverage_requirement_mode=RequirementMode.NOT_REQUIRED,
        minimum_npv_requirement_mode=RequirementMode.NOT_REQUIRED,
        bill_target_requirement_mode=BillTargetRequirementMode.INFORMATIONAL,
        future_load_priority="Informational",
    )


@pytest.mark.parametrize(
    "changes",
    (
        {"budget_requirement_mode": RequirementMode.MANDATORY, "budget_pkr": 1_500_000},
        {
            "export_requirement_mode": RequirementMode.MANDATORY,
            "maximum_export_percent": 95.0,
        },
        {
            "grid_import_requirement_mode": RequirementMode.MANDATORY,
            "maximum_grid_import_percent": 100.0,
        },
        {
            "payback_requirement_mode": RequirementMode.MANDATORY,
            "maximum_payback_years": 100.0,
        },
        {
            "bill_coverage_requirement_mode": RequirementMode.MANDATORY,
            "minimum_bill_coverage_percent": 1.0,
        },
        {
            "minimum_npv_requirement_mode": RequirementMode.MANDATORY,
            "minimum_npv_pkr": -10_000_000.0,
        },
        {
            "bill_target_mode": BillTargetMode.TARGET_AVERAGE,
            "bill_target_requirement_mode": BillTargetRequirementMode.MANDATORY,
            "target_average_monthly_bill_pkr": 100_000.0,
        },
        {
            "bill_target_mode": BillTargetMode.MAXIMUM_PEAK,
            "bill_target_requirement_mode": BillTargetRequirementMode.MANDATORY,
            "maximum_peak_month_bill_pkr": 100_000.0,
        },
        {
            "backup_requirement_mode": RequirementMode.MANDATORY,
            "backup_hours_required": 1.0,
            "critical_load_kw": 0.2,
            "critical_surge_load_kw": 0.3,
            "battery_purpose": BatteryPurpose.BACKUP,
        },
        {
            "future_load_priority": "Mandatory",
            "future_load_start_year": 3,
            "future_monthly_consumption_kwh": (50.0,) * 12,
            "future_maximum_simultaneous_kw": 3.0,
            "future_maximum_surge_kw": 4.0,
        },
    ),
)
def test_every_mandatory_requirement_selects_only_from_universal_compliant_pool(
    reference_data,
    changes,
) -> None:
    cities, costs = reference_data
    config = replace(_base_requirements(cities, costs), **changes)
    _, selected, evaluations, _ = _small_grid(config, cities, costs)
    recommendations = build_recommendation_bundle(config, evaluations, selected)
    assert recommendations.mandatory_requirements_active
    assert recommendations.combined_plan is not None
    chosen = evaluation_for_plan(recommendations.combined_plan, evaluations)
    assert chosen is not None
    assert chosen.priced
    assert chosen.all_mandatory_constraints_met
    assert not chosen.failed_mandatory_constraints


def _evaluation_with_monthly_bills(
    evaluation,
    config,
    monthly_bills: tuple[float, ...],
    *,
    solar_size_delta: float = 0.0,
):
    assert evaluation.plan.billing is not None
    assert len(monthly_bills) == len(evaluation.plan.billing.monthly) == 12
    monthly = tuple(
        replace(
            row,
            bill_after_solar_pkr=value,
            gross_bill_reduction_pkr=row.bill_before_solar_pkr - value,
        )
        for row, value in zip(
            evaluation.plan.billing.monthly,
            monthly_bills,
            strict=True,
        )
    )
    annual_after = sum(monthly_bills)
    billing = replace(
        evaluation.plan.billing,
        monthly=monthly,
        bill_after_solar_pkr=annual_after,
        gross_bill_reduction_pkr=(
            evaluation.plan.billing.bill_before_solar_pkr - annual_after
        ),
    )
    plan = replace(
        evaluation.plan,
        system_size_kw=evaluation.plan.system_size_kw + solar_size_delta,
        billing=billing,
        first_year_bill_after_pkr=annual_after,
        first_year_bill_savings_pkr=(
            evaluation.plan.first_year_bill_before_pkr - annual_after
        ),
    )
    constraints = evaluate_constraints(plan, evaluation.backup, config)
    failures = failed_mandatory_constraints(constraints, config)
    return replace(
        evaluation,
        plan=plan,
        constraints=constraints,
        failed_mandatory_constraints=failures,
        all_mandatory_constraints_met=not failures,
    )


def test_peak_bill_rule_rejects_80k_month_even_when_average_is_below_15k(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        _base_requirements(cities, costs),
        bill_target_mode=BillTargetMode.MAXIMUM_PEAK,
        bill_target_requirement_mode=BillTargetRequirementMode.MANDATORY,
        maximum_peak_month_bill_pkr=15_000.0,
    )
    _, selected, _, _ = _small_grid(config, cities, costs)
    hidden_peak = _evaluation_with_monthly_bills(
        selected,
        config,
        (80_000.0,) + (8_000.0,) * 11,
    )
    compliant = _evaluation_with_monthly_bills(
        selected,
        config,
        (14_000.0,) * 12,
        solar_size_delta=0.5,
    )

    assert hidden_peak.plan.first_year_bill_after_pkr / 12 == pytest.approx(14_000)
    assert hidden_peak.constraints.average_bill_target_met
    assert not hidden_peak.constraints.peak_bill_target_met
    assert hidden_peak.failed_mandatory_constraints == ("peak bill target",)

    recommendations = build_recommendation_bundle(
        config,
        (hidden_peak, compliant),
        hidden_peak,
    )
    assert recommendations.combined_plan == compliant.plan
    assert recommendations.combined_plan != hidden_peak.plan
    chosen = evaluation_for_plan(
        recommendations.combined_plan, (hidden_peak, compliant)
    )
    assert chosen is compliant
    result = build_bill_target_result(
        config,
        recommendations,
        compliant,
        (hidden_peak, compliant),
        primary_plan=compliant.plan,
    )
    assert result.target_metric == "peak"
    assert result.target_bill_pkr == pytest.approx(15_000)
    assert result.evaluated_bill_pkr == pytest.approx(14_000)
    assert result.bill_target_gap_pkr == 0
    assert result.peak_month == compliant.plan.billing.monthly[0].month
    assert result.target_met

    no_feasible = build_recommendation_bundle(
        config,
        (hidden_peak,),
        hidden_peak,
    )
    assert no_feasible.combined_plan is None
    assert no_feasible.closest_non_compliant_plan == hidden_peak.plan
    diagnostic = build_bill_target_result(
        config,
        no_feasible,
        hidden_peak,
        (hidden_peak,),
    )
    assert diagnostic.evaluated_bill_pkr == pytest.approx(80_000)
    assert diagnostic.bill_target_gap_pkr == pytest.approx(65_000)
    assert diagnostic.peak_month == hidden_peak.plan.billing.monthly[0].month
    assert not diagnostic.target_met


def test_authoritative_evaluation_drives_exact_same_solar_battery_pair(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        _base_requirements(cities, costs),
        backup_requirement_mode=RequirementMode.MANDATORY,
        backup_hours_required=1.0,
        critical_load_kw=0.2,
        critical_surge_load_kw=0.3,
        battery_purpose=BatteryPurpose.BACKUP,
    )
    pvout, selected, evaluations, _ = _small_grid(config, cities, costs)
    recommendations = build_recommendation_bundle(config, evaluations, selected)
    sizing = build_sizing_summary(
        config,
        evaluations,
        selected,
        recommendations,
        costs,
        pvout,
    )
    contract, solar_only, with_battery = build_authoritative_plan_contract(
        config,
        optimizer_seed_plan=selected.plan,
        selected_quote_plan=None,
        sizing=sizing,
        recommendations=recommendations,
        evaluations=evaluations,
        future_ready_plan=None,
    )
    assert contract.primary_evaluation is not None
    assert contract.primary_evaluation.all_mandatory_constraints_met
    assert contract.primary_evaluation.plan is contract.primary_display_plan
    assert with_battery is contract.primary_display_plan
    assert with_battery.battery_size_kwh > 0
    assert solar_only.battery_size_kwh == 0
    assert solar_only.system_size_kw == pytest.approx(with_battery.system_size_kw)


def test_conflicting_mandatory_requirements_return_no_primary_recommendation(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        _base_requirements(cities, costs),
        budget_requirement_mode=RequirementMode.MANDATORY,
        budget_pkr=1.0,
        bill_target_mode=BillTargetMode.TARGET_AVERAGE,
        bill_target_requirement_mode=BillTargetRequirementMode.MANDATORY,
        target_average_monthly_bill_pkr=0.0,
    )
    pvout, selected, evaluations, _ = _small_grid(config, cities, costs)
    recommendations = build_recommendation_bundle(config, evaluations, selected)
    sizing = build_sizing_summary(
        config,
        evaluations,
        selected,
        recommendations,
        costs,
        pvout,
    )
    contract, _, _ = build_authoritative_plan_contract(
        config,
        optimizer_seed_plan=selected.plan,
        selected_quote_plan=None,
        sizing=sizing,
        recommendations=recommendations,
        evaluations=evaluations,
        future_ready_plan=None,
    )
    assert recommendations.combined_plan is None
    assert recommendations.closest_non_compliant_plan is not None
    assert recommendations.lowest_bill_plan is not None
    assert recommendations.financial_plan is not None
    assert recommendations.no_solution_reason == (
        "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS"
    )
    assert contract.primary_recommended_plan is None
    assert contract.primary_display_plan is None
    assert contract.primary_evaluation is None
    assert contract.closest_non_compliant_evaluation is not None
    assert (
        contract.closest_non_compliant_evaluation.plan
        == contract.closest_non_compliant_plan
    )
    assert contract.status == "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS"


@pytest.mark.parametrize(
    "changes",
    (
        {
            "budget_requirement_mode": RequirementMode.PREFERENCE,
            "budget_pkr": 600_000.0,
        },
        {
            "export_requirement_mode": RequirementMode.PREFERENCE,
            "maximum_export_percent": 90.0,
        },
        {
            "payback_requirement_mode": RequirementMode.PREFERENCE,
            "maximum_payback_years": 100.0,
        },
        {
            "bill_coverage_requirement_mode": RequirementMode.PREFERENCE,
            "minimum_bill_coverage_percent": 1.0,
        },
        {
            "budget_requirement_mode": RequirementMode.PREFERENCE,
            "budget_pkr": 1_000_000.0,
            "export_requirement_mode": RequirementMode.PREFERENCE,
            "maximum_export_percent": 90.0,
        },
    ),
)
def test_preferences_define_the_objective_pool_before_optimization(
    reference_data,
    changes,
) -> None:
    cities, costs = reference_data
    config = replace(
        _base_requirements(cities, costs),
        primary_goal=PrimaryGoal.MAXIMISE_SAVINGS,
        **changes,
    )
    _, selected, evaluations, _ = _small_grid(config, cities, costs)
    recommendations = build_recommendation_bundle(config, evaluations, selected)
    assert recommendations.combined_plan is not None
    chosen = evaluation_for_plan(recommendations.combined_plan, evaluations)
    assert chosen is not None
    preferred_pool = [
        item
        for item in evaluations
        if item.priced and not failed_preference_constraints(item.constraints, config)
    ]
    assert preferred_pool
    assert not failed_preference_constraints(chosen.constraints, config)
    assert recommendations.preferences_met_by_primary
    assert not recommendations.preference_tradeoff_required


def test_larger_battery_npv_winner_is_preserved_by_dominance_reduction(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        _base_requirements(cities, costs),
        primary_goal=PrimaryGoal.MAXIMISE_SAVINGS,
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
        import_tariff_pkr_kwh=200.0,
        export_rate_pkr_kwh=0.0,
        monthly_consumption_kwh=(2_000.0,) * 12,
        quick_monthly_consumption_kwh=(2_000.0,) * 12,
        daytime_energy_fraction=0.1,
        evening_energy_fraction=0.45,
        overnight_energy_fraction=0.45,
        battery_charge_power_kw=5.0,
        battery_max_discharge_kw=5.0,
    )
    details = city_details(cities, config.city)
    pvout = float(details["pvout_kwh_per_kw_year"])
    selected = evaluate_selected_plan(
        config,
        pvout,
        costs,
        solar_resource_confidence="Low",
    )
    results = []
    for reduced in (True, False):
        evaluations, counts = evaluate_candidate_grid(
            config,
            pvout,
            costs,
            solar_resource_confidence="Low",
            selected=selected,
            solar_sizes=(15.0, 20.0),
            battery_sizes=(5.0, 10.0, 20.0),
            inverter_sizes=(5.0, 10.0, 20.0),
            use_safe_pruning=reduced,
        )
        recommendation = build_recommendation_bundle(
            config,
            evaluations,
            selected,
        )
        winner = recommendation.financial_plan
        assert winner is not None
        smaller = next(
            item.plan
            for item in evaluations
            if item.plan.system_size_kw == 15
            and item.plan.battery_size_kwh == 5
            and item.plan.inverter_rating_kw == 5
        )
        assert winner.battery_size_kwh == 20
        assert winner.cash_npv_pkr - smaller.cash_npv_pkr > 100_000
        results.append((winner, counts))
    reduced_winner, reduced_counts = results[0]
    exhaustive_winner, exhaustive_counts = results[1]
    assert reduced_counts.mathematically_dominated > 0
    assert exhaustive_counts.mathematically_dominated == 0
    assert (
        reduced_winner.system_size_kw,
        reduced_winner.battery_size_kwh,
        reduced_winner.inverter_rating_kw,
        reduced_winner.cash_npv_pkr,
    ) == pytest.approx(
        (
            exhaustive_winner.system_size_kw,
            exhaustive_winner.battery_size_kwh,
            exhaustive_winner.inverter_rating_kw,
            exhaustive_winner.cash_npv_pkr,
        )
    )


def _appliance(
    appliance_id: str,
    running_w: float,
    starting_w: float,
    *,
    group: str | None = None,
    future_quantity: int = 0,
    start_year: int | None = None,
) -> ApplianceEntry:
    return ApplianceEntry(
        appliance_id=appliance_id,
        category="Motor",
        name=appliance_id,
        quantity=1,
        running_power_w_each=running_w,
        starting_power_w_each=starting_w,
        hours_per_day=1,
        days_per_week=7,
        simultaneity_group=group,
        maximum_simultaneous_quantity=1,
        maximum_simultaneous_starting_quantity=1,
        current_quantity=1,
        future_additional_quantity=future_quantity,
        future_start_year=start_year,
    )


def test_blank_groups_are_independent_and_independent_motor_starts_sum() -> None:
    summary = build_detailed_load_profile(
        (
            _appliance("pump-a", 1_000, 2_000),
            _appliance("pump-b", 800, 2_000),
        )
    )
    assert summary.estimated_maximum_simultaneous_kw == pytest.approx(1.8)
    assert summary.estimated_maximum_surge_kw == pytest.approx(4.0)


def test_same_explicit_group_is_mutually_exclusive_for_running_and_starting() -> None:
    summary = build_detailed_load_profile(
        (
            _appliance("duty-pump", 1_000, 2_000, group="Duty/standby"),
            _appliance("standby-pump", 800, 2_000, group="duty/STANDBY"),
        )
    )
    assert summary.estimated_maximum_simultaneous_kw == pytest.approx(1.0)
    assert summary.estimated_maximum_surge_kw == pytest.approx(2.0)


def test_future_power_is_current_plus_additions_and_growth_starts_at_activation(
    reference_data,
) -> None:
    cities, costs = reference_data
    entries = (
        _appliance("current", 1_000, 1_000),
        _appliance("ev-year-3", 2_000, 2_000, future_quantity=1, start_year=3),
        _appliance("pump-year-8", 3_000, 3_000, future_quantity=1, start_year=8),
    )
    summary = build_detailed_load_profile(entries)
    assert summary.combined_future_maximum_simultaneous_kw == pytest.approx(6.0)
    config = replace(
        default_plan_config(cities, costs),
        estimate_mode=EstimateMode.DETAILED,
        appliance_entries=entries,
        future_load_growth_percent=10.0,
    )
    assert sum(future_monthly_energy_for_year(config, 2)) == 0
    year_3 = sum(future_monthly_energy_for_year(config, 3))
    year_4 = sum(future_monthly_energy_for_year(config, 4))
    year_7 = sum(future_monthly_energy_for_year(config, 7))
    year_8 = sum(future_monthly_energy_for_year(config, 8))
    assert year_4 == pytest.approx(year_3 * 1.1)
    assert year_7 == pytest.approx(year_3 * 1.1**4)
    assert year_8 > year_7


def _energy(month: str, *, imports: float, exports: float) -> MonthlyEnergy:
    return MonthlyEnergy(
        month=month,
        consumption_kwh=imports,
        generation_kwh=exports,
        direct_self_use_kwh=0,
        solar_to_battery_kwh=0,
        battery_to_load_kwh=0,
        battery_losses_kwh=0,
        export_kwh=exports,
        grid_import_kwh=imports,
        curtailed_solar_kwh=0,
        change_in_stored_energy_kwh=0,
        outage_unserved_energy_kwh=0,
    )


def test_annual_credit_bank_is_chronological_and_energy_only(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        export_settlement_rule=ExportSettlementRule.ANNUAL_SETTLEMENT,
        export_credit_eligible_components=("energy",),
        import_tariff_pkr_kwh=10,
        export_rate_pkr_kwh=10,
        fixed_monthly_charge_pkr=500,
        export_credit_carry_forward=False,
    )
    months = tuple(
        _energy(str(month), imports=100, exports=100 if month == 12 else 0)
        for month in range(1, 13)
    )
    result = calculate_billing(config, months)
    assert result.monthly[0].applied_export_credit_pkr == 0
    assert result.monthly[-1].applied_export_credit_pkr == pytest.approx(1_000)
    assert result.monthly[-1].bill_after_solar_pkr == pytest.approx(500)
    assert billing_balance_error(result) < 1e-6


def test_quote_values_are_cleared_from_independent_optimizer_seed(
    reference_data,
) -> None:
    cities, costs = reference_data
    quoted = replace(
        default_plan_config(cities, costs),
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        selected_system_size_kw=20,
        pv_inverter_rating_kw=3,
        battery_inverter_continuous_kw=2,
        battery_inverter_surge_kw=3,
        system_architecture=SystemArchitecture.UNKNOWN,
        quote_battery_chemistry="unsupported quoted chemistry",
        quote_included_components=("inverter",),
    )
    details = city_details(cities, quoted.city)
    seed = _optimizer_seed_config(
        quoted,
        float(details["pvout_kwh_per_kw_year"]),
        costs,
    )
    assert seed.decision_mode == DecisionMode.RECOMMEND_SYSTEM
    assert seed.pv_inverter_rating_kw == 0
    assert seed.battery_inverter_continuous_kw == 0
    assert seed.battery_inverter_surge_kw == 0
    assert seed.quote_battery_chemistry == ""
    assert seed.quote_included_components == ()
    assert seed.system_architecture != SystemArchitecture.UNKNOWN


def test_saved_plan_supports_frozen_and_current_data_paths(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        decision_mode=DecisionMode.REEVALUATE_SAVED_EXACT,
        recommend_size=False,
        selected_system_size_kw=5,
        battery_required=False,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    plan = bundle.plan_contract.primary_display_plan
    assert plan is not None
    record = build_saved_exact_plan(
        name="Frozen evidence",
        kind=SavedPlanKind.RECOMMENDED_PLAN,
        bundle=bundle,
        plan=plan,
        saved_at="2026-07-27T12:00:00+05:00",
        calculation_timestamp="2026-07-27T12:00:00+05:00",
    )
    encoded = saved_plan_json(record).encode("utf-8")
    frozen = imported_saved_plan_payload(encoded)
    name, kind, reevaluation = imported_saved_plan_config(encoded)
    assert frozen["calculation_identity"] == plan.identifiers.configuration_hash
    assert frozen["component_cost_ledger"]["upfront_cost_pkr"] == plan.upfront_cost_pkr
    assert frozen["price_evidence"]
    assert frozen["catalogue_file_sha256"]
    assert frozen["city_data_file_sha256"]
    assert frozen["result_hash"]
    assert frozen["record_integrity_hash"]
    assert frozen["integrity_status"] == VERIFIED_FROZEN_CALCULATION
    assert frozen["integrity_errors"] == []
    assert name == "Frozen evidence"
    assert kind == SavedPlanKind.RECOMMENDED_PLAN
    assert reevaluation.decision_mode == DecisionMode.REEVALUATE_SAVED_EXACT
    assert not reevaluation.recommend_size
    rechecked = build_analysis_bundle(reevaluation, cities, costs)
    rechecked_plan = rechecked.plan_contract.primary_display_plan
    assert rechecked_plan is not None
    assert rechecked_plan.system_size_kw == plan.system_size_kw
    assert rechecked_plan.battery_size_kwh == plan.battery_size_kwh
    assert rechecked_plan.pv_inverter_rating_kw == plan.pv_inverter_rating_kw
    assert rechecked_plan.system_architecture == plan.system_architecture
    assert rechecked.candidate_counts.fully_evaluated == 1
    assert len(rechecked.candidate_summaries) == 1
    assert len(rechecked.retained_evaluations) == 1
    assert rechecked.future_ready_plan is None

    tampered = json.loads(encoded)
    tampered["exact_plan"]["upfront_cost_pkr"] += 1
    unverified = imported_saved_plan_payload(json.dumps(tampered).encode("utf-8"))
    assert unverified["integrity_status"] == UNVERIFIED_HISTORICAL_RECORD
    assert unverified["integrity_errors"]

    ledger_tampered = json.loads(encoded)
    ledger_tampered["exact_plan"]["monthly_energy"][0]["generation_kwh"] += 1
    ledger_tampered["result_hash"] = _payload_hash(ledger_tampered["exact_plan"])
    ledger_tampered["record_integrity_hash"] = _payload_hash(
        _record_payload_for_hash(ledger_tampered)
    )
    ledger_unverified = imported_saved_plan_payload(
        json.dumps(ledger_tampered).encode("utf-8")
    )
    assert ledger_unverified["integrity_status"] == UNVERIFIED_HISTORICAL_RECORD
    assert any(
        "does not balance generation" in error
        for error in ledger_unverified["integrity_errors"]
    )


def test_saved_plan_json_is_valid_json(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        decision_mode=DecisionMode.REEVALUATE_SAVED_EXACT,
        recommend_size=False,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    plan = bundle.plan_contract.primary_display_plan
    assert plan is not None
    record = build_saved_exact_plan(
        name="Evidence",
        kind=SavedPlanKind.RECOMMENDED_PLAN,
        bundle=bundle,
        plan=plan,
        saved_at="2026-07-27T12:00:00+05:00",
        calculation_timestamp="2026-07-27T12:00:00+05:00",
    )
    assert json.loads(saved_plan_json(record))["record_type"] == (
        "greeninvest_saved_exact_plan"
    )


def test_no_feasible_state_is_consistent_across_all_export_surfaces(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        _base_requirements(cities, costs),
        decision_mode=DecisionMode.REEVALUATE_SAVED_EXACT,
        recommend_size=False,
        budget_requirement_mode=RequirementMode.MANDATORY,
        budget_pkr=1.0,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    assert bundle.plan_contract.primary_display_plan is None
    assert bundle.selected is None
    assert bundle.selected_evaluation is None
    assert bundle.sizing.selected is None
    assert bundle.sizing.recommended is None
    assert bundle.sizing.quotation_sizes_kw == ()
    assert bundle.decision.recommended_plan is None
    assert bundle.decision.consumer_decision.recommended_plan is None
    config_payload = json.loads(configuration_json(bundle))
    evidence_payload = json.loads(report_json(bundle, "2026-07-27T12:00:00+05:00"))
    assert config_payload["primary_plan"] is None
    assert evidence_payload["primary_plan"] is None
    assert evidence_payload["closest_non_compliant_plan"] is not None
    assert "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS" in summary_csv(bundle)
    assert "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS" in (
        concise_report_markdown(bundle, "2026-07-27T12:00:00+05:00")
    )


def test_monthly_profile_caps_dispatch_confidence_and_architecture_is_disclosed(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        city_profile_source=(
            "GreenInvest climate-zone screening distribution derived from annual "
            "PVOUT; not measured monthly data"
        ),
    )
    confidence = assess_confidence(
        config,
        solar_resource_confidence="A",
        catalogue_supported=True,
        price_source=PriceSource.REFERENCE_CATALOGUE,
        price_confidence="Low",
    )
    assert confidence.solar_resource.level == "Moderate"
    assert confidence.monthly_solar_profile is not None
    assert confidence.monthly_solar_profile.level == "Low"
    assert confidence.dispatch is not None
    assert confidence.dispatch.level == "Low"

    exact = replace(
        config,
        decision_mode=DecisionMode.REEVALUATE_SAVED_EXACT,
        recommend_size=False,
    )
    bundle = build_analysis_bundle(exact, cities, costs)
    payload = json.loads(report_json(bundle, "2026-07-27T12:00:00+05:00"))
    assert any(
        "do not compare architecture alternatives" in limitation
        for limitation in payload["limitations"]
    )
