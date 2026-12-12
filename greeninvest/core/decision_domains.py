from __future__ import annotations

import math

from greeninvest.core.battery_model import calculate_incremental_battery_finance
from greeninvest.core.models import (
    BackupDecision,
    BatteryFinancialDecision,
    BillReconciliationResult,
    BillTargetDecision,
    BillTargetResult,
    CandidateEvaluation,
    ConfidenceResult,
    DecisionMode,
    DecisionStatus,
    InstallerQuoteAssessment,
    InstallerQuoteIssue,
    OverallConsumerDecision,
    OverallDecisionStatus,
    PlanConfig,
    PlanResult,
    PriceSource,
    PrimaryGoal,
    QuoteDecision,
    RecommendationBundle,
    RequirementMode,
    SizingRecommendation,
    SolarDecision,
)


def _pkr(value: float) -> str:
    return f"PKR {value:,.0f}"


def _evaluation_for(
    plan: PlanResult | None,
    evaluations: tuple[CandidateEvaluation, ...],
) -> CandidateEvaluation | None:
    if plan is None:
        return None
    return next(
        (
            item
            for item in evaluations
            if item.plan is plan
            or item.plan.identifiers.configuration_hash
            == plan.identifiers.configuration_hash
        ),
        None,
    )


def _weak_price(evaluation: CandidateEvaluation) -> bool:
    # MARKET_RATE and ordinary interpolation both use INTERPOLATED_CATALOGUE.
    # Look at the evidence behind that label, including each inverter.
    return (
        not evaluation.priced
        or evaluation.price_source
        in {PriceSource.RANGE_CATALOGUE, PriceSource.UNPRICED}
        or evaluation.price_confidence.lower() not in {"medium", "moderate", "high"}
        or any(
            getattr(item, "extrapolated", False)
            or getattr(item, "pricing_method", "") == "EXTRAPOLATED_REFERENCE"
            for item in evaluation.price_evidence
        )
    )


def _thin_margin(plan: PlanResult) -> bool:
    # Same one-factor downside as the battery screen. This is a sensitivity
    # check on initial cost only, not an assumed increase in the quotation.
    return plan.cash_npv_pkr <= 0.20 * plan.upfront_cost_pkr


