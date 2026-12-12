from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

from greeninvest.core.backup import practical_capacity_range
from greeninvest.core.battery_model import (
    calculate_backup,
    calculate_incremental_battery_finance,
    calculate_lcos,
)
from greeninvest.core.billing import billing_balance_error, calculate_billing
from greeninvest.core.constraints import failed_preference_constraints
from greeninvest.core.energy import (
    battery_balance_error,
    generation_balance_error,
    load_balance_error,
)
from greeninvest.core.identifiers import configuration_hash
from greeninvest.core.models import (
    BackupInputs,
    BatteryPurpose,
    DecisionMode,
    ExportSettlementRule,
    MonthlyEnergy,
    PrimaryGoal,
    RequirementMode,
)
from greeninvest.core.sizing import minimum_solar_size_for_load_coverage
from greeninvest.core.solar_model import calculate_screening_plan
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.services.monthly_data_service import (
    monthly_template_csv,
    validate_monthly_csv,
)
from greeninvest.services.scenario_service import build_analysis_bundle
from greeninvest.ui.state import default_plan_config, seasonal_values

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def reference_data():
    return (
        load_city_data(ROOT / "data" / "city_pvout.csv"),
        load_cost_data(ROOT / "data" / "default_costs.csv"),
    )


@pytest.fixture(scope="module")
def observed_config(reference_data):
    cities, costs = reference_data
    base = default_plan_config(cities, costs)
    return replace(
        base,
        city="Rawalpindi/Islamabad",
        province="Punjab/ICT",
        quick_monthly_consumption_kwh=(4_520.0,) * 12,
        monthly_consumption_kwh=(4_520.0,) * 12,
        load_data_source="Average monthly estimate",
        primary_goal=PrimaryGoal.REDUCE_BILL,
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        selected_system_size_kw=20,
        solar_quote_pkr=1_800_000,
        budget_pkr=5_000_000,
        budget_requirement_mode=RequirementMode.MANDATORY,
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL_AND_BACKUP,
        backup_requirement_mode=RequirementMode.MANDATORY,
        battery_size_kwh=30,
        battery_total_cost_pkr=2_000_000,
        battery_max_discharge_kw=10,
        battery_charge_power_kw=10,
        inverter_rating_kw=20,
        inverter_surge_rating_kw=30,
        critical_load_kw=5.9,
        critical_surge_load_kw=7.0,
        backup_hours_required=12,
        maximum_recharge_days=3,
    )


@pytest.fixture(scope="module")
def observed_bundle(reference_data, observed_config):
    cities, costs = reference_data
    return build_analysis_bundle(observed_config, cities, costs)


def test_observed_scenario_is_reproduced_before_correction(observed_bundle) -> None:
    backup = observed_bundle.plan_contract.exact_quote_evaluation.backup
    assert backup.estimated_backup_hours == pytest.approx(2.2881, rel=1e-3)
    assert backup.required_battery_capacity_kwh == pytest.approx(157.333, rel=1e-3)
    assert backup.minimum_inverter_kw == pytest.approx(7.375)
    assert observed_bundle.sizing.raw_load_matched_size_kw == pytest.approx(
        42.0956,
        rel=1e-3,
    )


def test_observed_scenario_returns_no_fully_compliant_plan(
    observed_bundle,
) -> None:
    assert observed_bundle.decision.decision_code == "NO_FULLY_COMPLIANT_PLAN"
    assert observed_bundle.recommendations.combined_plan is None
    assert "battery energy" in (
        observed_bundle.plan_contract.exact_quote_evaluation.failed_mandatory_constraints
    )


def test_selected_plan_is_not_automatically_recommended(observed_bundle) -> None:
    recommendations = observed_bundle.recommendations
    assert recommendations.selected_plan is None
    assert observed_bundle.selected is None
    assert observed_bundle.selected_evaluation is None
    assert observed_bundle.plan_contract.exact_quote_plan is not None
    assert observed_bundle.plan_contract.closest_non_compliant_plan is not None
    assert observed_bundle.plan_contract.primary_display_plan is None
    assert recommendations.no_solution_reason is not None
    assert observed_bundle.decision.headline != (
        "Your selected size is a reasonable screening fit"
    )


def test_financial_plan_may_be_backup_inadequate(observed_bundle) -> None:
    financial = observed_bundle.recommendations.financial_plan
    assert financial is not None
    matching = next(
        item
        for item in observed_bundle.retained_evaluations
        if item.plan.identifiers.configuration_hash
        == financial.identifiers.configuration_hash
    )
    assert not matching.all_mandatory_constraints_met
    backup_failures = {
        "backup hours",
        "battery energy",
        "battery inverter continuous power",
        "battery inverter surge power",
        "battery discharge power",
        "approximate daily recharge",
    }
    assert backup_failures.intersection(matching.failed_mandatory_constraints)
    assert observed_bundle.recommendations.combined_plan is None


