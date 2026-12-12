from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from greeninvest.core.models import (
    BatteryPurpose,
    BillTargetMode,
    BillTargetRequirementMode,
    ComponentStatus,
    DecisionMode,
    DecisionStatus,
    InstallerQuoteIssue,
    OverallVerdict,
    RequirementMode,
)
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.services.quote_service import REQUIRED_QUOTE_COMPONENTS
from greeninvest.services.scenario_service import build_analysis_bundle
from greeninvest.ui.state import default_plan_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def reference_data():
    return (
        load_city_data(ROOT / "data" / "city_pvout.csv"),
        load_cost_data(ROOT / "data" / "default_costs.csv"),
    )


@pytest.fixture(scope="module")
def ordinary_bundle(reference_data):
    cities, costs = reference_data
    return build_analysis_bundle(default_plan_config(cities, costs), cities, costs)


@pytest.fixture(scope="module")
def infeasible_bundle(reference_data):
    cities, costs = reference_data
    base = default_plan_config(cities, costs)
    config = replace(
        base,
        city="Rawalpindi/Islamabad",
        province="Punjab/ICT",
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        quick_monthly_consumption_kwh=(4_520.0,) * 12,
        monthly_consumption_kwh=(4_520.0,) * 12,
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
        critical_surge_load_kw=7,
        backup_hours_required=12,
        maximum_recharge_days=3,
    )
    return build_analysis_bundle(config, cities, costs)


def test_result_always_has_overall_verdict_and_action(ordinary_bundle) -> None:
    decision = ordinary_bundle.decision
    assert decision.overall_verdict in OverallVerdict
    assert decision.recommended_action.strip()
    assert decision.individual_verdicts


def test_low_confidence_cannot_produce_unqualified_yes(ordinary_bundle) -> None:
    assert ordinary_bundle.confidence.overall.level == "Low"
    assert ordinary_bundle.decision.overall_verdict != OverallVerdict.YES


def test_no_feasible_plan_never_promotes_invalid_fallback(
    infeasible_bundle,
) -> None:
    decision = infeasible_bundle.decision
    assert decision.overall_verdict == OverallVerdict.NO_FEASIBLE_PLAN
    assert decision.recommended_plan is None
    assert infeasible_bundle.plan_contract.primary_display_plan is None
    assert infeasible_bundle.plan_contract.primary_evaluation is None
    assert infeasible_bundle.plan_contract.exact_quote_plan is not None
    assert infeasible_bundle.plan_contract.exact_quote_plan.battery_size_kwh == 30
    assert infeasible_bundle.plan_contract.display_mode == "quote"
    assert infeasible_bundle.recommendations.financial_plan is not None


def test_mandatory_failure_cannot_produce_yes(infeasible_bundle) -> None:
    assert infeasible_bundle.recommendations.combined_plan is None
    assert infeasible_bundle.decision.overall_verdict == OverallVerdict.NO_FEASIBLE_PLAN
    assert infeasible_bundle.decision.consumer_decision is not None
    assert (
        infeasible_bundle.decision.consumer_decision.backup_decision.status
        == DecisionStatus.NOT_ENOUGH_INFORMATION
    )


def test_individual_verdicts_have_complete_explanations(
    ordinary_bundle,
) -> None:
    expected_keys = {
        "solar_installation",
        "recommended_solar_size",
        "battery_financial",
        "battery_backup",
        "bill_target",
        "budget",
        "roof_space",
        "backup_budget",
        "installer_quote",
        "backup_target",
        "confidence",
        "combined_feasibility",
    }
    verdicts = ordinary_bundle.decision.individual_verdicts
    assert {verdict.key for verdict in verdicts} == expected_keys
    for verdict in verdicts:
        assert verdict.meaning.strip()
        assert verdict.evidence.strip()
        assert verdict.action.strip()
        assert verdict.changes_verdict.strip()


