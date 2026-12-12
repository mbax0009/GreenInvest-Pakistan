from __future__ import annotations

import csv
import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from greeninvest.core.battery_state import battery_capacity_state
from greeninvest.core.billing import billing_balance_error, calculate_billing
from greeninvest.core.constraints import evaluate_constraints
from greeninvest.core.finance import calculate_irr
from greeninvest.core.models import (
    ApplianceEntry,
    BatteryPurpose,
    DecisionMode,
    ExportSettlementRule,
    FinancingAssumptions,
    MonthlyEnergy,
    PurchaseMode,
    SavedPlanKind,
    SystemArchitecture,
    TariffMode,
)
from greeninvest.core.solar_model import (
    calculate_screening_plan,
    energy_balance_error,
)
from greeninvest.services.architecture_service import configure_inverter_architecture
from greeninvest.services.cost_catalogue_service import load_cost_catalogue
from greeninvest.services.cost_service import estimate_equipment_cost
from greeninvest.services.data_service import city_details, load_city_data
from greeninvest.services.load_profile_service import build_detailed_load_profile
from greeninvest.services.plan_contract_service import (
    build_authoritative_plan_contract,
)
from greeninvest.services.profile_service import default_plan_config
from greeninvest.services.quote_service import check_quote, quote_input_from_config
from greeninvest.services.report_service import (
    concise_report_markdown,
    configuration_json,
    report_json,
    summary_csv,
)
from greeninvest.services.saved_plan_service import build_saved_exact_plan
from greeninvest.services.scenario_service import build_analysis_bundle

ROOT = Path(__file__).resolve().parents[1]
CITIES = ROOT / "data" / "city_pvout.csv"
COSTS = ROOT / "data" / "default_costs.csv"


@pytest.fixture(scope="module")
def reference_data():
    return load_city_data(CITIES), load_cost_catalogue(COSTS)


@pytest.fixture(scope="module")
def recommendation_bundle(reference_data):
    cities, costs = reference_data
    return build_analysis_bundle(default_plan_config(cities, costs), cities, costs)


def _csv_values(payload: str) -> dict[str, str]:
    return {row[0]: row[1] for row in csv.reader(io.StringIO(payload))}


def test_analysis_bundle_retains_compact_candidate_universe_only(
    recommendation_bundle,
) -> None:
    assert len(recommendation_bundle.candidate_summaries) > 1_000
    assert len(recommendation_bundle.retained_evaluations) <= 96
    assert len(recommendation_bundle.retained_evaluations) < len(
        recommendation_bundle.candidate_summaries
    )
    assert recommendation_bundle.candidate_counts.full_evaluations_retained == len(
        recommendation_bundle.retained_evaluations
    )
    assert recommendation_bundle.candidate_counts.stage_one_rejected > 0
    assert not hasattr(recommendation_bundle, "candidate_evaluations")


def test_primary_plan_identity_is_invariant_across_contract_and_exports(
    recommendation_bundle,
) -> None:
    bundle = recommendation_bundle
    primary = bundle.plan_contract.primary_display_plan
    primary_evaluation = bundle.plan_contract.primary_evaluation
    assert primary_evaluation is not None
    assert primary_evaluation.plan is primary
    assert bundle.selected_evaluation is primary_evaluation
    assert bundle.selected is primary
    assert bundle.decision.recommended_plan is primary
    assert bundle.decision.consumer_decision.recommended_plan is primary

    config_payload = json.loads(configuration_json(bundle))
    evidence_payload = json.loads(report_json(bundle, "2026-07-27T12:00:00+05:00"))
    csv_payload = _csv_values(summary_csv(bundle))
    markdown = concise_report_markdown(bundle, "2026-07-27T12:00:00+05:00")
    identity = primary.identifiers.configuration_hash

    assert config_payload["configuration_hash"] == identity
    assert config_payload["primary_plan"]["configuration_hash"] == identity
    assert evidence_payload["configuration_hash"] == identity
    assert evidence_payload["primary_plan"]["configuration_hash"] == identity
    assert csv_payload["configuration_hash"] == identity
    assert f"Configuration hash: `{identity}`" in markdown
    assert config_payload["primary_plan"]["system_architecture"] == (
        primary.system_architecture.value
    )
    components = {item.key: item for item in bundle.decision.individual_verdicts}
    assert (
        f"Primary recommended plan: {primary.system_size_kw:g} kW"
        in components["recommended_solar_size"].evidence
    )
    assert "quotation" not in components["recommended_solar_size"].evidence.casefold()
    assert components["budget"].label == "Primary plan budget"