def test_30_kwh_cannot_be_combined_for_131_kwh_requirement(
    observed_bundle,
) -> None:
    combined = observed_bundle.recommendations.combined_plan
    assert combined is None or combined.battery_size_kwh > 30


def test_catalogue_support_is_reported_separately_from_load_match(
    observed_bundle,
) -> None:
    sizing = observed_bundle.sizing
    assert sizing.catalogue_maximum_size_kw == 4_000
    assert sizing.load_matched_size_kw < sizing.catalogue_maximum_size_kw
    assert not sizing.catalogue_limited
    assert "priced range" in sizing.candidate_limit_message


def test_combined_plan_never_fails_mandatory_backup(
    reference_data,
    observed_config,
) -> None:
    cities, costs = reference_data
    feasible = replace(
        observed_config,
        monthly_consumption_kwh=(1_500.0,) * 12,
        critical_load_kw=0.8,
        critical_surge_load_kw=1.5,
        backup_hours_required=2,
        budget_pkr=20_000_000,
        maximum_recharge_days=10,
    )
    bundle = build_analysis_bundle(feasible, cities, costs)
    combined = bundle.recommendations.combined_plan
    assert combined is not None
    evaluation = next(
        item
        for item in bundle.retained_evaluations
        if item.plan.identifiers.configuration_hash
        == combined.identifiers.configuration_hash
    )
    assert evaluation.constraints.backup_hours_met
    assert evaluation.constraints.battery_energy_met
    assert evaluation.constraints.inverter_continuous_power_met
    assert evaluation.constraints.inverter_surge_power_met