def build_solar_decision(
    config: PlanConfig,
    recommendations: RecommendationBundle,
    sizing: SizingRecommendation,
    solar_only: PlanResult,
    confidence: ConfidenceResult,
    evaluations: tuple[CandidateEvaluation, ...],
    bill_target: BillTargetResult | None,
    reconciliation: BillReconciliationResult | None,
) -> tuple[SolarDecision, PlanResult]:
    primary_plan = recommendations.combined_plan
    if primary_plan is None:
        raise ValueError(
            "A solar decision cannot be built without an authoritative "
            "mandatory-compliant evaluation."
        )
    # Solar value is assessed without storage at the authoritative solar size;
    # the combined plan remains the overall recommendation.
    plan = solar_only
    evaluation = _evaluation_for(plan, evaluations)
    quotation_sizes = (primary_plan.system_size_kw,)
    recommended_range = None
    material_npv = plan.cash_npv_pkr > max(100_000.0, plan.upfront_cost_pkr * 0.1)
    payback_ok = (
        math.isfinite(plan.simple_payback_years)
        and plan.simple_payback_years <= config.maximum_payback_years
    )
    financial_confidence = (
        reconciliation.financial_confidence
        if reconciliation is not None
        else confidence.overall.level
    )
    if evaluation is None or not evaluation.priced:
        status = DecisionStatus.NOT_ENOUGH_INFORMATION
        headline = "Solar energy was screened, but financial value is unavailable"
        explanation = (
            "No active default price or exact selected quotation covers this "
            "configuration. Generation, grid-purchase, and bill-energy evidence "
            "remain available, but the plan is not financially ranked."
        )
    elif plan.cash_npv_pkr <= 0 or (
        config.payback_requirement_mode == RequirementMode.MANDATORY and not payback_ok
    ):
        status = DecisionStatus.NO
        headline = "The solar investment is not financially justified"
        explanation = (
            "The solar-only result has non-positive lifecycle value or does not "
            "meet the mandatory payback limit."
        )
    elif not material_npv or not payback_ok:
        status = DecisionStatus.MAYBE
        headline = "Solar value is positive but sensitive"
        explanation = (
            "Solar may be worthwhile, but the estimated value is small or the "
            "payback is outside the preferred screening period."
        )
    elif _weak_price(evaluation):
        status = DecisionStatus.YES_WITH_CONDITIONS
        headline = "Confirm the equipment price before proceeding"
        explanation = "The price relies on a provisional range, extrapolation or low-confidence evidence. Obtain a quote for this exact size."
    elif plan.first_year_bill_after_pkr >= plan.first_year_bill_before_pkr:
        status = DecisionStatus.YES_WITH_CONDITIONS
        headline = "Check the first-year bill"
        explanation = "The projected first-year bill does not fall. Check usage and tariff assumptions before proceeding."
    elif financial_confidence == "Low" and _thin_margin(plan):
        status = DecisionStatus.YES_WITH_CONDITIONS
        headline = "Verify the installed cost"
        explanation = "The inputs have low confidence and a 20% higher upfront cost would erase the projected net value."
    else:
        status = DecisionStatus.YES
        headline = "Solar is worthwhile under the calculated assumptions"
        explanation = (
            "The solar-only comparison has material positive value, meaningful "
            "bill reduction, and meets the solar-specific screening checks."
        )

    if len(quotation_sizes) > 1:
        quote_text = ", ".join(f"{value:g}" for value in quotation_sizes)
        action = (
            f"Obtain itemised quotations at {quote_text} kW within the "
            f"{quotation_sizes[0]:g}–{quotation_sizes[-1]:g} kW practical "
            "range, compare scope and warranties, then rerun quotation-check mode."
        )
        recommended_size = None
    else:
        action = (
            f"Obtain an itemised quotation near {quotation_sizes[0]:g} kW and "
            "confirm tariff, protections, scope, and warranties."
        )
        recommended_size = quotation_sizes[0]

    price_source = (
        evaluation.price_source.value if evaluation is not None else "Estimate"
    )
    evidence = [
        f"Authoritative-plan cash NPV: {_pkr(plan.cash_npv_pkr)}.",
        f"Simple payback: {plan.simple_payback_years:.1f} years.",
        (
            f"Estimated monthly bill falls from "
            f"{_pkr(plan.first_year_bill_before_pkr / 12)} to "
            f"{_pkr(plan.first_year_bill_after_pkr / 12)}."
        ),
        (
            f"Annual grid purchases remain {plan.first_year_grid_import_kwh:,.0f} kWh "
            f"({plan.grid_dependence_percent:.1f}% of load)."
        ),
        (
            f"Annual-energy match is about "
            f"{(sizing.raw_load_matched_size_kw or sizing.load_matched_size_kw):g} kW; "
            f"the primary {sizing.primary_objective_label or 'practical'} "
            f"recommendation is {primary_plan.system_size_kw:g} kW."
        ),
        f"Pricing source: {price_source}. Confirm the final quotation.",
        f"Cash NPV with a 20% higher upfront cost, other assumptions unchanged: {_pkr(plan.cash_npv_pkr - 0.2 * plan.upfront_cost_pkr)}.",
    ]
    if sizing.export_heavy_alternative_kw is not None:
        evidence.extend(
            [
                (
                    "Separate highest-export alternative: "
                    f"{sizing.export_heavy_alternative_kw:g} kW; it is not part "
                    "of the primary recommendation."
                ),
                (
                    "Export-heavy evidence: "
                    f"{(sizing.export_heavy_generation_ratio or 0):.2f}x "
                    "generation-to-consumption, "
                    f"{(sizing.export_heavy_export_share_percent or 0):.1f}% "
                    f"export share, and "
                    f"{(sizing.export_heavy_export_kwh or 0):,.0f} kWh exported."
                ),
                (
                    "Export-credit contribution: "
                    f"{_pkr(sizing.export_heavy_export_credit_pkr or 0)}; "
                    "cash NPV at the current export rate: "
                    f"{_pkr(sizing.export_heavy_npv_pkr or 0)}."
                ),
                (
                    "Cash NPV at half the export rate: "
                    f"{_pkr(sizing.export_heavy_reduced_export_npv_pkr or 0)}; "
                    "with zero export credit: "
                    f"{_pkr(sizing.export_heavy_zero_export_npv_pkr or 0)}."
                ),
                (
                    "Export-heavy alternative pricing confidence: "
                    f"{sizing.export_heavy_pricing_confidence or 'Unavailable'}."
                ),
            ]
        )
    if bill_target is not None and bill_target.target_average_bill_pkr is not None:
        evidence.append(
            f"Active bill target: {_pkr(bill_target.target_average_bill_pkr)} per month."
        )
    return (
        SolarDecision(
            status=status,
            headline=headline,
            explanation=explanation,
            recommended_size_kw=recommended_size,
            recommended_range_kw=recommended_range,
            action=action,
            evidence=evidence,
            confidence=financial_confidence,
            quotation_sizes_kw=quotation_sizes,
        ),
        plan,
    )