def test_saved_exact_plan_freezes_equipment_hashes_and_results(
    recommendation_bundle,
) -> None:
    primary = recommendation_bundle.plan_contract.primary_display_plan
    record = build_saved_exact_plan(
        name="Exact recommendation",
        kind=SavedPlanKind.RECOMMENDED_PLAN,
        bundle=recommendation_bundle,
        plan=primary,
        saved_at="2026-07-27T12:00:00+05:00",
        calculation_timestamp="2026-07-27T11:59:00+05:00",
    )
    assert record.exact_plan is primary
    assert "bundle" not in record.__dataclass_fields__
    assert record.snapshot.exact_evaluation is not None
    assert not hasattr(record.snapshot, "candidate_summaries")
    assert record.bundle.selected is primary
    assert record.bundle.plan_contract.display_mode == "saved_exact"
    assert record.calculation_identity == primary.identifiers.configuration_hash
    assert record.catalogue_file_sha256
    assert record.catalogue_active_records_sha256


def _future_config(base, start_year: int):
    return replace(
        base,
        analysis_years=15,
        future_load_start_year=start_year,
        future_monthly_consumption_kwh=(300.0,) * 12,
        consumption_growth_percent=0.0,
        selected_system_size_kw=5.0,
        pv_inverter_rating_kw=5.0,
        inverter_rating_kw=5.0,
        battery_required=False,
        battery_purpose=BatteryPurpose.NONE,
    )


def test_future_start_year_changes_dispatch_and_npv(reference_data) -> None:
    cities, costs = reference_data
    base = default_plan_config(cities, costs)
    results = {
        year: calculate_screening_plan(_future_config(base, year), 1_500)
        for year in (1, 5, 10, 15)
    }
    assert results[1].annual_cashflows[0].consumption_kwh > (
        results[5].annual_cashflows[0].consumption_kwh
    )
    assert results[5].annual_cashflows[3].consumption_kwh < (
        results[5].annual_cashflows[4].consumption_kwh
    )
    assert len({round(result.cash_npv_pkr, 2) for result in results.values()}) == 4


def test_future_priority_does_not_rewrite_the_optimizer_winner(
    recommendation_bundle,
) -> None:
    bundle = recommendation_bundle
    current = bundle.sizing.recommended
    future = replace(
        current,
        system_size_kw=current.system_size_kw + 4,
        cash_npv_pkr=(
            max(
                evaluation.plan.cash_npv_pkr
                for evaluation in bundle.retained_evaluations
            )
            + 1_000_000
        ),
        pv_inverter_rating_kw=max(current.pv_inverter_rating_kw, 10),
        inverter_surge_rating_kw=max(current.inverter_surge_rating_kw, 12),
    )

    def primary(priority: str):
        contract, _, _ = build_authoritative_plan_contract(
            replace(
                bundle.config,
                future_load_priority=priority,
                future_maximum_simultaneous_kw=9,
                future_maximum_surge_kw=11,
            ),
            optimizer_seed_plan=bundle.plan_contract.optimizer_seed_plan,
            selected_quote_plan=None,
            sizing=bundle.sizing,
            recommendations=bundle.recommendations,
            evaluations=bundle.retained_evaluations,
            future_ready_plan=future,
        )
        return contract.primary_recommended_plan

    optimizer_winner = bundle.recommendations.combined_plan
    assert optimizer_winner is not None
    for priority in ("Informational", "Preferred", "Mandatory"):
        selected = primary(priority)
        assert selected is not None
        assert (
            selected.identifiers.configuration_hash
            == optimizer_winner.identifiers.configuration_hash
        )


def test_low_energy_high_power_future_load_fails_inverter_screen(
    recommendation_bundle,
) -> None:
    plan = recommendation_bundle.selected
    config = replace(
        recommendation_bundle.config,
        future_load_priority="Mandatory",
        future_maximum_simultaneous_kw=plan.pv_inverter_rating_kw + 10,
        future_maximum_surge_kw=plan.inverter_surge_rating_kw + 10,
    )
    result = evaluate_constraints(
        plan,
        recommendation_bundle.selected_evaluation.backup,
        config,
    )
    assert not result.future_inverter_continuous_met
    assert not result.future_inverter_surge_met