def test_available_soft_preferences_are_respected_before_objective(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = default_plan_config(cities, costs)
    bundle = build_analysis_bundle(config, cities, costs)
    combined = bundle.recommendations.combined_plan
    assert combined is not None
    evaluation = next(
        item
        for item in bundle.retained_evaluations
        if item.plan.identifiers.configuration_hash
        == combined.identifiers.configuration_hash
    )
    missed = failed_preference_constraints(evaluation.constraints, config)
    assert missed == ()
    assert bundle.recommendations.preferences_met_by_primary
    assert not bundle.recommendations.preference_tradeoff_required


def test_no_budget_and_backup_solution_reports_conflict(
    reference_data,
    observed_config,
) -> None:
    cities, costs = reference_data
    bundle = build_analysis_bundle(
        replace(observed_config, maximum_recharge_days=10),
        cities,
        costs,
    )
    assert bundle.recommendations.backup_compliant_plan is not None
    assert bundle.recommendations.combined_plan is None
    assert any(
        "more budget" in message for message in bundle.recommendations.conflict_messages
    )


def test_increasing_coverage_target_cannot_reduce_minimum_solar_size(
    observed_bundle,
) -> None:
    lower = minimum_solar_size_for_load_coverage(
        observed_bundle.retained_evaluations,
        15,
    )
    higher = minimum_solar_size_for_load_coverage(
        observed_bundle.retained_evaluations,
        30,
    )
    assert lower is not None and higher is not None
    assert higher >= lower


def test_five_energy_metrics_are_separate(observed_bundle) -> None:
    result = observed_bundle.plan_contract.exact_quote_plan
    assert result.self_consumption_ratio_percent > result.solar_fraction_percent
    assert result.grid_dependence_percent == pytest.approx(
        100 - result.solar_fraction_percent
    )
    assert result.export_share_percent < result.grid_dependence_percent
    assert result.bill_offset_percent != result.solar_fraction_percent


def test_every_month_reconciles_all_three_energy_ledgers(
    observed_bundle,
) -> None:
    for row in observed_bundle.plan_contract.exact_quote_plan.monthly_energy:
        assert generation_balance_error(row) < 1e-7
        assert battery_balance_error(row) < 1e-7
        assert load_balance_error(row) < 1e-7


def test_grid_imports_and_exports_are_never_negative(observed_bundle) -> None:
    for row in observed_bundle.plan_contract.exact_quote_plan.monthly_energy:
        assert row.grid_import_kwh >= 0
        assert row.export_kwh >= 0


def test_outage_shortfall_is_not_grid_import(observed_bundle) -> None:
    assert all(
        row.outage_unserved_energy_kwh == 0
        for row in observed_bundle.plan_contract.exact_quote_plan.monthly_energy
    )
    assert (
        observed_bundle.plan_contract.exact_quote_evaluation.backup.outage_unserved_energy_kwh
        > 0
    )


def test_flat_tariff_grid_cost_identity(observed_bundle) -> None:
    result = observed_bundle.plan_contract.exact_quote_plan
    flat_config = replace(
        result.configuration,
        tariff_manual_override=True,
        fixed_monthly_charge_pkr=0.0,
    )
    flat_billing = calculate_billing(flat_config, result.monthly_energy)
    assert flat_billing.grid_import_cost_pkr == pytest.approx(
        result.first_year_grid_import_kwh * flat_config.import_tariff_pkr_kwh
    )


def test_bill_before_and_after_reconcile(observed_bundle) -> None:
    billing = observed_bundle.plan_contract.exact_quote_plan.billing
    assert billing_balance_error(billing) < 1e-7
    assert billing.gross_bill_reduction_pkr == pytest.approx(
        billing.bill_before_solar_pkr - billing.bill_after_solar_pkr
    )


def test_monthly_bills_sum_to_annual(observed_bundle) -> None:
    billing = observed_bundle.plan_contract.exact_quote_plan.billing
    assert sum(row.bill_before_solar_pkr for row in billing.monthly) == pytest.approx(
        billing.bill_before_solar_pkr
    )
    assert sum(row.bill_after_solar_pkr for row in billing.monthly) == pytest.approx(
        billing.bill_after_solar_pkr
    )


def test_export_credit_cannot_offset_fixed_charge(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        monthly_consumption_kwh=(100.0,) * 12,
        selected_system_size_kw=20,
        solar_quote_pkr=1_800_000,
        fixed_monthly_charge_pkr=2_000,
        tariff_manual_override=True,
        export_rate_pkr_kwh=1_000,
        export_settlement_rule=ExportSettlementRule.ENERGY_CHARGES_ONLY,
    )
    result = calculate_screening_plan(config, 1_500)
    assert result.first_year_bill_after_pkr >= 24_000


def test_annual_settlement_carries_credit_to_final_month(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        import_tariff_pkr_kwh=50,
        export_rate_pkr_kwh=10,
        export_settlement_rule=ExportSettlementRule.ANNUAL_SETTLEMENT,
    )
    rows = (
        MonthlyEnergy(
            month="January",
            consumption_kwh=0,
            generation_kwh=10,
            direct_self_use_kwh=0,
            solar_to_battery_kwh=0,
            battery_to_load_kwh=0,
            battery_losses_kwh=0,
            export_kwh=10,
            grid_import_kwh=0,
        ),
        MonthlyEnergy(
            month="December",
            consumption_kwh=10,
            generation_kwh=0,
            direct_self_use_kwh=0,
            solar_to_battery_kwh=0,
            battery_to_load_kwh=0,
            battery_losses_kwh=0,
            export_kwh=0,
            grid_import_kwh=10,
        ),
    )
    result = calculate_billing(config, rows)
    assert result.monthly[0].eligible_export_credit_pkr == 0
    assert result.monthly[1].eligible_export_credit_pkr == pytest.approx(100)
    assert result.monthly[1].bill_after_solar_pkr == pytest.approx(400)


def test_increasing_backup_hours_increases_required_capacity() -> None:
    lower = calculate_backup(BackupInputs(required_hours=4))
    higher = calculate_backup(BackupInputs(required_hours=8))
    assert higher.required_battery_capacity_kwh > lower.required_battery_capacity_kwh


def test_increasing_critical_load_reduces_backup_duration() -> None:
    lower = calculate_backup(BackupInputs(essential_load_watts=500))
    higher = calculate_backup(BackupInputs(essential_load_watts=1_000))
    assert higher.estimated_backup_hours < lower.estimated_backup_hours


def test_solar_size_does_not_change_static_duration_but_improves_recharge() -> None:
    low_solar = calculate_backup(
        BackupInputs(
            available_solar_recharge_kw=1,
            battery_charge_power_kw=10,
        )
    )
    high_solar = calculate_backup(
        BackupInputs(
            available_solar_recharge_kw=5,
            battery_charge_power_kw=10,
        )
    )
    assert high_solar.estimated_backup_hours == low_solar.estimated_backup_hours
    assert high_solar.estimated_solar_recharge_hours < (
        low_solar.estimated_solar_recharge_hours
    )


def test_battery_power_and_inverter_surge_are_enforced() -> None:
    result = calculate_backup(
        BackupInputs(
            essential_load_watts=3_000,
            surge_load_watts=8_000,
            inverter_rating_kw=4,
            inverter_surge_rating_kw=6,
            maximum_discharge_kw=2,
            battery_size_kwh=50,
        )
    )
    assert not result.battery_power_sufficient
    assert not result.inverter_surge_sufficient


def test_higher_reserve_reduces_financial_dispatch(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
        battery_size_kwh=20,
        battery_total_cost_pkr=1_000_000,
    )
    low = calculate_screening_plan(
        replace(
            config,
            battery_reserve_percent=10,
            battery_inverter_continuous_kw=5,
        ),
        1_550,
    )
    high = calculate_screening_plan(
        replace(
            config,
            battery_reserve_percent=50,
            battery_inverter_continuous_kw=5,
        ),
        1_550,
    )
    assert high.first_year_battery_to_load_kwh < low.first_year_battery_to_load_kwh


def test_degraded_backup_case_is_shorter() -> None:
    result = calculate_backup(
        BackupInputs(
            battery_degradation_percent=20,
            expected_soc_percent=80,
        )
    )
    assert (
        result.degraded_case.estimated_hours < result.expected_soc_case.estimated_hours
    )


def test_incremental_battery_npv_identity_and_lcos(reference_data) -> None:
    cities, costs = reference_data
    config = default_plan_config(cities, costs)
    solar = calculate_screening_plan(config, 1_550, battery_size_kwh=0)
    battery_config = replace(
        config,
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
    )
    battery = calculate_screening_plan(
        battery_config,
        1_550,
        battery_size_kwh=5,
        battery_cost_pkr=375_000,
    )
    incremental = calculate_incremental_battery_finance(solar, battery)
    lcos = calculate_lcos(solar, battery)
    assert incremental.incremental_npv_pkr == pytest.approx(
        battery.cash_npv_pkr - solar.cash_npv_pkr
    )
    assert lcos.discounted_cost_pkr == pytest.approx(
        lcos.initial_storage_cost_pkr
        + lcos.replacement_cost_pkr
        + lcos.maintenance_cost_pkr
        + lcos.financing_cost_pkr
        + lcos.charging_opportunity_cost_pkr
        - lcos.residual_value_pkr
    )
    assert "discounted" in lcos.definition.lower()


def test_warranty_end_is_not_replacement_year(reference_data) -> None:
    cities, costs = reference_data
    config = default_plan_config(cities, costs)
    assert config.replacements.battery_warranty_years != (
        config.replacements.battery_replacement_year
    )


def test_low_confidence_never_gets_unqualified_strong_headline(
    observed_bundle,
) -> None:
    assert observed_bundle.confidence is None
    assert (
        observed_bundle.decision.consumer_decision.solar_decision.confidence
        == "Not applicable"
    )


def test_practical_capacity_range_reduces_false_precision() -> None:
    assert practical_capacity_range(131.111) == (130, 140)


def test_monthly_template_and_validation_round_trip() -> None:
    payload = monthly_template_csv().replace(b",,kWh", b",600,kWh")
    result = validate_monthly_csv(payload)
    assert result.valid
    assert result.values_kwh == (600.0,) * 12


def test_monthly_upload_rejects_duplicate_and_missing_months() -> None:
    payload = (
        "month,consumption_kwh,unit\n" + "\n".join(["January,600,kWh"] * 12)
    ).encode()
    result = validate_monthly_csv(payload)
    assert not result.valid
    assert any("duplicated" in error for error in result.errors)
    assert any("Missing months" in error for error in result.errors)


def test_customer_types_change_monthly_shape() -> None:
    household = seasonal_values("Household", 600)
    school = seasonal_values("School", 600)
    assert household != school
    assert sum(household) == pytest.approx(sum(school))


def test_configuration_hash_covers_backup_and_tariff_inputs(
    observed_config,
) -> None:
    base_hash = configuration_hash(observed_config)
    assert (
        configuration_hash(replace(observed_config, backup_hours_required=13))
        != base_hash
    )
    assert (
        configuration_hash(replace(observed_config, fixed_monthly_charge_pkr=1_000))
        != base_hash
    )


def test_solar_and_battery_variants_share_parent_identifier(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = default_plan_config(cities, costs)
    solar = calculate_screening_plan(config, 1_550, battery_size_kwh=0)
    battery = calculate_screening_plan(
        replace(
            config,
            battery_required=True,
            battery_purpose=BatteryPurpose.FINANCIAL,
        ),
        1_550,
        battery_size_kwh=5,
        battery_cost_pkr=375_000,
    )
    assert solar.identifiers.parent_plan_id == battery.identifiers.parent_plan_id


def test_discounted_payback_is_not_shorter(reference_data) -> None:
    cities, costs = reference_data
    result = calculate_screening_plan(
        replace(default_plan_config(cities, costs), discount_rate_percent=12),
        1_550,
    )
    assert math.isinf(result.discounted_payback_years) or (
        result.discounted_payback_years >= result.simple_payback_years
    )