def build_battery_financial_decision(
    config: PlanConfig,
    solar_only: PlanResult,
    with_battery: PlanResult,
    reconciliation: BillReconciliationResult | None,
) -> BatteryFinancialDecision:
    if with_battery.battery_size_kwh <= 0:
        return BatteryFinancialDecision(
            status=DecisionStatus.NOT_APPLICABLE,
            headline="No battery is included in the selected comparison",
            explanation="Battery financial value is not applicable to a solar-only plan.",
            recommended_capacity_kwh=None,
            action="Add an actual battery quotation only if storage is being considered.",
            evidence=[
                "The authoritative recommended plan includes no battery capacity."
            ],
            confidence="Not applicable",
        )
    if solar_only.battery_size_kwh > 0:
        return BatteryFinancialDecision(
            status=DecisionStatus.NOT_ENOUGH_INFORMATION,
            headline="A same-solar solar-only comparator is unavailable",
            explanation=(
                "The primary plan includes storage, but the evaluated pool does not "
                "contain a solar-only counterfactual at the same solar size."
            ),
            recommended_capacity_kwh=None,
            action="Obtain and evaluate a same-solar quotation without storage.",
            evidence=[
                "No exact-same-solar solar-only evaluation is available for the primary plan."
            ],
            confidence="Low",
        )

    metrics = calculate_incremental_battery_finance(solar_only, with_battery)
    incremental_cost = with_battery.upfront_cost_pkr - solar_only.upfront_cost_pkr
    downside_npv = metrics.incremental_npv_pkr - incremental_cost * 0.2
    if metrics.incremental_npv_pkr <= 0:
        status = DecisionStatus.NO
        headline = "Do not buy the selected battery solely for savings"
        explanation = (
            "Its lifecycle value is negative compared with the same solar system "
            "without storage."
        )
    elif metrics.incremental_npv_ratio < 0.15:
        status = DecisionStatus.MARGINAL
        headline = "Battery savings value is marginal"
        explanation = (
            "The selected battery may add modest lifecycle value, but the result "
            "is small relative to cost and sensitive to price and replacement timing."
        )
    elif downside_npv < 0:
        status = DecisionStatus.MAYBE
        headline = "Battery value changes under reasonable downside assumptions"
        explanation = (
            "The base result is positive, but a 20% storage-cost downside removes "
            "the estimated advantage."
        )
    else:
        status = DecisionStatus.YES
        headline = "The selected battery adds material estimated lifecycle value"
        explanation = (
            "Incremental cashflows remain positive relative to the same solar "
            "system without storage."
        )

    confidence = (
        "Low"
        if reconciliation is not None and reconciliation.material_gap
        else with_battery.confidence_level
    )
    irr = (
        f"{metrics.incremental_irr_percent:.1f}%"
        if metrics.incremental_irr_percent is not None
        else "not defined"
    )
    discounted_payback = (
        f"{metrics.discounted_incremental_payback_years:.1f} years"
        if math.isfinite(metrics.discounted_incremental_payback_years)
        else "not achieved in the analysis period"
    )
    evidence = [
        f"Incremental installed cost: {_pkr(incremental_cost)}.",
        f"Incremental NPV: {_pkr(metrics.incremental_npv_pkr)}.",
        f"Incremental NPV ratio: {metrics.incremental_npv_ratio:.1%}.",
        f"Incremental IRR: {irr}; discounted payback: {discounted_payback}.",
        f"Break-even installed battery price: {_pkr(metrics.break_even_purchase_price_pkr)}.",
        f"20% storage-cost downside NPV: {_pkr(downside_npv)}.",
        (
            "Value remains sensitive to battery price, import/export spread, "
            "dispatch, degradation, and replacement year."
        ),
    ]
    return BatteryFinancialDecision(
        status=status,
        headline=headline,
        explanation=explanation,
        recommended_capacity_kwh=with_battery.battery_size_kwh,
        action=(
            "Do not buy for savings alone without an itemised battery and inverter "
            "quotation and a downside rerun."
            if status
            in {DecisionStatus.MARGINAL, DecisionStatus.MAYBE, DecisionStatus.NO}
            else "Verify the itemised price, usable capacity, warranty, and replacement assumptions."
        ),
        evidence=evidence,
        confidence=confidence,
    )


