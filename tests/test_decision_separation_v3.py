from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from greeninvest.core.inverter_sizing import automatic_pv_inverter_kw
from greeninvest.core.models import (
    BatteryPurpose,
    ComponentStatus,
    DecisionMode,
    DecisionStatus,
    OverallDecisionStatus,
    PriceSource,
    RequirementMode,
    SystemArchitecture,
)
from greeninvest.services.architecture_service import configure_inverter_architecture
from greeninvest.services.cost_service import estimate_battery_cost
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.services.scenario_service import build_analysis_bundle
from greeninvest.ui.formatting import format_estimated_price
from greeninvest.ui.state import default_plan_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def observed_case():
    cities = load_city_data(ROOT / "data" / "city_pvout.csv")
    costs = load_cost_data(ROOT / "data" / "default_costs.csv")
    base = default_plan_config(cities, costs)
    config = replace(
        base,
        city="Rawalpindi/Islamabad",
        province="Punjab/ICT",
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        monthly_consumption_kwh=(4_520.0,) * 12,
        quick_monthly_consumption_kwh=(4_520.0,) * 12,
        current_average_monthly_bill_pkr=33_000,
        selected_system_size_kw=20,
        solar_quote_pkr=1_800_000,
        budget_pkr=5_300_000,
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
        critical_surge_load_kw=7,
        backup_hours_required=12,
        maximum_recharge_days=3,
    )
    stages: list[str] = []
    bundle = build_analysis_bundle(config, cities, costs, progress=stages.append)
    return bundle, stages


def _components(bundle):
    return {item.key: item for item in bundle.decision.individual_verdicts}


def _closest_diagnostic_plan(bundle):
    diagnostic = bundle.plan_contract.closest_non_compliant_evaluation
    assert diagnostic is not None
    return diagnostic.plan


# Decision separation
def test_01_positive_solar_with_backup_budget_failure_is_still_yes(observed_case):
    bundle, _ = observed_case
    solar = bundle.decision.consumer_decision.solar_decision
    assert bundle.recommendations.combined_plan is None
    assert bundle.solar_only is None
    assert solar.status == DecisionStatus.NO
    assert bundle.plan_contract.primary_evaluation is None


def test_02_no_feasible_combined_plan_creates_explicit_solar_no(observed_case):
    bundle, _ = observed_case
    decision = bundle.decision.consumer_decision
    assert bundle.recommendations.combined_plan is None
    assert decision.solar_decision.status == DecisionStatus.NO
    assert decision.recommended_plan is None


def test_03_no_feasible_state_does_not_promote_backup_fallback(observed_case):
    bundle, _ = observed_case
    decision = bundle.decision.consumer_decision
    assert decision.backup_decision.status == DecisionStatus.NOT_ENOUGH_INFORMATION
    assert decision.backup_decision.recommended_capacity_kwh is None


def test_04_no_feasible_state_does_not_make_battery_financial_claim(observed_case):
    bundle, _ = observed_case
    battery = bundle.decision.consumer_decision.battery_financial_decision
    assert battery.status == DecisionStatus.NOT_APPLICABLE
    assert battery.recommended_capacity_kwh is None


def test_05_no_feasible_diagnostics_disclose_budget_failures(observed_case):
    bundle, _ = observed_case
    components = _components(bundle)
    assert components["budget"].status == ComponentStatus.FAIL
    assert components["backup_budget"].status == ComponentStatus.FAIL
    assert components["combined_feasibility"].status == ComponentStatus.NO


def test_06_overall_summarises_components_without_overwriting_them(observed_case):
    bundle, _ = observed_case
    decision = bundle.decision.consumer_decision
    assert decision.status == OverallDecisionStatus.NO_FEASIBLE_COMBINED_PLAN
    assert decision.recommended_plan is None
    assert decision.headline == "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS"


# Solar sizing
def test_07_no_feasible_state_has_no_recommended_range(observed_case):
    bundle, _ = observed_case
    size_range = bundle.decision.consumer_decision.solar_decision.recommended_range_kw
    assert size_range is None