def test_current_and_future_quantities_do_not_double_count() -> None:
    entry = ApplianceEntry(
        appliance_id="quantity-contract",
        category="Cooling",
        name="Fan",
        quantity=5,
        current_quantity=2,
        future_additional_quantity=1,
        running_power_w_each=100,
        starting_power_w_each=150,
        hours_per_day=10,
        days_per_week=7,
        maximum_simultaneous_quantity=3,
        maximum_simultaneous_starting_quantity=1,
        future_start_year=5,
    )
    summary = build_detailed_load_profile((entry,))
    assert summary.annual_energy_kwh == pytest.approx(2 * 0.1 * 10 * 365)
    assert summary.future_annual_energy_kwh == pytest.approx(1 * 0.1 * 10 * 365)


def test_pv_inverter_clipping_changes_delivered_ac_energy(reference_data) -> None:
    cities, costs = reference_data
    base = replace(
        default_plan_config(cities, costs),
        selected_system_size_kw=10,
        monthly_consumption_kwh=(2_000.0,) * 12,
        quick_monthly_consumption_kwh=(2_000.0,) * 12,
    )
    undersized = calculate_screening_plan(
        replace(base, pv_inverter_rating_kw=1, inverter_rating_kw=1),
        1_500,
    )
    adequate = calculate_screening_plan(
        replace(base, pv_inverter_rating_kw=10, inverter_rating_kw=10),
        1_500,
    )
    assert undersized.first_year_generation_kwh < adequate.first_year_generation_kwh
    assert undersized.pv_clipping_loss_kwh > adequate.pv_clipping_loss_kwh


def test_battery_inverter_limits_annual_shifted_energy(reference_data) -> None:
    cities, costs = reference_data
    base = replace(
        default_plan_config(cities, costs),
        selected_system_size_kw=10,
        monthly_consumption_kwh=(1_200.0,) * 12,
        quick_monthly_consumption_kwh=(1_200.0,) * 12,
        daytime_energy_fraction=0.2,
        evening_energy_fraction=0.6,
        overnight_energy_fraction=0.2,
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
        battery_size_kwh=5,
        battery_max_discharge_kw=10,
        battery_charge_power_kw=10,
        pv_inverter_rating_kw=10,
    )
    low = calculate_screening_plan(
        replace(base, battery_inverter_continuous_kw=0.1),
        1_500,
    )
    adequate = calculate_screening_plan(
        replace(base, battery_inverter_continuous_kw=10),
        1_500,
    )
    assert low.first_year_battery_to_load_kwh < adequate.first_year_battery_to_load_kwh


@pytest.mark.parametrize(
    ("reserve", "expected_everyday", "expected_reserved"),
    ((0, 16, 0), (20, 16, 0), (50, 10, 6), (95, 1, 15)),
)
def test_battery_soc_reserve_boundaries(
    reference_data,
    reserve: float,
    expected_everyday: float,
    expected_reserved: float,
) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        battery_depth_of_discharge_percent=80,
        battery_minimum_soc_percent=20,
        battery_maximum_soc_percent=100,
        battery_reserve_percent=reserve,
        expected_outage_soc_percent=70,
    )
    state = battery_capacity_state(config, 20)
    assert state.everyday_usable_kwh == pytest.approx(expected_everyday)
    assert state.reserved_backup_kwh == pytest.approx(expected_reserved)
    assert state.outage_start_available_kwh == pytest.approx(10)


def test_annual_dispatch_recomputes_degradation_and_replacement(reference_data) -> None:
    cities, costs = reference_data
    base = replace(
        default_plan_config(cities, costs),
        analysis_years=5,
        selected_system_size_kw=10,
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
        battery_size_kwh=5,
        battery_inverter_continuous_kw=10,
        battery_charge_power_kw=10,
        battery_max_discharge_kw=10,
        pv_inverter_rating_kw=10,
        battery_degradation_percent=15,
        panel_degradation_percent=2,
        replacements=replace(
            default_plan_config(cities, costs).replacements,
            battery_replacement_year=3,
            battery_replacement_cost_pkr=150_000,
        ),
    )
    result = calculate_screening_plan(base, 1_500)
    rows = result.annual_cashflows
    assert rows[1].generation_kwh < rows[0].generation_kwh
    assert rows[1].battery_to_load_kwh <= rows[0].battery_to_load_kwh
    assert rows[2].battery_to_load_kwh > rows[1].battery_to_load_kwh
    assert rows[2].replacement_pkr > 0
    for row in rows:
        assert row.consumption_kwh == pytest.approx(
            row.direct_self_use_kwh + row.battery_to_load_kwh + row.grid_import_kwh
        )
        assert row.generation_kwh == pytest.approx(
            row.direct_self_use_kwh
            + row.solar_to_battery_kwh
            + row.export_kwh
            + row.curtailed_solar_kwh
            + row.conversion_losses_kwh
        )
    assert energy_balance_error(result) < 1e-6


