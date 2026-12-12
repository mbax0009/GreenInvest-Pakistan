from __future__ import annotations

from greeninvest.core.models import (
    BillTargetResult,
    CandidateEvaluation,
    PlanConfig,
    PlanResult,
    RecommendationBundle,
)
from greeninvest.core.sizing import roof_area_required_m2


def _average_bill(plan: PlanResult) -> float:
    return plan.first_year_bill_after_pkr / 12


def _peak_bill_observation(plan: PlanResult) -> tuple[float, str | None]:
    if plan.billing and plan.billing.monthly:
        peak = max(plan.billing.monthly, key=lambda item: item.bill_after_solar_pkr)
        return peak.bill_after_solar_pkr, peak.month
    return _average_bill(plan), None


def _peak_bill(plan: PlanResult) -> float:
    return _peak_bill_observation(plan)[0]


def _same_solar(left: PlanResult, right: PlanResult) -> bool:
    return abs(left.system_size_kw - right.system_size_kw) < 1e-9


def _battery_impact(
    reference: PlanResult,
    evaluations: tuple[CandidateEvaluation, ...],
) -> str:
    comparable = [
        item.plan
        for item in evaluations
        if item.priced and _same_solar(item.plan, reference)
    ]
    solar_only = [plan for plan in comparable if plan.battery_size_kwh <= 0]
    if reference.battery_size_kwh <= 0:
        return (
            "The authoritative recommendation is solar-only, so no battery "
            "financial claim is included in the primary decision."
        )
    if not solar_only:
        return (
            "A like-for-like solar-only comparator is not available at the "
            "authoritative plan's solar size."
        )
    comparator = min(
        solar_only,
        key=lambda plan: (
            abs(plan.pv_inverter_rating_kw - reference.pv_inverter_rating_kw),
            -plan.cash_npv_pkr,
        ),
    )
    difference = _average_bill(reference) - _average_bill(comparator)
    if abs(difference) < 1:
        return (
            "At the same solar size, adding a battery does not materially "
            "change the estimated average grid bill."
        )
    direction = "lowers" if difference < 0 else "raises"
    return (
        f"At the same solar size, the authoritative battery plan {direction} "
        f"the estimated average bill by PKR {abs(difference):,.0f}/month."
    )