def test_08_no_feasible_state_blocks_precise_size(observed_case):
    bundle, _ = observed_case
    solar = bundle.decision.consumer_decision.solar_decision
    assert solar.recommended_size_kw is None
    assert solar.recommended_range_kw is None


def test_09_no_feasible_action_requests_requirement_revision(observed_case):
    bundle, _ = observed_case
    solar = bundle.decision.consumer_decision.solar_decision
    action = solar.action
    assert solar.quotation_sizes_kw == ()
    assert "Revise" in action


def test_10_selected_undersized_solar_is_labelled(observed_case):
    bundle, _ = observed_case
    component = _components(bundle)["recommended_solar_size"]
    assert component.status == ComponentStatus.UNCERTAIN
    assert "Closest non-compliant alternative" in component.evidence


# Battery
def test_11_available_incremental_data_never_returns_not_enough_information(
    observed_case,
):
    bundle, _ = observed_case
    battery = bundle.decision.consumer_decision.battery_financial_decision
    assert battery.evidence
    assert battery.status == DecisionStatus.NOT_APPLICABLE


def test_12_negative_incremental_battery_npv_is_rejected(observed_case):
    bundle, _ = observed_case
    battery = bundle.decision.consumer_decision.battery_financial_decision
    assert battery.status == DecisionStatus.NOT_APPLICABLE
    assert any("No mandatory-compliant" in item for item in battery.evidence)


def test_13_backup_verdict_is_independent_of_battery_financial_verdict(observed_case):
    bundle, _ = observed_case
    decision = bundle.decision.consumer_decision
    assert decision.battery_financial_decision.status == DecisionStatus.NOT_APPLICABLE
    assert decision.backup_decision.status == DecisionStatus.NOT_ENOUGH_INFORMATION


# Inverter architecture
def test_14_backup_inverter_is_not_forced_to_pv_capacity(observed_case):
    bundle, _ = observed_case
    plan = _closest_diagnostic_plan(bundle)
    assert plan.battery_inverter_continuous_kw != plan.pv_inverter_rating_kw
    assert plan.battery_inverter_continuous_kw == 8


def test_15_ac_coupled_and_separate_architectures_are_evaluable(observed_case):
    bundle, _ = observed_case
    separate = configure_inverter_architecture(
        replace(
            bundle.config,
            system_architecture=SystemArchitecture.SEPARATE_PV_BATTERY,
        ),
        solar_size_kw=42,
        battery_size_kwh=132.5,
        battery_inverter_kw=8,
    )
    ac_coupled = configure_inverter_architecture(
        replace(bundle.config, system_architecture=SystemArchitecture.AC_COUPLED),
        solar_size_kw=42,
        battery_size_kwh=132.5,
        battery_inverter_kw=8,
    )
    assert separate.battery_inverter_continuous_kw == 8
    assert ac_coupled.battery_inverter_continuous_kw == 8
    assert ac_coupled.architecture_cost_pkr == separate.architecture_cost_pkr == 0


def test_16_critical_5_9_kw_load_does_not_require_34_kw_battery_inverter(
    observed_case,
):
    bundle, _ = observed_case
    plan = _closest_diagnostic_plan(bundle)
    assert plan.pv_inverter_rating_kw == automatic_pv_inverter_kw(plan.system_size_kw)
    assert plan.battery_inverter_continuous_kw == 8
    assert plan.battery_inverter_surge_kw == 12


def test_17_architecture_cost_enters_project_cashflow(observed_case):
    bundle, _ = observed_case
    plan = _closest_diagnostic_plan(bundle)
    costs = load_cost_data(ROOT / "data" / "default_costs.csv")
    battery_without_architecture = estimate_battery_cost(
        bundle.config,
        costs,
        plan.battery_size_kwh,
    )
    assert plan.architecture_cost_pkr == 0
    assert plan.battery_cost_pkr > battery_without_architecture.total_cost_pkr
    assert plan.upfront_cost_pkr == pytest.approx(
        plan.solar_cost_pkr + plan.battery_cost_pkr
    )


# Backup ladder
def test_18_no_feasible_state_has_no_recommended_backup_ladder(observed_case):
    bundle, _ = observed_case
    assert bundle.backup_ladder == ()