def _energy(
    month: str, *, load: float, imports: float, exports: float
) -> MonthlyEnergy:
    return MonthlyEnergy(
        month=month,
        consumption_kwh=load,
        generation_kwh=max(0.0, load - imports + exports),
        direct_self_use_kwh=max(0.0, load - imports),
        solar_to_battery_kwh=0,
        battery_to_load_kwh=0,
        battery_losses_kwh=0,
        export_kwh=exports,
        grid_import_kwh=imports,
        curtailed_solar_kwh=0,
        change_in_stored_energy_kwh=0,
        outage_unserved_energy_kwh=0,
    )


def test_annual_export_settlement_allocates_credit_across_eligible_months(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        import_tariff_pkr_kwh=50,
        export_rate_pkr_kwh=25,
        export_settlement_rule=ExportSettlementRule.ANNUAL_SETTLEMENT,
        export_credit_carry_forward=False,
    )
    monthly = tuple(
        _energy(f"Month {index}", load=100, imports=100, exports=50 if index > 6 else 0)
        for index in range(1, 13)
    )
    billing = calculate_billing(config, monthly)
    applied_months = [
        row for row in billing.monthly if row.applied_export_credit_pkr > 0
    ]
    assert len(applied_months) > 1
    assert billing.applied_export_credit_pkr <= billing.generated_export_credit_pkr
    assert billing_balance_error(billing) < 1e-6


def test_battery_capacity_does_not_reset_without_paid_replacement(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        analysis_years=4,
        battery_required=True,
        battery_size_kwh=10,
        battery_inverter_continuous_kw=10,
        battery_charge_power_kw=10,
        battery_max_discharge_kw=10,
        battery_degradation_percent=20,
        replacements=replace(
            default_plan_config(cities, costs).replacements,
            battery_replacement_year=3,
            battery_replacement_cost_pkr=0,
        ),
    )
    result = calculate_screening_plan(config, 1_500)
    assert result.annual_cashflows[2].replacement_pkr == 0
    assert result.annual_cashflows[2].battery_to_load_kwh <= (
        result.annual_cashflows[1].battery_to_load_kwh
    )


def test_minimum_bill_reports_only_actual_applied_credit(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        import_tariff_pkr_kwh=10,
        export_rate_pkr_kwh=10,
        minimum_monthly_bill_pkr=500,
        export_credit_carry_forward=False,
    )
    billing = calculate_billing(
        config,
        (_energy("January", load=100, imports=100, exports=100),),
    )
    row = billing.monthly[0]
    assert row.applied_export_credit_pkr == pytest.approx(500)
    assert row.bill_after_solar_pkr == pytest.approx(500)
    assert row.expired_export_credit_pkr == pytest.approx(500)
    assert billing_balance_error(billing) < 1e-6


def test_undersized_quote_is_preserved_and_flagged(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        selected_system_size_kw=10,
        solar_quote_pkr=1_000_000,
        pv_inverter_rating_kw=3,
        inverter_rating_kw=3,
        inverter_surge_rating_kw=4,
        system_architecture=SystemArchitecture.UNKNOWN,
    )
    architecture = configure_inverter_architecture(
        config,
        solar_size_kw=10,
        battery_size_kwh=0,
        battery_inverter_kw=0,
        selected=True,
    )
    quote = quote_input_from_config(architecture)
    result = check_quote(quote)
    assert architecture.pv_inverter_rating_kw == 3
    assert architecture.system_architecture == SystemArchitecture.UNKNOWN
    assert any("clipping" in warning for warning in result.warnings)


