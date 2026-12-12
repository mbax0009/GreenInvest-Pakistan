from __future__ import annotations

import math

from greeninvest.core.decision_domains import build_overall_consumer_decision
from greeninvest.core.models import (
    BillReconciliationResult,
    BillTargetResult,
    CandidateEvaluation,
    ComponentStatus,
    ComponentVerdict,
    ConfidenceResult,
    DecisionMode,
    DecisionResult,
    DecisionStatus,
    InstallerQuoteAssessment,
    InstallerQuoteIssue,
    OverallConsumerDecision,
    OverallDecisionStatus,
    OverallVerdict,
    PlanConfig,
    PlanResult,
    PrimaryGoal,
    RecommendationBundle,
    RequirementMode,
    RiskItem,
    SizingRecommendation,
    ValidationMessage,
)
from greeninvest.core.sizing import roof_capacity_limit_kw


def _pkr(value: float) -> str:
    return f"PKR {value:,.0f}"


def _confidence(
    config: PlanConfig, validation: tuple[ValidationMessage, ...]
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    score = 0
    if config.load_data_source != "Average monthly estimate":
        score += 2
        reasons.append("A twelve-month consumption history is included.")
    else:
        reasons.append("Only one average month is available.")
    if config.tariff_manual_override:
        score += 1
        reasons.append("Bill-specific tariff values were entered.")
    else:
        score += 1
        reasons.append(
            "The 2026 reference tariff schedule is matched to the selected consumer category."
        )
    if config.load_profile == "Custom screening percentage":
        reasons.append("Self-consumption is still a user-entered screening assumption.")
    else:
        reasons.append("Self-consumption uses a synthetic customer profile.")
    if any(message.level == "error" for message in validation):
        return "Low", reasons
    if score >= 3:
        return "Moderate", reasons
    return "Low", reasons


def build_decision(
    config: PlanConfig,
    sizing: SizingRecommendation,
    solar_only: PlanResult,
    selected_with_battery: PlanResult,
    validation: tuple[ValidationMessage, ...],
) -> DecisionResult:
    selected = sizing.selected
    recommended = sizing.recommended
    if selected is None or recommended is None:
        raise ValueError(
            "Legacy decision construction requires selected and recommended plans."
        )
    confidence, confidence_reasons = _confidence(config, validation)
    size_difference = recommended.system_size_kw - selected.system_size_kw
    savings_difference = (
        recommended.first_year_bill_savings_pkr - selected.first_year_bill_savings_pkr
    )
    cost_difference = recommended.upfront_cost_pkr - selected.upfront_cost_pkr
    export_difference = (
        recommended.export_dependence_percent - selected.export_dependence_percent
    )

    if selected.cash_npv_pkr <= 0:
        code = "REWORK_PLAN"
        headline = "Rework the quotation or system size before proceeding"
    elif abs(size_difference) < 0.01:
        code = "SELECTED_SIZE_FITS"
        headline = "Your selected size is a reasonable screening fit"
    elif size_difference < 0:
        code = "REDUCE_SIZE"
        headline = f"Consider reducing the system to {recommended.system_size_kw:g} kW"
    else:
        code = "INCREASE_SIZE"
        headline = f"Consider {recommended.system_size_kw:g} kW for the selected goal"

    reasons = [
        f"The recommended option follows the goal: {config.primary_goal.value.lower()}.",
        (
            f"It changes estimated first-year bill savings by {_pkr(savings_difference)} "
            f"and export dependence by {export_difference:+.1f} percentage points."
        ),
        (
            f"The selected plan has {_pkr(selected.cash_npv_pkr)} cash-purchase NPV "
            f"and {selected.export_dependence_percent:.1f}% export dependence."
        ),
    ]

    risks: list[str] = []
    actions: list[str] = []
    if not config.tariff_manual_override:
        risks.append(
            "Tariff values are illustrative and have no verified official effective date."
        )
        actions.append(
            "Replace import and export rates with values from the latest bill and utility agreement."
        )
    if config.load_data_source == "Average monthly estimate":
        risks.append("Seasonal consumption is inferred from one average month.")
        actions.append(
            "Enter twelve monthly bill readings before relying on the recommended size."
        )
    if selected.export_dependence_percent > config.maximum_export_percent:
        excess = selected.export_dependence_percent - config.maximum_export_percent
        shiftable_kwh = max(
            0,
            selected.first_year_export_kwh
            - selected.first_year_generation_kwh * config.maximum_export_percent / 100,
        )
        risks.append(
            f"Export dependence exceeds the selected limit by {excess:.1f} percentage points."
        )
        actions.append(
            f"Compare the {recommended.system_size_kw:g} kW option or shift about "
            f"{shiftable_kwh / 12:,.0f} kWh per month into solar hours."
        )
    if size_difference != 0:
        direction = "reduce" if size_difference < 0 else "increase"
        actions.append(
            f"{direction.capitalize()} the proposed size from {selected.system_size_kw:g} kW "
            f"to about {recommended.system_size_kw:g} kW; estimated upfront cost changes by {_pkr(cost_difference)}."
        )
    quote_per_kw = selected.solar_cost_pkr / selected.system_size_kw
    if quote_per_kw > 160_000:
        target = 160_000 * selected.system_size_kw
        actions.append(
            f"Ask the installer to justify or reduce the solar quote by about {_pkr(max(0, selected.solar_cost_pkr - target))}."
        )
        risks.append("The quoted cost per kW is high for the broad screening range.")

    battery_incremental_npv = (
        selected_with_battery.cash_npv_pkr - solar_only.cash_npv_pkr
    )
    if config.battery_required and battery_incremental_npv < 0:
        risks.append(
            f"The battery reduces estimated NPV by {_pkr(abs(battery_incremental_npv))}."
        )
        actions.append(
            "Keep the battery only for a verified backup requirement, or compare a smaller battery."
        )

    while len(risks) < 3:
        risks.append(
            "The monthly screening model does not represent hourly load, shading measurements, or installer design."
        )
    while len(actions) < 3:
        actions.append(
            "Obtain an itemised quotation before making a purchase decision."
        )

    return DecisionResult(
        overall_verdict=(
            OverallVerdict.NO
            if code == "REWORK_PLAN"
            else OverallVerdict.YES_WITH_CONDITIONS
            if confidence == "Low"
            else OverallVerdict.YES
        ),
        decision_code=code,
        headline=headline,
        recommended_action=(
            f"Use approximately {recommended.system_size_kw:g} kW solar and "
            "obtain an itemised installer quotation."
        ),
        recommended_configuration=(
            f"{recommended.system_size_kw:g} kW solar"
            + (
                f" + {recommended.battery_size_kwh:g} kWh battery"
                if recommended.battery_size_kwh > 0
                else ", solar only"
            )
        ),
        financial_summary=(
            f"Estimated upfront cost {_pkr(recommended.upfront_cost_pkr)}, "
            f"first-year bill savings {_pkr(recommended.first_year_bill_savings_pkr)}, "
            f"cash NPV {_pkr(recommended.cash_npv_pkr)}."
        ),
        main_reasons=reasons[:3],
        main_risks=risks[:3],
        recommended_actions=actions[:3],
        confidence_level=confidence,
        confidence_reasons=confidence_reasons,
        individual_verdicts=(
            ComponentVerdict(
                key="solar_installation",
                label="Solar installation",
                status=(
                    ComponentStatus.NO
                    if code == "REWORK_PLAN"
                    else ComponentStatus.YES_WITH_CONDITIONS
                ),
                meaning=headline,
                evidence=(
                    f"The screened cash NPV is {_pkr(recommended.cash_npv_pkr)}."
                ),
                action="Obtain an itemised quotation before purchasing.",
                changes_verdict=(
                    "Verified bills, tariff terms, and quote "
                    "details can change this screening result."
                ),
            ),
        ),
        recommended_plan=recommended,
    )


def build_risks(
    config: PlanConfig,
    selected: PlanResult,
    solar_only: PlanResult,
    selected_with_battery: PlanResult,
    validation: tuple[ValidationMessage, ...],
) -> tuple[RiskItem, ...]:
    battery_incremental_npv = (
        selected_with_battery.cash_npv_pkr - solar_only.cash_npv_pkr
    )
    discounted = selected.discounted_payback_years
    risks = [
        RiskItem(
            "Data-quality risk",
            "Needs verification"
            if not config.tariff_manual_override
            else "User supplied",
            config.load_data_source,
            "Inputs determine confidence separately from profitability.",
            "Weak input evidence can make an attractive estimate unreliable.",
            "Use twelve bills and bill-specific tariffs.",
        ),
        RiskItem(
            "Energy-model risk",
            "Screening only",
            f"{selected.total_system_loss_percent:.1f}% assumed system loss",
            "The model uses monthly energy and a synthetic within-day usage fraction.",
            "It cannot verify hourly self-consumption, clipping, or battery state of charge.",
            "Use hourly load and generation data for engineering design.",
        ),
        RiskItem(
            "Financial risk",
            "Positive NPV" if selected.cash_npv_pkr > 0 else "Negative NPV",
            f"Discounted payback: {discounted:.1f} years"
            if math.isfinite(discounted)
            else "No discounted payback",
            "Results depend on discount, escalation, replacement, and quote assumptions.",
            "Small assumption changes can materially change long-term value.",
            "Review the named financial preset and run the on-demand sensitivity analysis.",
        ),
        RiskItem(
            "Export exposure",
            "Within limit"
            if selected.export_dependence_percent <= config.maximum_export_percent
            else "Above limit",
            f"{selected.export_dependence_percent:.1f}% of generation exported",
            "Exported energy earns a lower and less certain value than on-site use.",
            "High export dependence makes returns more sensitive to export rules.",
            "Reduce size, shift load to daytime, or test lower export-rate scenarios.",
        ),
        RiskItem(
            "Equipment risk",
            "Assumptions only",
            f"Replacement cost included: {_pkr(selected.replacement_total_pkr)}",
            "Brand quality is not ranked and warranty inputs are not independently verified.",
            "Equipment failure or excluded protections can raise lifecycle cost.",
            "Request itemised equipment, protections, warranty, and after-sales terms.",
        ),
        RiskItem(
            "Backup shortfall",
            "Separate check required",
            f"{config.inverter_rating_kw:g} kW inverter; {config.battery_size_kwh:g} kWh battery",
            "Financial battery value does not prove backup suitability.",
            "Both simultaneous power and usable energy must meet essential loads.",
            "Use the Battery and Backup page before treating storage as outage protection.",
        ),
        RiskItem(
            "Financing risk",
            config.financing.purchase_mode.value,
            f"Net monthly impact: {_pkr(selected.financing.first_year_net_monthly_impact_pkr)}",
            "An absolute project cost is not a measure of affordability.",
            "Debt payments can exceed monthly bill savings even when cash NPV is positive.",
            "Compare the instalment with bill savings and the household or business budget.",
        ),
    ]
    if config.battery_required:
        status = (
            "Financially additive"
            if battery_incremental_npv >= 0
            else "Financially negative"
        )
        risks.append(
            RiskItem(
                "Battery financial value",
                status,
                f"Incremental battery NPV: {_pkr(battery_incremental_npv)}",
                "Battery finance and backup value are separate decisions.",
                "Storage may be justified for outages while reducing investment return.",
                "Compare a smaller battery and calculate essential-load backup hours.",
            )
        )
    return tuple(risks)


def _same_configuration(left: PlanResult, right: PlanResult) -> bool:
    return (
        abs(left.system_size_kw - right.system_size_kw) < 1e-9
        and abs(left.battery_size_kwh - right.battery_size_kwh) < 1e-9
        and abs(left.inverter_rating_kw - right.inverter_rating_kw) < 1e-9
    )


def _evaluation_for_plan(
    plan: PlanResult | None,
    evaluations: tuple[CandidateEvaluation, ...],
) -> CandidateEvaluation | None:
    if plan is None:
        return None
    return next(
        (
            evaluation
            for evaluation in evaluations
            if _same_configuration(evaluation.plan, plan)
        ),
        None,
    )


def _component(
    key: str,
    label: str,
    status: ComponentStatus,
    meaning: str,
    evidence: str,
    action: str,
    changes_verdict: str,
) -> ComponentVerdict:
    return ComponentVerdict(
        key=key,
        label=label,
        status=status,
        meaning=meaning,
        evidence=evidence,
        action=action,
        changes_verdict=changes_verdict,
    )


def _individual_verdicts(
    config: PlanConfig,
    decision_plan: PlanResult | None,
    decision_evaluation: CandidateEvaluation | None,
    selected: CandidateEvaluation,
    confidence: ConfidenceResult,
    evaluations: tuple[CandidateEvaluation, ...],
    bill_target: BillTargetResult | None,
    quote_assessment: InstallerQuoteAssessment | None,
) -> tuple[ComponentVerdict, ...]:
    no_feasible_plan = decision_plan is None
    low_confidence = confidence.overall.level == "Low"

    if decision_plan is None:
        solar_status = ComponentStatus.NO
        solar_meaning = (
            "Do not purchase a system as the final answer to the current requirements."
        )
        solar_evidence = (
            "No priced, evaluated configuration passed every mandatory check."
        )
    elif (
        decision_plan is not None
        and decision_plan.cash_npv_pkr <= 0
        and config.primary_goal != PrimaryGoal.BACKUP
    ):
        solar_status = ComponentStatus.NO
        solar_meaning = "Solar is not financially justified by this screening case."
        solar_evidence = (
            f"The recommended configuration has cash NPV "
            f"{_pkr(decision_plan.cash_npv_pkr)}."
        )
    else:
        solar_status = (
            ComponentStatus.YES_WITH_CONDITIONS
            if low_confidence
            else ComponentStatus.YES
        )
        solar_meaning = (
            "Solar is supported as a screening recommendation, subject to "
            "verification of the listed conditions."
        )
        solar_evidence = (
            f"The fully compliant plan has cash NPV "
            f"{_pkr(decision_plan.cash_npv_pkr)} and first-year bill savings "
            f"{_pkr(decision_plan.first_year_bill_savings_pkr)}."
        )

    if decision_plan is None:
        size_status = ComponentStatus.UNCERTAIN
        size_meaning = (
            "No solar size can be recommended under the current requirements."
        )
        size_evidence = "The exhaustive candidate result contains no compliant plan."
    elif config.decision_mode == DecisionMode.RECOMMEND_SYSTEM:
        size_status = ComponentStatus.SUITABLE
        size_meaning = "This is the independently recommended screening size."
        size_evidence = (
            f"The optimizer selected {decision_plan.system_size_kw:g} kW solar "
            "after applying the active requirements and goal."
        )
    else:
        size_difference = config.selected_system_size_kw - decision_plan.system_size_kw
        tolerance = max(0.5, decision_plan.system_size_kw * 0.1)
        if abs(size_difference) <= tolerance:
            size_status = ComponentStatus.SUITABLE
            size_meaning = (
                "The entered size is close to the recommended screening size."
            )
        elif size_difference < 0:
            size_status = ComponentStatus.TOO_SMALL
            size_meaning = "The entered size is below the recommended screening size."
        else:
            size_status = ComponentStatus.TOO_LARGE
            size_meaning = "The entered size is above the recommended screening size."
        size_evidence = (
            f"Entered: {config.selected_system_size_kw:g} kW; recommended: "
            f"{decision_plan.system_size_kw:g} kW."
        )

    no_battery_options = [
        item
        for item in evaluations
        if item.priced
        and item.all_mandatory_constraints_met
        and item.plan.battery_size_kwh <= 0
    ]
    if decision_plan is None:
        battery_financial_status = ComponentStatus.NOT_ENOUGH_INFORMATION
        battery_financial_meaning = (
            "Battery value cannot be recommended without a feasible primary plan."
        )
        battery_financial_evidence = (
            "No configuration satisfies all mandatory requirements."
        )
    elif decision_plan.battery_size_kwh <= 0:
        battery_financial_status = ComponentStatus.NO
        battery_financial_meaning = (
            "Do not add a battery solely for financial savings in this result."
        )
        battery_financial_evidence = (
            "The highest-ranked compliant plan achieves its result without a battery."
        )
    elif no_battery_options:
        best_without = max(
            no_battery_options,
            key=lambda item: item.plan.cash_npv_pkr,
        ).plan
        incremental_npv = decision_plan.cash_npv_pkr - best_without.cash_npv_pkr
        battery_financial_status = (
            ComponentStatus.YES if incremental_npv > 0 else ComponentStatus.NO
        )
        battery_financial_meaning = (
            "The battery adds estimated financial value."
            if incremental_npv > 0
            else "The battery does not add estimated financial value."
        )
        battery_financial_evidence = (
            f"Estimated NPV difference versus the best compliant solar-only "
            f"option is {_pkr(incremental_npv)}."
        )
    else:
        battery_financial_status = ComponentStatus.MAYBE
        battery_financial_meaning = (
            "The battery cannot be separated from the mandatory backup requirement."
        )
        battery_financial_evidence = (
            "No compliant solar-only comparator is available for this requirement set."
        )

    backup_requested = config.backup_requirement_mode != RequirementMode.NOT_REQUIRED
    backup_checks = (
        (
            decision_evaluation.constraints.backup_hours_met,
            decision_evaluation.constraints.battery_energy_met,
            decision_evaluation.constraints.inverter_continuous_power_met,
            decision_evaluation.constraints.inverter_surge_power_met,
            decision_evaluation.constraints.battery_discharge_power_met,
            decision_evaluation.constraints.approximate_daily_recharge_met,
        )
        if decision_evaluation is not None
        else ()
    )
    if not backup_requested:
        battery_backup_status = ComponentStatus.NOT_ENOUGH_INFORMATION
        battery_backup_meaning = "No outage-backup requirement is active."
        battery_backup_evidence = "Backup was not requested in the calculated inputs."
        backup_target_status = ComponentStatus.NOT_ENOUGH_INFORMATION
        backup_target_meaning = "No backup target was supplied."
        backup_target_evidence = (
            "Required backup duration is not an active requirement."
        )
    elif decision_evaluation is not None and backup_checks and all(backup_checks):
        battery_backup_status = ComponentStatus.YES
        battery_backup_meaning = "The recommended battery passes the backup checks."
        battery_backup_evidence = (
            f"Estimated backup is "
            f"{decision_evaluation.backup.estimated_backup_hours:.1f} hours "
            f"against a {config.backup_hours_required:g}-hour target."
        )
        backup_target_status = ComponentStatus.MET
        backup_target_meaning = "The configured backup target is met."
        backup_target_evidence = battery_backup_evidence
    elif backup_checks and any(backup_checks):
        battery_backup_status = ComponentStatus.PARTIAL
        battery_backup_meaning = (
            "Some backup checks pass, but the complete target is not met."
        )
        battery_backup_evidence = (
            f"{sum(backup_checks)} of {len(backup_checks)} power, energy, "
            "duration, and recharge checks pass."
        )
        backup_target_status = ComponentStatus.PARTIAL
        backup_target_meaning = "The backup target is only partly met."
        backup_target_evidence = battery_backup_evidence
    else:
        battery_backup_status = ComponentStatus.NO
        battery_backup_meaning = (
            "No recommended battery meets the complete backup requirement."
        )
        battery_backup_evidence = (
            "No fully compliant plan is available for the active backup checks."
        )
        backup_target_status = ComponentStatus.NOT_MET
        backup_target_meaning = "The backup target is not met."
        backup_target_evidence = battery_backup_evidence

    reference_evaluation = decision_evaluation or selected
    reference_plan = reference_evaluation.plan
    budget_gap = reference_plan.upfront_cost_pkr - config.budget_pkr
    if reference_evaluation.constraints.budget_limit_met:
        budget_status = ComponentStatus.PASS
        budget_meaning = "The evaluated plan is within the entered budget."
    elif budget_gap <= max(50_000.0, config.budget_pkr * 0.1):
        budget_status = ComponentStatus.CLOSE
        budget_meaning = "The evaluated plan is close to, but above, the budget."
    else:
        budget_status = ComponentStatus.FAIL
        budget_meaning = "The evaluated plan is above the entered budget."
    budget_evidence = (
        f"Plan cost: {_pkr(reference_plan.upfront_cost_pkr)}; budget: "
        f"{_pkr(config.budget_pkr)}."
    )

    confidence_status = {
        "High": ComponentStatus.HIGH,
        "Moderate": ComponentStatus.MEDIUM,
        "Low": ComponentStatus.LOW,
    }.get(confidence.overall.level, ComponentStatus.INSUFFICIENT_DATA)

    if bill_target is None or bill_target.target_met is None:
        bill_target_status = ComponentStatus.NOT_ENOUGH_INFORMATION
        bill_target_meaning = (
            "No desired post-solar bill target is active in the calculated inputs."
        )
        bill_target_evidence = (
            f"The evaluated plan's average post-solar bill is "
            f"{_pkr(reference_plan.first_year_bill_after_pkr / 12)} per month."
        )
        bill_target_action = "Enter a desired average or peak-month bill target."
    elif bill_target.target_met:
        bill_target_status = ComponentStatus.MET
        bill_target_meaning = "The primary plan meets the active bill target."
        bill_target_evidence = bill_target.shortfall_message
        bill_target_action = (
            "Keep the verified quotation and tariff assumptions within this result."
        )
    else:
        target_value = (
            bill_target.target_average_bill_pkr
            or bill_target.target_peak_bill_pkr
            or 0.0
        )
        actual_gap = max(
            bill_target.average_gap_pkr,
            bill_target.peak_gap_pkr,
        )
        bill_target_status = (
            ComponentStatus.NEARLY_MET
            if actual_gap <= max(1_000.0, target_value * 0.1)
            else ComponentStatus.NOT_MET
        )
        bill_target_meaning = (
            "The primary plan is close to the active bill target."
            if bill_target_status == ComponentStatus.NEARLY_MET
            else "The active bill target is not met."
        )
        bill_target_evidence = bill_target.shortfall_message
        bill_target_action = (
            "Increase the budget or revise the target using the quantified gap."
        )

    if quote_assessment is None:
        quote_status = ComponentStatus.NOT_PROVIDED
        quote_meaning = "No complete installer quotation has been checked."
        quote_evidence = (
            "The calculation uses screening prices, not a complete quote review."
        )
        quote_action = "Use quotation-check mode with itemised equipment, protections, and warranties."
    else:
        quote_status = quote_assessment.status
        quote_meaning = quote_assessment.summary
        comparison_parts: list[str] = []
        if quote_assessment.size_difference_percent is not None:
            comparison_parts.append(
                f"solar-size difference "
                f"{quote_assessment.size_difference_percent:+.1f}%"
            )
        if quote_assessment.price_difference_pkr is not None:
            comparison_parts.append(
                f"price difference {_pkr(quote_assessment.price_difference_pkr)}"
            )
        quote_evidence = (
            "Compared with the independent recommendation: "
            + ", ".join(comparison_parts)
            + "."
            if comparison_parts
            else "No feasible independent recommendation is available for comparison."
        )
        quote_action = quote_assessment.recommended_action

    return (
        _component(
            "solar_installation",
            "Solar installation",
            solar_status,
            solar_meaning,
            solar_evidence,
            (
                "Do not purchase a current proposal; revise the requirements first."
                if no_feasible_plan
                else "Obtain an itemised quotation and qualified-installer confirmation."
            ),
            "Verified load, tariff, and quotation evidence can change this verdict.",
        ),
        _component(
            "recommended_solar_size",
            "Recommended solar size",
            size_status,
            size_meaning,
            size_evidence,
            (
                "Revise the proposal to the recommended size before comparing prices."
                if decision_plan is not None
                else "Resolve the failed mandatory requirements before selecting a size."
            ),
            "Hourly load, seasonal use, and bill targets can change the size.",
        ),
        _component(
            "battery_financial",
            "Battery for financial savings",
            battery_financial_status,
            battery_financial_meaning,
            battery_financial_evidence,
            (
                "Use solar without a battery unless backup is important."
                if battery_financial_status == ComponentStatus.NO
                else "Compare an itemised battery price with the solar-only result."
            ),
            "Battery price, usable capacity, cycle life, tariffs, and hourly load can change this verdict.",
        ),
        _component(
            "battery_backup",
            "Battery for backup",
            battery_backup_status,
            battery_backup_meaning,
            battery_backup_evidence,
            (
                "Confirm critical running and surge loads with the installer."
                if backup_requested
                else "Enter a critical-load backup target if outage protection is needed."
            ),
            "Critical load, surge power, reserve, degradation, and recharge time can change this verdict.",
        ),
        _component(
            "bill_target",
            "Bill target",
            bill_target_status,
            bill_target_meaning,
            bill_target_evidence,
            bill_target_action,
            "A specific bill target and priority will turn this into a pass or gap result.",
        ),
        _component(
            "budget",
            "Budget",
            budget_status,
            budget_meaning,
            budget_evidence,
            (
                "Increase the budget or reduce a requirement."
                if budget_status == ComponentStatus.FAIL
                else "Keep the itemised quotation at or below the entered budget."
            ),
            "A verified quotation or a different equipment requirement can change the cost.",
        ),
        _component(
            "installer_quote",
            "Installer quotation",
            quote_status,
            quote_meaning,
            quote_evidence,
            quote_action,
            "An itemised quote can be assessed for price, completeness, and configuration fit.",
        ),
        _component(
            "backup_target",
            "Backup target",
            backup_target_status,
            backup_target_meaning,
            backup_target_evidence,
            (
                "Reduce critical load or price the required battery and inverter."
                if backup_requested
                else "Add a backup requirement only if outage protection is needed."
            ),
            "Load, outage duration, starting charge, reserve, and recharge assumptions can change the result.",
        ),
        _component(
            "confidence",
            "Confidence",
            confidence_status,
            f"Overall decision confidence is {confidence.overall.level.lower()}.",
            confidence.overall.reason,
            confidence.overall.improvement,
            "Better bill, tariff, quote, and interval-load evidence raises confidence.",
        ),
    )


def _status_for_compatibility(status: DecisionStatus) -> ComponentStatus:
    return ComponentStatus[status.name]


def _consumer_individual_verdicts(
    config: PlanConfig,
    consumer: OverallConsumerDecision,
    selected: CandidateEvaluation,
    recommendations: RecommendationBundle,
    confidence: ConfidenceResult,
) -> tuple[ComponentVerdict, ...]:
    solar = consumer.solar_decision
    battery = consumer.battery_financial_decision
    backup = consumer.backup_decision
    bill = consumer.bill_target_decision
    quote = consumer.quote_decision
    size_range = solar.recommended_range_kw
    primary_available = recommendations.combined_plan is not None
    assessed_size_kw = selected.plan.system_size_kw
    assessed_plan_label = (
        "Primary recommended plan"
        if primary_available
        else "Closest non-compliant alternative (diagnostic only)"
    )
    if size_range is not None:
        selected_size_status = (
            ComponentStatus.TOO_SMALL
            if assessed_size_kw < size_range[0]
            else ComponentStatus.TOO_LARGE
            if assessed_size_kw > size_range[1]
            else ComponentStatus.YES_WITH_CONDITIONS
        )
        size_meaning = (
            f"Provisional range: approximately {size_range[0]:g}–{size_range[1]:g} kW."
        )
        size_evidence = (
            f"{assessed_plan_label}: {assessed_size_kw:g} kW. " + solar.evidence[4]
        )
    else:
        selected_size_status = (
            ComponentStatus.SUITABLE
            if solar.recommended_size_kw is not None
            and abs(assessed_size_kw - solar.recommended_size_kw)
            <= max(0.5, solar.recommended_size_kw * 0.1)
            else ComponentStatus.UNCERTAIN
        )
        size_meaning = (
            f"Screening size: {solar.recommended_size_kw:g} kW."
            if solar.recommended_size_kw is not None
            else "A precise size is not justified by the current evidence."
        )
        size_evidence = f"{assessed_plan_label}: {assessed_size_kw:g} kW."

    selected_budget_gap = selected.plan.upfront_cost_pkr - config.budget_pkr
    selected_budget_status = (
        ComponentStatus.PASS
        if selected_budget_gap <= 0
        else ComponentStatus.CLOSE
        if selected_budget_gap <= max(50_000.0, config.budget_pkr * 0.1)
        else ComponentStatus.FAIL
    )
    backup_plan = recommendations.backup_compliant_plan
    backup_budget_gap = (
        backup_plan.upfront_cost_pkr - config.budget_pkr
        if backup_plan is not None
        else None
    )
    backup_budget_status = (
        ComponentStatus.NOT_APPLICABLE
        if config.backup_requirement_mode == RequirementMode.NOT_REQUIRED
        else ComponentStatus.PASS
        if backup_budget_gap is not None and backup_budget_gap <= 0
        else ComponentStatus.FAIL
    )
    confidence_status = {
        "High": ComponentStatus.HIGH,
        "Moderate": ComponentStatus.MEDIUM,
        "Low": ComponentStatus.LOW,
    }.get(solar.confidence, ComponentStatus.INSUFFICIENT_DATA)
    roof_limit_kw = (
        roof_capacity_limit_kw(
            config.roof_area_m2,
            config.usable_roof_percent,
        )
        if config.roof_requirement_mode != RequirementMode.NOT_REQUIRED
        else None
    )
    roof_status = (
        ComponentStatus.NOT_APPLICABLE
        if roof_limit_kw is None
        else ComponentStatus.PASS
        if assessed_size_kw <= roof_limit_kw + 1e-9
        else ComponentStatus.FAIL
    )

    components = (
        _component(
            "solar_installation",
            "Solar installation",
            _status_for_compatibility(solar.status),
            solar.explanation,
            " ".join(solar.evidence[:3]),
            solar.action,
            "This verdict uses the authoritative evaluation and its active constraints.",
        ),
        _component(
            "recommended_solar_size",
            "Solar size",
            selected_size_status,
            size_meaning,
            size_evidence,
            solar.action,
            "Verified quotations, load shape, and tariff data can narrow the range.",
        ),
        _component(
            "battery_financial",
            "Battery for financial savings",
            _status_for_compatibility(battery.status),
            battery.explanation,
            " ".join(battery.evidence[:4]),
            battery.action,
            "This verdict uses incremental battery cashflows, not combined-plan eligibility.",
        ),
        _component(
            "battery_backup",
            "Selected battery for backup",
            _status_for_compatibility(backup.status),
            backup.explanation,
            " ".join(backup.evidence[:3]) or backup.explanation,
            backup.action,
            "Energy, continuous power, surge, reserve, degradation, and recharge can change it.",
        ),
        _component(
            "bill_target",
            "Bill target",
            _status_for_compatibility(bill.status),
            (
                "The active bill target is met."
                if bill.status == DecisionStatus.YES
                else "The active bill target is not fully met."
                if bill.status != DecisionStatus.NOT_APPLICABLE
                else "No bill target is active."
            ),
            (
                f"Estimated monthly bill: {_pkr(bill.estimated_monthly_bill_pkr)}"
                + (
                    f"; target: {_pkr(bill.target_monthly_bill_pkr)}."
                    if bill.target_monthly_bill_pkr is not None
                    else "."
                )
            ),
            bill.action,
            "This verdict compares the post-solar bill with only the active bill target.",
        ),
        _component(
            "budget",
            "Primary plan budget"
            if primary_available
            else "Closest-alternative budget (diagnostic)",
            selected_budget_status,
            (
                f"The {assessed_plan_label.lower()} is within budget."
                if selected_budget_status == ComponentStatus.PASS
                else f"The {assessed_plan_label.lower()} is above budget."
            ),
            (
                f"Selected project: {_pkr(selected.plan.upfront_cost_pkr)}; "
                f"budget: {_pkr(config.budget_pkr)}."
            ),
            ("Adjust the budget or active requirements if this plan is unaffordable."),
            "This status does not claim that full backup is affordable.",
        ),
        _component(
            "roof_space",
            "Roof-space screening",
            roof_status,
            (
                "The assessed plan fits the entered usable-area allowance."
                if roof_status == ComponentStatus.PASS
                else "The assessed plan exceeds the entered usable-area allowance."
                if roof_status == ComponentStatus.FAIL
                else "Roof space was unknown or marked as not a constraint."
            ),
            (
                f"Entered roof screening limit: {roof_limit_kw:.1f} kW; "
                f"assessed plan: {assessed_size_kw:g} kW."
                if roof_limit_kw is not None
                else "No active roof-space limit was supplied."
            ),
            "Ask an installer to verify panel layout, shading, access, and structure.",
            "This is an area allowance only, not a roof survey or panel layout.",
        ),
        _component(
            "backup_budget",
            "Full-backup budget",
            backup_budget_status,
            (
                "The full backup target is within budget."
                if backup_budget_status == ComponentStatus.PASS
                else "The full backup target is outside the current budget."
                if backup_budget_status == ComponentStatus.FAIL
                else "No backup budget is applicable."
            ),
            (
                f"Backup-compliant project: {_pkr(backup_plan.upfront_cost_pkr)}; "
                f"gap: {_pkr(max(0.0, backup_budget_gap or 0.0))}."
                if backup_plan is not None
                else "No priced backup-compliant project was found."
            ),
            backup.action,
            "Backup affordability is separate from the primary plan's budget status.",
        ),
        _component(
            "installer_quote",
            "Installer quotation",
            _status_for_compatibility(quote.status),
            quote.headline,
            quote.explanation,
            quote.action,
            "Quotation quality does not overwrite whether solar itself is worthwhile.",
        ),
        _component(
            "backup_target",
            "Backup target",
            _status_for_compatibility(backup.status),
            backup.headline,
            backup.explanation,
            backup.action,
            "This verdict uses the selected battery and the active outage-load target.",
        ),
        _component(
            "combined_feasibility",
            "Combined solar + backup feasibility",
            (
                ComponentStatus.NO
                if recommendations.combined_plan is None
                else ComponentStatus.YES
            ),
            (
                "No single evaluated plan meets every mandatory requirement."
                if recommendations.combined_plan is None
                else "One evaluated plan meets every mandatory requirement."
            ),
            recommendations.no_solution_reason or "Combined candidate available.",
            (
                "Review the budget, backup duration, critical load, and phased-storage options."
                if recommendations.combined_plan is None
                else "Verify the combined configuration with an installer."
            ),
            "Mandatory combined feasibility is terminal for the primary recommendation.",
        ),
        _component(
            "confidence",
            "Confidence",
            confidence_status,
            f"Solar financial confidence is {solar.confidence.lower()}.",
            confidence.overall.reason,
            confidence.overall.improvement,
            "Better bill, tariff, quote, and interval-load evidence raises confidence.",
        ),
    )
    return components


def _recommended_action(
    config: PlanConfig,
    recommendations: RecommendationBundle,
    plan: PlanResult | None,
    confidence: ConfidenceResult,
    bill_target: BillTargetResult | None,
    quote_assessment: InstallerQuoteAssessment | None,
) -> str:
    if plan is None:
        if bill_target is not None and bill_target.target_met is False:
            if (
                bill_target.additional_budget_needed_pkr is not None
                and bill_target.additional_budget_needed_pkr > 0
            ):
                return (
                    "Increase the budget by approximately "
                    f"{_pkr(bill_target.additional_budget_needed_pkr)} or revise "
                    "the bill target; no current plan meets both."
                )
            if bill_target.best_achievable_average_within_budget_pkr is not None:
                return (
                    "Revise the bill target; the lowest estimated average bill "
                    f"within budget is "
                    f"{_pkr(bill_target.best_achievable_average_within_budget_pkr)} "
                    "per month."
                )
        if (
            config.backup_requirement_mode == RequirementMode.MANDATORY
            and config.budget_requirement_mode == RequirementMode.MANDATORY
            and recommendations.backup_compliant_plan is not None
        ):
            additional = max(
                0.0,
                recommendations.backup_compliant_plan.upfront_cost_pkr
                - config.budget_pkr,
            )
            if additional > 0:
                return (
                    "Reduce the backup requirement or increase the budget by "
                    f"approximately {_pkr(additional)}; no current plan meets both."
                )
        return (
            "Revise at least one mandatory requirement; no evaluated plan meets "
            "the current combination."
        )
    if (
        config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
        and quote_assessment is not None
        and quote_assessment.issues != (InstallerQuoteIssue.APPROPRIATE,)
    ):
        return quote_assessment.recommended_action
    battery_text = (
        f" with a {plan.battery_size_kwh:g} kWh battery"
        if plan.battery_size_kwh > 0
        else " without a battery"
    )
    condition = (
        " after verifying bills, tariff, and an itemised quotation"
        if confidence.overall.level == "Low"
        else " subject to an itemised quotation and professional confirmation"
    )
    return (
        f"Install approximately {plan.system_size_kw:g} kW solar{battery_text} "
        f"using about {plan.inverter_rating_kw:g} kW inverter output{condition}."
    )


def build_v3_decision(
    config: PlanConfig,
    recommendations: RecommendationBundle,
    selected: CandidateEvaluation,
    confidence: ConfidenceResult,
    candidate_evaluations: tuple[CandidateEvaluation, ...] = (),
    bill_target: BillTargetResult | None = None,
    quote_assessment: InstallerQuoteAssessment | None = None,
    sizing: SizingRecommendation | None = None,
    solar_only: PlanResult | None = None,
    with_battery: PlanResult | None = None,
    bill_reconciliation: BillReconciliationResult | None = None,
) -> DecisionResult:
    if sizing is None:
        raise ValueError("V3 decision construction requires sizing evidence.")
    consumer = build_overall_consumer_decision(
        config,
        recommendations,
        selected,
        confidence,
        sizing,
        solar_only,
        with_battery,
        candidate_evaluations,
        bill_target,
        quote_assessment,
        bill_reconciliation,
    )
    decision_plan = recommendations.combined_plan

    quote_rejecting_issues = {
        InstallerQuoteIssue.FINANCIALLY_WEAK,
        InstallerQuoteIssue.BACKUP_INADEQUATE,
    }
    quote_revision_issues = {
        InstallerQuoteIssue.OVERSIZED,
        InstallerQuoteIssue.UNDERSIZED,
        InstallerQuoteIssue.TOO_EXPENSIVE,
        InstallerQuoteIssue.INCOMPLETE,
        InstallerQuoteIssue.REQUIRES_MORE_INFORMATION,
    }
    if consumer.status == OverallDecisionStatus.NO_FEASIBLE_COMBINED_PLAN:
        overall = OverallVerdict.NO_FEASIBLE_PLAN
        code = "NO_FULLY_COMPLIANT_PLAN"
        headline = consumer.headline
    elif consumer.status == OverallDecisionStatus.YES_WITH_CONDITIONS:
        overall = OverallVerdict.YES_WITH_CONDITIONS
        code = (
            "NO_FULLY_COMPLIANT_PLAN"
            if decision_plan is None
            else "COMBINED_PLAN_FOUND_WITH_CONDITIONS"
        )
        headline = consumer.headline
    elif consumer.status == OverallDecisionStatus.MAYBE:
        overall = OverallVerdict.MAYBE
        code = "SENSITIVE_RESULT"
        headline = consumer.headline
    elif consumer.status == OverallDecisionStatus.NOT_ENOUGH_INFORMATION:
        overall = OverallVerdict.NOT_ENOUGH_INFORMATION
        code = "MORE_INFORMATION_REQUIRED"
        headline = consumer.headline
    elif consumer.status == OverallDecisionStatus.NO:
        overall = OverallVerdict.NO
        code = "INVESTMENT_NOT_RECOMMENDED"
        headline = consumer.headline
    elif quote_assessment is not None and any(
        issue in quote_rejecting_issues for issue in quote_assessment.issues
    ):
        overall = OverallVerdict.NO
        code = "INSTALLER_QUOTE_REJECTED"
        headline = "Do not accept the current installer quotation"
    elif quote_assessment is not None and any(
        issue in quote_revision_issues for issue in quote_assessment.issues
    ):
        overall = OverallVerdict.YES_WITH_CONDITIONS
        code = "INSTALLER_QUOTE_NEEDS_REVISION"
        headline = "Request revisions before accepting the installer quotation"
    elif (
        decision_plan is not None
        and decision_plan.cash_npv_pkr <= 0
        and config.primary_goal != PrimaryGoal.BACKUP
    ):
        overall = OverallVerdict.NO
        code = "FINANCIALLY_UNJUSTIFIED"
        headline = "The compliant plan is not financially justified"
    elif confidence.overall.level == "Low":
        overall = OverallVerdict.YES_WITH_CONDITIONS
        code = "COMBINED_PLAN_FOUND_WITH_CONDITIONS"
        headline = "Install solar after resolving the material evidence gaps"
    else:
        overall = OverallVerdict.YES
        code = "COMBINED_PLAN_FOUND"
        headline = "An evaluated plan meets the mandatory screening requirements"

    reasons = [
        consumer.solar_decision.explanation,
        consumer.backup_decision.explanation,
        (
            "No mandatory-compliant primary plan exists; the closest evaluated "
            "alternative is diagnostic only and is not recommended."
            if decision_plan is None
            else "One evaluated plan meets the active combined requirements."
        ),
    ]
    risks = list(consumer.conditions)
    reference_plan = consumer.recommended_plan
    if reference_plan is not None and reference_plan.grid_dependence_percent > 50:
        risks.append(
            f"The evaluated plan still buys "
            f"{reference_plan.grid_dependence_percent:.1f}% of annual load from the grid."
        )
    actions = [
        confidence.load_data.improvement,
        confidence.tariff.improvement,
        confidence.backup_model.improvement,
    ]
    while len(risks) < 3:
        risks.append(
            "The monthly model cannot verify hourly dispatch, outage timing, or installer design."
        )

    recommended_action = consumer.recommended_action
    individual_verdicts = _consumer_individual_verdicts(
        config,
        consumer,
        selected,
        recommendations,
        confidence,
    )
    primary_plan = consumer.recommended_plan
    return DecisionResult(
        overall_verdict=overall,
        decision_code=code,
        headline=headline,
        recommended_action=recommended_action,
        recommended_configuration=(
            (
                f"Provisional {consumer.solar_decision.recommended_range_kw[0]:g}–"
                f"{consumer.solar_decision.recommended_range_kw[1]:g} kW solar range; "
                f"selected {selected.plan.battery_size_kwh:g} kWh battery assessed separately"
            )
            if consumer.solar_decision.recommended_range_kw is not None
            else "No mandatory-compliant primary configuration is available"
            if primary_plan is None
            else (
                f"{primary_plan.system_size_kw:g} kW solar"
                + (
                    f" + {primary_plan.battery_size_kwh:g} kWh battery"
                    if primary_plan.battery_size_kwh > 0
                    else ", solar only"
                )
            )
        ),
        financial_summary=(
            "No mandatory-compliant financial recommendation is available."
            if primary_plan is None
            else (
                f"Provisional upfront estimate {_pkr(primary_plan.upfront_cost_pkr)}, "
                f"first-year net energy benefit "
                f"{_pkr(primary_plan.first_year_net_energy_benefit_pkr)}, "
                f"cash NPV {_pkr(primary_plan.cash_npv_pkr)}."
            )
        ),
        main_reasons=reasons[:3],
        main_risks=risks[:3],
        recommended_actions=actions,
        confidence_level=consumer.solar_decision.confidence,
        confidence_reasons=[
            dimension.reason
            for dimension in (
                confidence.load_data,
                confidence.solar_resource,
                confidence.tariff,
                confidence.equipment_cost,
                confidence.battery_model,
                confidence.backup_model,
            )
        ],
        individual_verdicts=individual_verdicts,
        recommended_plan=primary_plan,
        consumer_decision=consumer,
    )


def build_v3_risks(
    config: PlanConfig,
    selected: CandidateEvaluation,
    recommendations: RecommendationBundle,
    confidence: ConfidenceResult,
) -> tuple[RiskItem, ...]:
    plan = selected.plan
    backup = selected.backup
    combined_missing = recommendations.combined_plan is None
    backup_requested = config.backup_requirement_mode.value != "not_required"
    battery_selected = plan.battery_size_kwh > 0
    return (
        RiskItem(
            "Requirement conflict",
            "Conflict" if combined_missing else "Pass",
            (
                recommendations.no_solution_reason
                or "An evaluated candidate meets mandatory requirements"
            ),
            (
                "Mandatory checks cannot all be satisfied by one evaluated candidate."
                if combined_missing
                else "The combined candidate passed the configured mandatory checks."
            ),
            "A plan that fails one mandatory requirement is not a valid final recommendation.",
            "Review the conflicts and explicitly relax a requirement or obtain a new quotation.",
            "Combined recommendation",
            "; ".join(recommendations.conflict_messages) or "No current conflict.",
        ),
        RiskItem(
            "Load-data risk",
            confidence.load_data.level,
            config.load_data_source,
            confidence.load_data.reason,
            "Load shape affects solar size, grid purchases, battery dispatch, and backup recharge.",
            confidence.load_data.improvement,
            "Sizing and bill estimate",
            "Twelve bills replace synthetic seasonal scaling.",
        ),
        RiskItem(
            "Solar-resource risk",
            confidence.solar_resource.level,
            f"{plan.raw_pvout_kwh_per_kw_year:,.0f} kWh/kW/year raw PVOUT",
            confidence.solar_resource.reason,
            "Site shading and orientation can materially lower delivered generation.",
            confidence.solar_resource.improvement,
            "Generation and NPV",
            f"{plan.total_system_loss_percent:.1f}% screening losses are currently applied.",
        ),
        RiskItem(
            "Tariff risk",
            confidence.tariff.level,
            config.tariff_source_label,
            confidence.tariff.reason,
            "Import and export rules directly change the bill and NPV.",
            confidence.tariff.improvement,
            "Bill offset and NPV",
            "Recalculation uses the entered bill structure immediately.",
        ),
        RiskItem(
            "Cost-data risk",
            confidence.equipment_cost.level,
            f"Upfront cost {_pkr(plan.upfront_cost_pkr)}",
            confidence.equipment_cost.reason,
            "Scaled reference costs are not a substitute for an itemised quotation.",
            confidence.equipment_cost.improvement,
            "NPV and payback",
            "An exact quotation replaces scaled candidate prices.",
        ),
        RiskItem(
            "Grid-import exposure",
            "High" if plan.grid_dependence_percent > 50 else "Moderate",
            f"{plan.grid_dependence_percent:.1f}% of annual load remains grid supplied",
            "Low export share does not mean low grid dependence.",
            "The user continues paying for remaining grid imports.",
            "Shift load to solar hours or evaluate more supported solar capacity.",
            "Bill after solar",
            f"{plan.first_year_grid_import_kwh:,.0f} kWh/year remains imported.",
        ),
        RiskItem(
            "Export-settlement exposure",
            "Material" if plan.export_share_percent > 20 else "Limited",
            f"{plan.export_share_percent:.1f}% of generation exported",
            "Export credit is limited by the configured settlement rule.",
            "Rule or rate changes affect bill offset and investment value.",
            "Confirm the utility agreement and compare a lower export-rate case.",
            "Export credit",
            f"{_pkr(plan.billing.export_credit_pkr if plan.billing else 0)} in year one.",
        ),
        RiskItem(
            "Battery-dispatch uncertainty",
            confidence.battery_model.level if battery_selected else "Not applicable",
            config.dispatch_mode.value,
            (
                confidence.battery_model.reason
                if battery_selected
                else "The selected configuration has no battery dispatch."
            ),
            "Financial cycling and emergency reserve must use the same capacity policy.",
            (
                confidence.battery_model.improvement
                if battery_selected
                else "Choose a battery purpose before evaluating dispatch."
            ),
            "Battery NPV and backup duration",
            (
                f"{config.battery_reserve_percent:g}% is withheld from ordinary dispatch."
                if battery_selected
                else "No battery energy is shifted."
            ),
        ),
        RiskItem(
            "Backup shortfall",
            (
                "Not requested"
                if not backup_requested
                else "Fail"
                if not backup.battery_energy_sufficient
                else "Pass"
            ),
            f"{backup.estimated_backup_hours:.1f} h vs {config.backup_hours_required:g} h",
            (
                backup.verdict
                if backup_requested
                else "No backup requirement is active in the current plan."
            ),
            "Energy shortfall becomes unserved critical load during an outage.",
            (
                "Reduce critical load or price the displayed minimum practical battery range."
                if backup_requested
                else "Use the critical-load builder if outage backup is needed."
            ),
            "Backup compliance",
            (
                f"{backup.outage_unserved_energy_kwh:.1f} kWh outage energy shortfall."
                if backup_requested
                else "No backup claim is made."
            ),
        ),
        RiskItem(
            "Inverter-power shortfall",
            (
                "Pass"
                if backup.inverter_power_sufficient and backup.inverter_surge_sufficient
                else "Fail"
            ),
            f"{plan.inverter_rating_kw:g} kW continuous / {plan.inverter_surge_rating_kw:g} kW surge",
            "Both continuous and surge output are checked against critical appliances.",
            "An energy-adequate battery still cannot start or run unsupported loads.",
            "Confirm appliance surge data and inverter data-sheet ratings.",
            "Backup power",
            f"Minimums: {backup.minimum_inverter_kw:.1f} kW continuous and {backup.minimum_inverter_surge_kw:.1f} kW surge.",
        ),
        RiskItem(
            "Recharge shortfall",
            (
                "Not requested"
                if not backup_requested
                else "Pass"
                if backup.approximate_daily_recharge_met
                else "Fail"
            ),
            (
                f"{backup.estimated_recharge_days:.1f} screening days"
                if backup.estimated_recharge_days is not None
                else "No recharge estimate"
            ),
            (
                "Full-charge duration alone does not establish repeat-outage capability."
                if backup_requested
                else "Recharge adequacy is not evaluated as a requirement."
            ),
            "Daytime load and weak-season solar compete with battery recharge.",
            "Increase supported solar surplus, reduce outage energy, or allow more recharge time.",
            "Consecutive-outage capability",
            backup.consecutive_outage_capability,
        ),
        RiskItem(
            "Financing risk",
            config.financing.purchase_mode.value,
            f"Monthly instalment {_pkr(plan.financing.monthly_instalment_pkr)}",
            "Debt payments are separate from the utility bill.",
            "A positive cash NPV can still have negative monthly cash impact.",
            "Compare the instalment with first-year net monthly energy benefit.",
            "Financed NPV",
            _pkr(plan.financing.financed_npv_pkr),
        ),
        RiskItem(
            "Replacement risk",
            "Modelled assumption",
            f"Selected battery replacement year {config.replacements.battery_replacement_year}",
            "Warranty end is recorded separately and is not treated as automatic failure.",
            "Replacement timing changes NPV and lifecycle storage cost.",
            "Use the manufacturer cycle/calendar-life evidence to select a financial replacement year.",
            "Lifecycle cashflow",
            f"Warranty: {config.replacements.battery_warranty_years} years; technical life assumption: {config.battery_technical_life_years} years.",
        ),
    )