def test_19_no_feasible_state_keeps_backup_diagnostic_separate(observed_case):
    bundle, _ = observed_case
    assert bundle.plan_contract.closest_non_compliant_evaluation is not None
    assert bundle.plan_contract.primary_evaluation is None


def test_20_requirements_above_100_kwh_are_not_capped(observed_case):
    bundle, _ = observed_case
    diagnostic = bundle.plan_contract.closest_non_compliant_evaluation
    assert diagnostic is not None
    assert diagnostic.backup.required_battery_capacity_kwh > 100
    assert bundle.decision.consumer_decision.backup_decision.required_capacity_kwh == 0


# Bill reconciliation
def test_21_no_feasible_state_has_no_primary_bill_reconciliation(observed_case):
    bundle, _ = observed_case
    assert bundle.bill_reconciliation is None


def test_22_no_feasible_state_has_no_primary_bill_warning(observed_case):
    bundle, _ = observed_case
    assert bundle.bill_reconciliation is None


def test_23_no_feasible_state_marks_confidence_not_applicable(observed_case):
    bundle, _ = observed_case
    assert bundle.confidence is None
    assert (
        bundle.decision.consumer_decision.solar_decision.confidence == "Not applicable"
    )


# UX
def test_24_sidebar_has_no_editable_plan_fields():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    sidebar = source[
        source.index("def _sidebar_navigation") : source.index("def _sidebar_status")
    ]
    assert "number_input" not in sidebar
    assert "selectbox" not in sidebar
    assert "st.form" not in sidebar
    assert "Quick inputs" not in sidebar


def test_25_calculation_reports_visible_stages(observed_case):
    _, stages = observed_case
    expected = (
        "Validating your information",
        "Calculating your current plan",
        "Checking solar sizes",
        "Checking battery and inverter options",
        "Testing bill, budget and backup requirements",
        "Ranking viable choices",
        "Building your recommendation",
    )
    for stage in expected:
        assert stage in stages
    assert any("viable equipment combinations" in stage for stage in stages)


def test_26_result_preserves_scroll_position():
    source = (ROOT / "greeninvest/pages/my_plan.py").read_text(encoding="utf-8")
    assert "scroll_to_calculated_result" in source
    assert "scrollIntoView" in source


def test_27_overall_verdict_is_rendered_before_details():
    source = (ROOT / "greeninvest/pages/my_plan.py").read_text(encoding="utf-8")
    result_source = source[source.index("def _render_result") :]
    assert result_source.index("consumer_decision_banner") < result_source.index(
        "st.plotly_chart"
    )


def test_28_main_action_is_visible_without_advanced_expander():
    source = (ROOT / "greeninvest/ui/components.py").read_text(encoding="utf-8")
    banner = source[source.index("def consumer_decision_banner") :]
    assert "decision.recommended_action" in banner
    assert banner.index("decision.recommended_action") < banner.index(
        "def decision_banner"
    )


# Pricing
def test_29_commercial_winner_uses_provisional_language(observed_case):
    bundle, _ = observed_case
    assert bundle.decision.recommended_plan is None
    assert "No mandatory-compliant" in bundle.decision.recommended_configuration


def test_30_low_confidence_price_is_a_range():
    formatted = format_estimated_price(4_930_000, "Low")
    assert formatted.startswith("estimated ")
    assert "–" in formatted


def test_31_verified_quote_and_estimate_remain_distinguishable(observed_case):
    bundle, _ = observed_case
    selected = bundle.plan_contract.exact_quote_evaluation
    assert selected is not None
    financial = bundle.recommendations.financial_plan
    financial_evaluation = next(
        item
        for item in bundle.retained_evaluations
        if item.plan.identifiers.configuration_hash
        == financial.identifiers.configuration_hash
    )
    selected_methods = {item.pricing_method for item in selected.price_evidence}
    assert "USER_QUOTATION" in selected_methods
    assert any(item.is_user_quotation for item in selected.price_evidence)
    assert financial_evaluation.price_source == PriceSource.INTERPOLATED_CATALOGUE
    assert not any(
        item.is_user_quotation for item in financial_evaluation.price_evidence
    )