def build_bill_target_result(
    config: PlanConfig,
    recommendations: RecommendationBundle,
    selected: CandidateEvaluation,
    evaluations: tuple[CandidateEvaluation, ...],
    *,
    primary_plan: PlanResult | None = None,
) -> BillTargetResult:
    primary = primary_plan or recommendations.combined_plan or selected.plan
    target_average = config.effective_average_bill_target_pkr
    target_peak = config.effective_peak_bill_target_pkr
    target_is_active = target_average is not None or target_peak is not None

    actual_average = _average_bill(primary)
    actual_peak, peak_month = _peak_bill_observation(primary)
    average_gap = (
        max(0.0, actual_average - target_average) if target_average is not None else 0.0
    )
    peak_gap = max(0.0, actual_peak - target_peak) if target_peak is not None else 0.0

    priced = [item for item in evaluations if item.priced]
    within_budget = [item for item in priced if item.constraints.budget_limit_met]
    best_within_budget = (
        min(within_budget, key=lambda item: _average_bill(item.plan))
        if within_budget
        else None
    )
    best_peak_within_budget = (
        min(within_budget, key=lambda item: _peak_bill(item.plan))
        if within_budget
        else None
    )

    target_candidates = (
        [
            item
            for item in priced
            if (
                target_average is None
                or _average_bill(item.plan) <= target_average + 1e-9
            )
            and (target_peak is None or _peak_bill(item.plan) <= target_peak + 1e-9)
            and all(
                failure == "budget limit"
                for failure in item.failed_mandatory_constraints
            )
        ]
        if target_is_active
        else []
    )
    least_cost_target = (
        min(
            target_candidates,
            key=lambda item: (
                item.plan.upfront_cost_pkr,
                _average_bill(item.plan),
            ),
        )
        if target_candidates
        else None
    )
    additional_budget = (
        max(0.0, least_cost_target.plan.upfront_cost_pkr - config.budget_pkr)
        if least_cost_target is not None
        else None
    )

    average_target_met = (
        actual_average <= target_average + 1e-9 if target_average is not None else None
    )
    peak_target_met = (
        actual_peak <= target_peak + 1e-9 if target_peak is not None else None
    )
    target_met = (
        bool((average_target_met is not False) and (peak_target_met is not False))
        if target_is_active
        else None
    )
    best_average = (
        _average_bill(best_within_budget.plan)
        if best_within_budget is not None
        else None
    )
    best_peak, best_peak_month = (
        _peak_bill_observation(best_peak_within_budget.plan)
        if best_peak_within_budget is not None
        else (None, None)
    )
    target_metric = (
        "peak"
        if target_peak is not None
        else "average"
        if target_average is not None
        else None
    )
    target_bill = target_peak if target_metric == "peak" else target_average
    evaluated_bill = actual_peak if target_metric == "peak" else actual_average
    target_gap = (
        max(0.0, evaluated_bill - target_bill) if target_bill is not None else 0.0
    )

    if not target_is_active:
        shortfall_message = (
            "No explicit post-solar bill target is active; the app is reducing "
            "the bill according to the selected financial objective."
        )
    elif target_met:
        target_parts: list[str] = []
        if target_average is not None:
            target_parts.append(f"average target PKR {target_average:,.0f}")
        if target_peak is not None:
            target_parts.append(f"peak target PKR {target_peak:,.0f}")
        shortfall_message = (
            "The evaluated primary plan meets the " + " and ".join(target_parts) + "."
        )
    elif target_average is not None and best_average is not None:
        shortfall_message = (
            f"Your PKR {target_average:,.0f} monthly bill target cannot be "
            f"achieved within your PKR {config.budget_pkr:,.0f} budget. "
            f"The lowest estimated average bill within budget is "
            f"PKR {best_average:,.0f} per month."
        )
    elif target_peak is not None:
        shortfall_message = (
            f"The PKR {target_peak:,.0f} peak-month bill target is not met; "
            f"the evaluated plan reaches approximately PKR {actual_peak:,.0f}."
        )
    else:
        shortfall_message = (
            "The post-solar bill target is not met by the evaluated candidates."
        )

    target_plan = least_cost_target.plan if least_cost_target else None
    return BillTargetResult(
        mode=config.bill_target_mode,
        requirement_mode=config.bill_target_requirement_mode,
        current_average_bill_pkr=config.current_average_monthly_bill_pkr,
        ledger_average_bill_before_pkr=primary.first_year_bill_before_pkr / 12,
        target_average_bill_pkr=target_average,
        target_peak_bill_pkr=target_peak,
        target_metric=target_metric,
        target_bill_pkr=target_bill,
        evaluated_bill_pkr=evaluated_bill,
        bill_target_gap_pkr=target_gap,
        peak_month=peak_month,
        actual_average_bill_pkr=actual_average,
        actual_peak_bill_pkr=actual_peak,
        average_gap_pkr=average_gap,
        peak_gap_pkr=peak_gap,
        average_target_met=average_target_met,
        peak_target_met=peak_target_met,
        target_met=target_met,
        best_achievable_average_within_budget_pkr=best_average,
        best_achievable_peak_within_budget_pkr=best_peak,
        best_achievable_peak_month=best_peak_month,
        additional_budget_needed_pkr=additional_budget,
        target_solar_size_kw=(
            target_plan.system_size_kw if target_plan is not None else None
        ),
        target_roof_area_m2=(
            roof_area_required_m2(
                target_plan.system_size_kw,
                config.usable_roof_percent or 100.0,
            )
            if target_plan is not None
            else None
        ),
        battery_impact=_battery_impact(primary, evaluations),
        shortfall_message=shortfall_message,
        evaluation_role=(
            "primary recommendation"
            if primary_plan is not None
            else "closest non-compliant alternative"
        ),
        evaluation_configuration_hash=primary.identifiers.configuration_hash,
    )