def build_backup_decision(
    config: PlanConfig,
    selected: CandidateEvaluation,
    recommendations: RecommendationBundle,
    sizing: SizingRecommendation,
) -> BackupDecision:
    backup = selected.backup
    if config.backup_requirement_mode == RequirementMode.NOT_REQUIRED:
        return BackupDecision(
            status=DecisionStatus.NOT_APPLICABLE,
            headline="No outage-backup target is active",
            explanation="The current calculation makes no backup claim.",
            target_hours=0.0,
            achievable_hours=backup.estimated_backup_hours,
            required_capacity_kwh=0.0,
            recommended_capacity_kwh=None,
            budget_gap_pkr=None,
            action="Set a critical-load and outage-duration target if backup is needed.",
            evidence=[],
        )

    checks = (
        backup.battery_energy_sufficient,
        backup.inverter_power_sufficient,
        backup.inverter_surge_sufficient,
        backup.battery_power_sufficient,
        backup.approximate_daily_recharge_met,
    )
    target_met = backup.estimated_backup_hours + 1e-9 >= config.backup_hours_required
    status = DecisionStatus.YES if target_met and all(checks) else DecisionStatus.NO
    full_plan = recommendations.backup_compliant_plan
    recommended_capacity = (
        full_plan.battery_size_kwh
        if full_plan is not None
        else math.ceil(backup.required_battery_capacity_kwh / 2.5) * 2.5
    )
    if full_plan is not None:
        budget_gap = max(0.0, full_plan.upfront_cost_pkr - config.budget_pkr)
    else:
        budget_gap = None
    return BackupDecision(
        status=status,
        headline=(
            "The selected battery meets the backup target"
            if status == DecisionStatus.YES
            else "The selected battery does not meet the backup target"
        ),
        explanation=(
            f"The selected {selected.plan.battery_size_kwh:g} kWh battery provides "
            f"about {backup.estimated_backup_hours:.2f} hours against the "
            f"{config.backup_hours_required:g}-hour target."
        ),
        target_hours=config.backup_hours_required,
        achievable_hours=backup.estimated_backup_hours,
        required_capacity_kwh=backup.required_battery_capacity_kwh,
        recommended_capacity_kwh=recommended_capacity,
        budget_gap_pkr=budget_gap,
        action=(
            "Confirm critical loads and inverter data with the installer."
            if status == DecisionStatus.YES
            else (
                "Reduce the backup duration or critical load, phase storage, or "
                "increase the budget for full backup."
            )
        ),
        evidence=[
            (
                f"Required nominal storage is about "
                f"{backup.required_battery_capacity_kwh:.1f} kWh."
            ),
            (
                f"Backup inverter minimum is {backup.minimum_inverter_kw:.1f} kW "
                f"continuous / {backup.minimum_inverter_surge_kw:.1f} kW surge."
            ),
            (
                f"The selected battery inverter is "
                f"{selected.plan.battery_inverter_continuous_kw:g} kW continuous / "
                f"{selected.plan.battery_inverter_surge_kw:g} kW surge."
            ),
            (
                f"Full-target budget gap: {_pkr(budget_gap)}."
                if budget_gap is not None
                else "No fully backup-compliant priced plan was found."
            ),
        ],
    )


def build_bill_target_decision(
    plan: PlanResult,
    result: BillTargetResult | None,
) -> BillTargetDecision:
    estimated = (
        result.evaluated_bill_pkr
        if result is not None and result.target_metric is not None
        else plan.first_year_bill_after_pkr / 12
    )
    if result is None or result.target_met is None:
        return BillTargetDecision(
            status=DecisionStatus.NOT_APPLICABLE,
            target_monthly_bill_pkr=None,
            estimated_monthly_bill_pkr=estimated,
            gap_pkr=None,
            action="Set a desired average or peak-month bill only if it is a decision requirement.",
        )
    target = result.target_bill_pkr
    gap = result.bill_target_gap_pkr
    status = (
        DecisionStatus.YES
        if result.target_met
        else DecisionStatus.NO
        if result.requirement_mode.value == "mandatory"
        else DecisionStatus.PARTIAL
        if target is not None and gap <= max(1_000.0, target * 0.1)
        else DecisionStatus.NO
    )
    return BillTargetDecision(
        status=status,
        target_monthly_bill_pkr=target,
        estimated_monthly_bill_pkr=estimated,
        gap_pkr=gap,
        action=(
            "Keep the verified assumptions used for this result."
            if result.target_met
            else "Revise the target or compare the quantified cost of a lower bill."
        ),
    )