def test_individual_verdicts_reconcile_with_no_feasible_plan(
    infeasible_bundle,
) -> None:
    verdicts = {
        verdict.key: verdict
        for verdict in infeasible_bundle.decision.individual_verdicts
    }
    assert verdicts["solar_installation"].status == ComponentStatus.NO
    assert verdicts["recommended_solar_size"].status == ComponentStatus.UNCERTAIN
    assert verdicts["battery_backup"].status == ComponentStatus.NOT_ENOUGH_INFORMATION
    assert verdicts["budget"].status == ComponentStatus.FAIL
    assert verdicts["backup_budget"].status == ComponentStatus.FAIL
    assert verdicts["combined_feasibility"].status == ComponentStatus.NO


def test_mandatory_bill_target_filters_then_applies_preferences_and_objective(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        bill_target_mode=BillTargetMode.TARGET_AVERAGE,
        bill_target_requirement_mode=BillTargetRequirementMode.MANDATORY,
        target_average_monthly_bill_pkr=20_000,
        budget_pkr=2_500_000,
        budget_requirement_mode=RequirementMode.MANDATORY,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    assert bundle.recommendations.combined_plan is not None
    compliant = [
        item
        for item in bundle.retained_evaluations
        if item.priced and item.all_mandatory_constraints_met
    ]
    assert compliant
    assert all(item.constraints.bill_target_met for item in compliant)
    preference_compliant = [
        item for item in compliant if item.constraints.export_limit_met
    ]
    ranked_pool = preference_compliant or compliant
    expected = max(
        ranked_pool,
        key=lambda item: (
            item.plan.first_year_bill_savings_pkr,
            item.plan.cash_npv_pkr,
            -item.plan.upfront_cost_pkr,
        ),
    )
    assert (
        bundle.recommendations.combined_plan.identifiers.configuration_hash
        == expected.plan.identifiers.configuration_hash
    )


def test_bill_target_budget_conflict_is_quantified(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        bill_target_mode=BillTargetMode.TARGET_AVERAGE,
        bill_target_requirement_mode=BillTargetRequirementMode.MANDATORY,
        target_average_monthly_bill_pkr=1_000,
        budget_pkr=300_000,
        budget_requirement_mode=RequirementMode.MANDATORY,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    target = bundle.bill_target
    assert bundle.decision.overall_verdict == OverallVerdict.NO_FEASIBLE_PLAN
    assert target is not None
    # A plan can technically meet the bill target while remaining infeasible
    # because the required system exceeds the mandatory budget.
    assert target.target_met is True
    assert target.best_achievable_average_within_budget_pkr is not None
    assert target.additional_budget_needed_pkr is not None
    assert target.additional_budget_needed_pkr > 0
    assert "meets the average target" in target.shortfall_message


def test_bill_target_result_reconciles_with_monthly_ledger(
    ordinary_bundle,
) -> None:
    target = ordinary_bundle.bill_target
    plan = ordinary_bundle.decision.recommended_plan or ordinary_bundle.selected
    assert target is not None
    assert plan.billing is not None
    assert target.actual_average_bill_pkr == pytest.approx(
        sum(item.bill_after_solar_pkr for item in plan.billing.monthly) / 12
    )
    assert target.actual_peak_bill_pkr == pytest.approx(
        max(item.bill_after_solar_pkr for item in plan.billing.monthly)
    )


def test_recommendation_mode_is_independent_of_hidden_quote_answer(
    reference_data,
) -> None:
    cities, costs = reference_data
    base = default_plan_config(cities, costs)
    small_answer = replace(
        base,
        selected_system_size_kw=2,
        solar_quote_pkr=200_000,
        inverter_rating_kw=3,
    )
    large_answer = replace(
        base,
        selected_system_size_kw=80,
        solar_quote_pkr=9_000_000,
        inverter_rating_kw=100,
        quote_panel_brand="Answer leakage test",
    )
    small_bundle = build_analysis_bundle(small_answer, cities, costs)
    large_bundle = build_analysis_bundle(large_answer, cities, costs)
    small_plan = small_bundle.decision.recommended_plan
    large_plan = large_bundle.decision.recommended_plan
    assert small_plan is not None
    assert large_plan is not None
    assert (
        small_plan.system_size_kw,
        small_plan.battery_size_kwh,
        small_plan.inverter_rating_kw,
        small_plan.upfront_cost_pkr,
    ) == (
        large_plan.system_size_kw,
        large_plan.battery_size_kwh,
        large_plan.inverter_rating_kw,
        large_plan.upfront_cost_pkr,
    )


def test_quote_mode_compares_proposal_with_independent_recommendation(
    reference_data,
) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        selected_system_size_kw=20,
        solar_quote_pkr=3_000_000,
        inverter_rating_kw=20,
        quote_panel_wattage=550,
        quote_panel_quantity=36,
        quote_included_components=REQUIRED_QUOTE_COMPONENTS,
        quote_panel_brand="Example panel",
        quote_inverter_brand="Example inverter",
        quote_workmanship_warranty_years=2,
        quote_after_sales_note="Named service contact",
    )
    bundle = build_analysis_bundle(config, cities, costs)
    assessment = bundle.quote_assessment
    assert assessment is not None
    assert bundle.selected == bundle.plan_contract.primary_display_plan
    assert bundle.plan_contract.primary_evaluation is bundle.selected_evaluation
    assert bundle.plan_contract.exact_quote_plan is not None
    assert bundle.plan_contract.exact_quote_plan.system_size_kw == 20
    assert bundle.decision.recommended_plan is not None
    assert InstallerQuoteIssue.OVERSIZED in assessment.issues
    assert InstallerQuoteIssue.TOO_EXPENSIVE in assessment.issues
    assert assessment.recommended_solar_size_kw == (
        bundle.plan_contract.primary_recommended_plan.system_size_kw
    )


def test_incomplete_quote_is_not_labelled_good(reference_data) -> None:
    cities, costs = reference_data
    config = replace(
        default_plan_config(cities, costs),
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    assessment = bundle.quote_assessment
    assert assessment is not None
    assert InstallerQuoteIssue.INCOMPLETE in assessment.issues
    assert assessment.status == ComponentStatus.INCOMPLETE


def test_market_pricing_can_pass_but_material_bill_gap_requires_review(reference_data):
    from greeninvest.core.bill_reconciliation import reconcile_actual_bill
    from greeninvest.core.decision_domains import build_overall_consumer_decision
    from greeninvest.core.models import PlanConfig

    cities, costs = reference_data
    config = PlanConfig(
        monthly_consumption_kwh=(800.0,) * 12,
        quick_monthly_consumption_kwh=(800.0,) * 12,
        equipment_pricing_mode="average",
        current_average_monthly_bill_pkr=0,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    decision = bundle.decision
    assert decision.overall_verdict == OverallVerdict.YES
    assert decision.consumer_decision.status.value == "YES"
    assert not decision.consumer_decision.conditions
    assert bundle.bill_reconciliation is None
    evaluation = bundle.plan_contract.primary_evaluation
    assert evaluation and evaluation.priced
    assert evaluation.all_mandatory_constraints_met

    def assess(bill, choice=evaluation):
        updated = replace(config, current_average_monthly_bill_pkr=bill)
        return build_overall_consumer_decision(
            updated,
            bundle.recommendations,
            choice,
            bundle.confidence,
            bundle.sizing,
            bundle.solar_only,
            bundle.selected_with_battery,
            bundle.retained_evaluations,
            bundle.bill_target,
            None,
            reconcile_actual_bill(updated, evaluation.plan),
        )

    matched = evaluation.plan.first_year_bill_before_pkr / 12
    assert assess(matched).status.value == "YES"
    mismatch = assess(matched * 2)
    assert mismatch.status.value == "YES, WITH CONDITIONS"
    assert any("entered bill" in reason for reason in mismatch.conditions)
    provisional = assess(matched, replace(evaluation, price_confidence="Low"))
    assert provisional.status.value == "YES, WITH CONDITIONS"
    assert any("price" in reason for reason in provisional.conditions)