def test_solar_catalogue_price_includes_pv_inverter_exactly_once(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = default_plan_config(cities, costs)
    estimate = estimate_equipment_cost(
        config,
        costs,
        solar_size_kw=5,
        battery_size_kwh=0,
        inverter_size_kw=4,
    )
    components = dict(estimate.components)
    assert components["Solar panels"] == pytest.approx(206_250)
    # The generated 5 kWp plan now prices a full 5 kW inverter, even when
    # the caller's legacy backup inverter argument is only 4 kW.
    pv = next(
        row for row in estimate.price_evidence if row.equipment_type == "pv_inverter"
    )
    assert pv.requested_size == 5
    assert components["PV inverter"] == pytest.approx(170_000)
    assert components["Structure, balance of system and installation"] == pytest.approx(
        177_750
    )
    assert estimate.total_cost_pkr == pytest.approx(554_000)


def test_time_of_use_fractions_change_dispatch_imports_and_bill(reference_data) -> None:
    cities, costs = reference_data
    base = replace(
        default_plan_config(cities, costs),
        tariff_mode=TariffMode.TIME_OF_USE,
        tou_peak_rate_pkr_kwh=70,
        tou_offpeak_rate_pkr_kwh=30,
        monthly_consumption_kwh=(1_000.0,) * 12,
        quick_monthly_consumption_kwh=(1_000.0,) * 12,
        selected_system_size_kw=5,
        pv_inverter_rating_kw=5,
    )
    daytime = calculate_screening_plan(
        replace(
            base,
            daytime_energy_fraction=0.8,
            evening_energy_fraction=0.1,
            overnight_energy_fraction=0.1,
        ),
        1_500,
    )
    overnight = calculate_screening_plan(
        replace(
            base,
            daytime_energy_fraction=0.1,
            evening_energy_fraction=0.1,
            overnight_energy_fraction=0.8,
        ),
        1_500,
    )
    assert daytime.first_year_direct_self_use_kwh > (
        overnight.first_year_direct_self_use_kwh
    )
    assert daytime.first_year_grid_import_kwh < overnight.first_year_grid_import_kwh
    assert daytime.first_year_bill_after_pkr != overnight.first_year_bill_after_pkr


def test_project_discount_rate_changes_financed_npv_not_loan_payment(
    reference_data,
) -> None:
    cities, costs = reference_data
    financing = FinancingAssumptions(
        purchase_mode=PurchaseMode.FINANCING,
        down_payment_pkr=100_000,
        annual_rate_percent=18,
        term_years=5,
        processing_fee_pkr=20_000,
    )
    base = replace(
        default_plan_config(cities, costs),
        financing=financing,
        selected_system_size_kw=5,
        pv_inverter_rating_kw=5,
    )
    low = calculate_screening_plan(replace(base, discount_rate_percent=5), 1_500)
    high = calculate_screening_plan(replace(base, discount_rate_percent=15), 1_500)
    assert low.financing.monthly_instalment_pkr == pytest.approx(
        high.financing.monthly_instalment_pkr
    )
    assert low.financing.financed_npv_pkr != pytest.approx(
        high.financing.financed_npv_pkr
    )


def test_multiple_cashflow_sign_changes_make_irr_ambiguous() -> None:
    assert calculate_irr([-100, 300, -250, 100]) is None


def test_city_monthly_profiles_use_transparent_zone_shapes(reference_data) -> None:
    cities, _ = reference_data
    lahore = city_details(cities, "Lahore")
    faisalabad = city_details(cities, "Faisalabad")
    karachi = city_details(cities, "Karachi")
    assert lahore["monthly_pv_shares"] == pytest.approx(faisalabad["monthly_pv_shares"])
    assert lahore["monthly_pv_shares"] != karachi["monthly_pv_shares"]
    assert len(lahore["monthly_pv_values_kwh_per_kw"]) == 12
    assert sum(lahore["monthly_pv_values_kwh_per_kw"]) == pytest.approx(
        lahore["pvout_kwh_per_kw_year"]
    )
    assert lahore["city_data_file_sha256"]


def test_future_strategy_comparison_has_four_real_paths(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        future_additional_consumption_percent=40,
        future_load_growth_percent=40,
        future_load_start_year=5,
        future_load_priority="Preferred",
    )
    bundle = build_analysis_bundle(config, cities, costs)
    assert {strategy.strategy_code for strategy in bundle.future_strategies} == {
        "current_then_expand",
        "future_ready_now",
        "intermediate_expandable",
        "wait_for_future_load",
    }
    assert all(strategy.start_year == 5 for strategy in bundle.future_strategies)


def test_carbon_factor_has_versioned_provenance(reference_data) -> None:
    cities, costs = reference_data
    config = default_plan_config(cities, costs)
    assert config.grid_emissions_factor_kg_co2e_per_kwh > 0
    assert config.grid_emissions_factor_source
    assert config.grid_emissions_factor_effective_date
    assert config.grid_emissions_factor_confidence == "Low"