def build_quote_decision(
    config: PlanConfig,
    assessment: InstallerQuoteAssessment | None,
) -> QuoteDecision:
    if config.decision_mode != DecisionMode.CHECK_INSTALLER_QUOTE:
        return QuoteDecision(
            status=DecisionStatus.NOT_APPLICABLE,
            headline="No installer quotation is being checked",
            explanation="The current result uses screening estimates.",
            action="Use quotation-check mode when an itemised proposal is available.",
        )
    if assessment is None:
        return QuoteDecision(
            status=DecisionStatus.NOT_ENOUGH_INFORMATION,
            headline="The installer quotation cannot yet be assessed",
            explanation="Essential quotation details are missing.",
            action="Enter equipment, installation scope, taxes, protections, and warranties.",
        )
    rejecting = {
        InstallerQuoteIssue.FINANCIALLY_WEAK,
        InstallerQuoteIssue.BACKUP_INADEQUATE,
        InstallerQuoteIssue.TOO_EXPENSIVE,
    }
    conditional = {
        InstallerQuoteIssue.OVERSIZED,
        InstallerQuoteIssue.UNDERSIZED,
        InstallerQuoteIssue.INCOMPLETE,
        InstallerQuoteIssue.REQUIRES_MORE_INFORMATION,
    }
    if any(issue in rejecting for issue in assessment.issues):
        status = DecisionStatus.NO
    elif any(issue in conditional for issue in assessment.issues):
        status = DecisionStatus.YES_WITH_CONDITIONS
    else:
        status = DecisionStatus.YES
    return QuoteDecision(
        status=status,
        headline=assessment.summary,
        explanation=(
            "The quotation verdict is independent of whether solar as a category "
            "is worthwhile."
        ),
        action=assessment.recommended_action,
    )


def _build_no_feasible_consumer_decision(
    config: PlanConfig,
    recommendations: RecommendationBundle,
    confidence: ConfidenceResult,
    bill_target: BillTargetResult | None,
    quote_assessment: InstallerQuoteAssessment | None,
) -> OverallConsumerDecision:
    """Return a terminal no-recommendation state without promoting a fallback."""
    target_active = bill_target is not None and bill_target.target_met is not None
    return OverallConsumerDecision(
        status=OverallDecisionStatus.NO_FEASIBLE_COMBINED_PLAN,
        headline="NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS",
        recommended_action=(
            "Revise at least one mandatory requirement or increase the budget, "
            "then calculate again. The closest alternative is diagnostic only."
        ),
        recommended_plan=None,
        solar_decision=SolarDecision(
            status=DecisionStatus.NO,
            headline="No solar plan can be recommended under the current rules",
            explanation=(
                "Every priced evaluated candidate fails at least one mandatory "
                "requirement. No non-compliant plan is presented as recommended."
            ),
            recommended_size_kw=None,
            recommended_range_kw=None,
            action="Revise the conflicting mandatory inputs and calculate again.",
            evidence=(
                list(recommendations.conflict_messages)
                or ["No priced evaluated candidate passes every mandatory requirement."]
            ),
            confidence="Not applicable",
        ),
        battery_financial_decision=BatteryFinancialDecision(
            status=DecisionStatus.NOT_APPLICABLE,
            headline="Battery value is not a primary recommendation",
            explanation=(
                "There is no mandatory-compliant primary plan from which to "
                "build a like-for-like battery comparison."
            ),
            recommended_capacity_kwh=None,
            action="Resolve primary-plan feasibility before comparing storage.",
            evidence=[
                "No mandatory-compliant primary evaluation is available for comparison."
            ],
            confidence="Not applicable",
        ),
        backup_decision=BackupDecision(
            status=DecisionStatus.NOT_ENOUGH_INFORMATION,
            headline="No compliant backup plan is available",
            explanation=(
                "The closest evaluated alternative is shown only in the separate "
                "diagnostic section."
            ),
            target_hours=config.backup_hours_required,
            achievable_hours=0.0,
            required_capacity_kwh=0.0,
            recommended_capacity_kwh=None,
            budget_gap_pkr=None,
            action="Revise backup scope, budget, or another conflicting rule.",
            evidence=[],
        ),
        bill_target_decision=BillTargetDecision(
            status=(
                DecisionStatus.NO if target_active else DecisionStatus.NOT_APPLICABLE
            ),
            target_monthly_bill_pkr=(
                bill_target.target_bill_pkr if bill_target is not None else None
            ),
            estimated_monthly_bill_pkr=(
                bill_target.evaluated_bill_pkr
                if target_active and bill_target is not None
                else config.current_average_monthly_bill_pkr
            ),
            gap_pkr=(
                bill_target.bill_target_gap_pkr
                if target_active and bill_target is not None
                else None
            ),
            action=(
                "Revise the mandatory bill target or fund a compliant plan."
                if target_active
                else "No bill target is active."
            ),
        ),
        quote_decision=build_quote_decision(config, quote_assessment),
        conditions=list(recommendations.conflict_messages),
        next_steps=[
            "Review the failed mandatory constraints in the closest-alternative section.",
            "Revise one requirement or the available budget.",
            "Calculate again before requesting or accepting a quotation.",
        ],
    )


