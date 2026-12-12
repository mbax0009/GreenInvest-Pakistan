from __future__ import annotations

from greeninvest.core.models import (
    AuthoritativePlanContract,
    CandidateEvaluation,
    DecisionMode,
    PlanConfig,
    PlanResult,
    RecommendationBundle,
    SizingRecommendation,
)


def same_equipment(left: PlanResult, right: PlanResult) -> bool:
    """Compatibility name for exact immutable evaluation identity matching."""
    return left.identifiers.configuration_hash == right.identifiers.configuration_hash


def evaluation_for_plan(
    plan: PlanResult,
    evaluations: tuple[CandidateEvaluation, ...],
) -> CandidateEvaluation | None:
    return next((item for item in evaluations if item.plan is plan), None) or next(
        (item for item in evaluations if same_equipment(item.plan, plan)), None
    )


def build_authoritative_plan_contract(
    config: PlanConfig,
    *,
    optimizer_seed_plan: PlanResult,
    selected_quote_plan: PlanResult | None,
    sizing: SizingRecommendation,
    recommendations: RecommendationBundle,
    evaluations: tuple[CandidateEvaluation, ...],
    future_ready_plan: PlanResult | None,
) -> tuple[
    AuthoritativePlanContract,
    PlanResult | None,
    PlanResult | None,
]:
    """Resolve every normal consumer surface to one evaluated candidate."""
    # Candidate selection has already applied the universal ordering: hard
    # rules, complete preference satisfaction, objective, deterministic ties.
    # Never replace it here with a same-solar, backup-only, or future-only plan.
    primary = recommendations.combined_plan
    primary_evaluation = (
        evaluation_for_plan(primary, evaluations) if primary is not None else None
    )
    if primary is not None and primary_evaluation is None:
        raise ValueError(
            "The authoritative recommendation is not present in the evaluated "
            "candidate pool."
        )
    if primary_evaluation is not None:
        primary = primary_evaluation.plan

    closest_evaluation = (
        evaluation_for_plan(recommendations.closest_non_compliant_plan, evaluations)
        if recommendations.closest_non_compliant_plan is not None
        else None
    )
    exact_quote_evaluation = (
        evaluation_for_plan(selected_quote_plan, evaluations)
        if selected_quote_plan is not None
        else None
    )

    # Battery value is always a real counterfactual at the primary solar size.
    # Absence is explicit; never substitute the battery plan as solar-only.
    if primary is None:
        solar_only = None
        with_battery = None
    elif primary.battery_size_kwh <= 0:
        solar_only = primary
        with_battery = primary
    else:
        solar_only_evaluations = [
            item
            for item in evaluations
            if item.priced
            and item.plan.battery_size_kwh <= 0
            and abs(item.plan.system_size_kw - primary.system_size_kw) < 1e-9
        ]
        solar_only = (
            min(
                solar_only_evaluations,
                key=lambda item: (
                    abs(
                        item.plan.pv_inverter_rating_kw - primary.pv_inverter_rating_kw
                    ),
                    abs(item.plan.inverter_rating_kw - primary.inverter_rating_kw),
                    -item.plan.cash_npv_pkr,
                    item.plan.upfront_cost_pkr,
                ),
            ).plan
            if solar_only_evaluations
            else None
        )
        with_battery = primary
    export_heavy = next(
        (
            item.plan
            for item in evaluations
            if sizing.export_heavy_alternative_kw is not None
            and item.plan.battery_size_kwh <= 0
            and abs(item.plan.system_size_kw - sizing.export_heavy_alternative_kw)
            < 1e-9
        ),
        None,
    )
    quote_mode = config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
    saved_reevaluation_mode = (
        config.decision_mode == DecisionMode.REEVALUATE_SAVED_EXACT
    )
    status = (
        "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS"
        if recommendations.mandatory_requirements_active and primary is None
        else "QUOTE UNDER REVIEW; PRIMARY RECOMMENDATION REMAINS INDEPENDENT"
        if quote_mode and selected_quote_plan is not None
        else "SAVED EXACT PLAN RE-EVALUATED WITH CURRENT DATA"
        if saved_reevaluation_mode and primary is not None
        else "PRIMARY RECOMMENDATION AVAILABLE"
    )
    contract = AuthoritativePlanContract(
        input_configuration=config,
        optimizer_seed_plan=optimizer_seed_plan,
        primary_recommended_plan=primary,
        primary_display_plan=primary,
        exact_quote_plan=selected_quote_plan,
        mandatory_compliant_plan=recommendations.mandatory_compliant_plan,
        closest_non_compliant_plan=recommendations.closest_non_compliant_plan,
        financial_plan=recommendations.financial_plan,
        backup_compliant_plan=recommendations.backup_compliant_plan,
        future_ready_plan=future_ready_plan,
        export_heavy_alternative=export_heavy,
        display_mode=(
            "quote"
            if quote_mode
            else "saved_reevaluation"
            if saved_reevaluation_mode
            else "recommendation"
        ),
        status=status,
        selected_quote_plan=selected_quote_plan,
        backup_compliant_alternative=recommendations.backup_compliant_plan,
        future_ready_alternative=future_ready_plan,
        primary_evaluation=primary_evaluation,
        closest_non_compliant_evaluation=closest_evaluation,
        exact_quote_evaluation=exact_quote_evaluation,
    )
    return contract, solar_only, with_battery


__all__ = [
    "build_authoritative_plan_contract",
    "evaluation_for_plan",
    "same_equipment",
]