def build_overall_consumer_decision(
    config: PlanConfig,
    recommendations: RecommendationBundle,
    selected: CandidateEvaluation,
    confidence: ConfidenceResult,
    sizing: SizingRecommendation,
    solar_only: PlanResult | None,
    with_battery: PlanResult | None,
    evaluations: tuple[CandidateEvaluation, ...],
    bill_target: BillTargetResult | None,
    quote_assessment: InstallerQuoteAssessment | None,
    reconciliation: BillReconciliationResult | None,
) -> OverallConsumerDecision:
    if recommendations.combined_plan is None:
        return _build_no_feasible_consumer_decision(
            config,
            recommendations,
            confidence,
            bill_target,
            quote_assessment,
        )

    primary_plan = recommendations.combined_plan
    if solar_only is None:
        solar = SolarDecision(
            status=DecisionStatus.NOT_ENOUGH_INFORMATION,
            headline="A same-solar solar-only comparison is unavailable",
            explanation=(
                "The primary configuration was evaluated, but no priced solar-only "
                "candidate at exactly the same solar size is available."
            ),
            recommended_size_kw=primary_plan.system_size_kw,
            recommended_range_kw=None,
            action="Obtain and evaluate an itemised same-solar quotation without storage.",
            evidence=[
                "No different solar size or battery plan was substituted as the counterfactual."
            ],
            confidence="Low",
            quotation_sizes_kw=(primary_plan.system_size_kw,),
        )
        solar_plan = primary_plan
        comparison_plan = with_battery or primary_plan
        battery = build_battery_financial_decision(
            config,
            comparison_plan,
            comparison_plan,
            reconciliation,
        )
    else:
        solar, solar_plan = build_solar_decision(
            config,
            recommendations,
            sizing,
            solar_only,
            confidence,
            evaluations,
            bill_target,
            reconciliation,
        )
        battery_plan = with_battery or primary_plan
        battery = build_battery_financial_decision(
            config,
            solar_only,
            battery_plan,
            reconciliation,
        )
    backup = build_backup_decision(config, selected, recommendations, sizing)
    bill = build_bill_target_decision(selected.plan, bill_target)
    quote = build_quote_decision(config, quote_assessment)

    backup_budget_conflict = (
        config.backup_requirement_mode == RequirementMode.MANDATORY
        and config.budget_requirement_mode == RequirementMode.MANDATORY
        and backup.budget_gap_pkr is not None
        and backup.budget_gap_pkr > 0
    )
    conditions: list[str] = []
    if solar.status == DecisionStatus.YES_WITH_CONDITIONS:
        conditions.append(solar.explanation)
    elif _weak_price(selected):
        conditions.append(
            "Verify the installed price for the selected equipment. At least one cost is provisional or extrapolated."
        )
    elif confidence.overall.level == "Low" and _thin_margin(primary_plan):
        conditions.append(
            "A 20% increase in the total installed cost would eliminate the combined plan’s estimated net value."
        )
    if (
        config.budget_requirement_mode != RequirementMode.NOT_REQUIRED
        and not selected.constraints.budget_limit_met
    ):
        conditions.append(
            f"The plan exceeds your preferred budget by {_pkr(primary_plan.upfront_cost_pkr - config.budget_pkr)}."
        )
    if (
        config.roof_requirement_mode != RequirementMode.NOT_REQUIRED
        and not selected.constraints.roof_limit_met
    ):
        conditions.append("The selected size exceeds your stated usable roof area.")
    if bill.status in {DecisionStatus.NO, DecisionStatus.PARTIAL}:
        conditions.append("The estimated bill exceeds your selected bill target.")
    if backup.status == DecisionStatus.NO:
        conditions.append(
            f"The selected battery provides about {backup.achievable_hours:.2f} hours, "
            f"not the requested {backup.target_hours:g} hours."
        )
    if backup_budget_conflict:
        conditions.append("Full backup is outside the current budget.")
    if quote.status in {
        DecisionStatus.NO,
        DecisionStatus.YES_WITH_CONDITIONS,
        DecisionStatus.NOT_ENOUGH_INFORMATION,
    }:
        conditions.append(
            "The installer quotation must be completed, revised, or verified."
        )
    if reconciliation is not None and reconciliation.material_gap:
        conditions.append(
            f"Your entered bill is {_pkr(reconciliation.actual_bill_entered_pkr)} per month. "
            f"The tariff estimate is {_pkr(reconciliation.model_reconstructed_bill_pkr)} "
            f"({abs(reconciliation.bill_reconstruction_gap_percent):.1f}% difference). Check units, taxes and fixed charges."
        )

    if solar.status == DecisionStatus.NO:
        overall = OverallDecisionStatus.NO
        headline = "Do not proceed with the current solar investment"
    elif solar.status in {
        DecisionStatus.MAYBE,
        DecisionStatus.MARGINAL,
    }:
        overall = OverallDecisionStatus.MAYBE
        headline = "Solar may be worthwhile, but the evidence is sensitive"
    elif solar.status == DecisionStatus.NOT_ENOUGH_INFORMATION:
        overall = OverallDecisionStatus.NOT_ENOUGH_INFORMATION
        headline = "More information is needed before deciding on solar"
    elif primary_plan.cash_npv_pkr <= 0 and config.primary_goal != PrimaryGoal.BACKUP:
        overall = OverallDecisionStatus.NO
        headline = "The combined investment has no positive lifecycle value"
    elif backup_budget_conflict:
        overall = OverallDecisionStatus.YES_WITH_CONDITIONS
        headline = (
            "Install solar, but full "
            f"{config.backup_hours_required:g}-hour backup is outside the current budget"
        )
    elif conditions:
        overall = OverallDecisionStatus.YES_WITH_CONDITIONS
        headline = "Proceed with solar after resolving the important conditions"
    else:
        overall = OverallDecisionStatus.YES
        headline = "Proceed with the recommended solar plan"

    next_steps = [solar.action]
    if reconciliation is not None and reconciliation.material_gap:
        next_steps.append("Reconcile the modelled bill with a recent electricity bill.")
    if config.backup_requirement_mode != RequirementMode.NOT_REQUIRED:
        next_steps.append(backup.action)
    if primary_plan.battery_size_kwh > 0:
        next_steps.append(
            "Confirm battery and inverter ratings, warranty and installed price."
        )
    if config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE:
        next_steps.append(quote.action)
    recommended_action = (
        "Proceed with solar after obtaining verified quotations in the provisional "
        f"{solar.recommended_range_kw[0]:g}–{solar.recommended_range_kw[1]:g} kW "
        "range. Do not treat the selected battery as a full backup solution. "
        "Reduce backup duration or critical load, phase storage, or increase the budget."
        if solar.recommended_range_kw is not None and backup.status == DecisionStatus.NO
        else "Review the costs and consider a smaller or less expensive system."
        if overall == OverallDecisionStatus.NO
        else "Review the checks below and recalculate with verified inputs."
        if overall == OverallDecisionStatus.YES_WITH_CONDITIONS
        else solar.action
    )
    return OverallConsumerDecision(
        status=overall,
        headline=headline,
        recommended_action=recommended_action,
        recommended_plan=selected.plan,
        solar_decision=solar,
        battery_financial_decision=battery,
        backup_decision=backup,
        bill_target_decision=bill,
        quote_decision=quote,
        conditions=conditions,
        next_steps=next_steps,
    )
