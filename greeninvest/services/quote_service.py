from __future__ import annotations

from greeninvest.core.inverter_sizing import MAX_AUTOMATIC_DC_AC_RATIO, dc_ac_ratio
from greeninvest.core.models import (
    CandidateEvaluation,
    ComponentStatus,
    DecisionMode,
    InstallerQuoteAssessment,
    InstallerQuoteIssue,
    PlanConfig,
    PlanResult,
    QuoteCheckResult,
    QuoteInput,
    RecommendationBundle,
    RequirementMode,
    SystemArchitecture,
)

REQUIRED_QUOTE_COMPONENTS = (
    "Mounting structure",
    "DC wiring",
    "AC wiring",
    "DC protection",
    "AC protection",
    "Earthing",
    "Installation labour",
    "Taxes",
    "Commissioning",
    "After-sales service",
)


def check_quote(quote: QuoteInput) -> QuoteCheckResult:
    quoted_capacity = quote.panel_wattage * quote.panel_quantity / 1000
    capacity_difference = (
        (quoted_capacity - quote.system_size_kw) / quote.system_size_kw * 100
        if quote.system_size_kw > 0
        else 0
    )
    solar_only_cost = max(
        0.0,
        quote.total_quote_pkr - quote.battery_cost_pkr - quote.inverter_cost_pkr,
    )
    cost_per_watt = (
        solar_only_cost / (quote.system_size_kw * 1000)
        if quote.system_size_kw > 0
        else 0
    )
    missing = tuple(
        component
        for component in REQUIRED_QUOTE_COMPONENTS
        if component not in quote.included_components
    )
    battery_usable = quote.battery_size_kwh * 0.8
    battery_unit_cost = (
        quote.battery_cost_pkr / battery_usable
        if battery_usable > 0 and quote.battery_cost_pkr > 0
        else None
    )
    completion = 1 - len(missing) / len(REQUIRED_QUOTE_COMPONENTS)
    if completion >= 0.9:
        completeness = "Quote appears substantially itemised"
    elif completion >= 0.6:
        completeness = "Quote needs missing components clarified"
    else:
        completeness = "Quote is incomplete for comparison"
    warnings = []
    if abs(capacity_difference) > 5:
        warnings.append(
            "Panel quantity and wattage do not reconcile with the stated DC system size."
        )
    if quote.pv_inverter_rating_kw <= 0:
        warnings.append("PV inverter rating is missing.")
    elif (
        ratio := dc_ac_ratio(quote.system_size_kw, quote.pv_inverter_rating_kw)
    ) is not None and ratio > MAX_AUTOMATIC_DC_AC_RATIO + 1e-9:
        warnings.append(
            f"The quoted {quote.pv_inverter_rating_kw:g} kW PV inverter is small "
            f"relative to the {quote.system_size_kw:g} kW DC array ({ratio:.2f} DC/AC). "
            "This exceeds GreenInvest's automatic capacity-screening policy, not "
            "a universal manufacturer limit. Verify permitted PV power, string "
            "voltage/current and clipping with the exact datasheet and site model."
        )
    if quote.system_architecture == SystemArchitecture.UNKNOWN:
        warnings.append(
            "Inverter architecture is not specified, so compatibility and battery "
            "power routing cannot be assessed."
        )
    if quote.battery_size_kwh > 0 and quote.battery_inverter_continuous_kw <= 0:
        warnings.append("Battery inverter continuous rating is missing.")
    if not quote.panel_brand.strip():
        warnings.append(
            "Panel brand/model is not stated; cost and capacity screening continues, "
            "but product compatibility and quality are not verified."
        )
    if not quote.inverter_brand.strip():
        warnings.append(
            "Inverter brand/model is not stated; cost and capacity screening "
            "continues, but product compatibility and quality are not verified."
        )
    if quote.battery_size_kwh > 0 and not quote.battery_chemistry.strip():
        warnings.append("Battery chemistry is not stated.")
    if quote.panel_warranty_years < 10:
        warnings.append("Panel warranty is unusually short and should be verified.")
    if quote.workmanship_warranty_years <= 0:
        warnings.append("No workmanship warranty is stated.")
    if not quote.after_sales_note.strip():
        warnings.append("After-sales contact or service commitment is not stated.")
    if not warnings:
        warnings.append(
            "No arithmetic or completeness warning was found; equipment quality is not ranked."
        )
    return QuoteCheckResult(
        quoted_dc_capacity_kw=quoted_capacity,
        capacity_difference_percent=capacity_difference,
        cost_per_watt_pkr=cost_per_watt,
        battery_cost_per_usable_kwh_pkr=battery_unit_cost,
        missing_components=missing,
        completeness_label=completeness,
        warnings=tuple(warnings),
    )


def quote_input_from_config(config: PlanConfig) -> QuoteInput:
    return QuoteInput(
        total_quote_pkr=(
            config.solar_quote_pkr
            + (config.battery_total_cost_pkr if config.battery_required else 0.0)
            + config.inverter_quote_pkr
            + config.quote_structures_pkr
            + config.quote_installation_pkr
            + config.quote_protections_pkr
            + config.quote_monitoring_pkr
            + config.quote_taxes_pkr
            + config.quote_warranty_pkr
            + config.quote_other_charges_pkr
        ),
        system_size_kw=config.selected_system_size_kw,
        panel_wattage=config.quote_panel_wattage,
        panel_quantity=config.quote_panel_quantity,
        inverter_rating_kw=config.inverter_rating_kw,
        battery_size_kwh=(config.battery_size_kwh if config.battery_required else 0.0),
        battery_cost_pkr=(
            config.battery_total_cost_pkr if config.battery_required else 0.0
        ),
        included_components=config.quote_included_components,
        panel_warranty_years=config.quote_panel_warranty_years,
        inverter_warranty_years=config.quote_inverter_warranty_years,
        workmanship_warranty_years=config.quote_workmanship_warranty_years,
        panel_brand=config.quote_panel_brand,
        inverter_brand=config.quote_inverter_brand,
        battery_brand=config.quote_battery_brand,
        battery_chemistry=config.quote_battery_chemistry,
        after_sales_note=config.quote_after_sales_note,
        inverter_cost_pkr=config.inverter_quote_pkr,
        expected_generation_kwh=config.quote_expected_generation_kwh,
        structures_pkr=config.quote_structures_pkr,
        installation_pkr=config.quote_installation_pkr,
        protections_pkr=config.quote_protections_pkr,
        monitoring_pkr=config.quote_monitoring_pkr,
        taxes_pkr=config.quote_taxes_pkr,
        warranty_pkr=config.quote_warranty_pkr,
        other_charges_pkr=config.quote_other_charges_pkr,
        pv_inverter_rating_kw=config.pv_inverter_rating_kw,
        battery_inverter_continuous_kw=config.battery_inverter_continuous_kw,
        battery_inverter_surge_kw=config.battery_inverter_surge_kw,
        system_architecture=config.system_architecture,
    )


def assess_installer_quote(
    config: PlanConfig,
    recommendations: RecommendationBundle,
    quoted: CandidateEvaluation,
    *,
    recommended_plan: PlanResult | None = None,
) -> InstallerQuoteAssessment | None:
    if config.decision_mode != DecisionMode.CHECK_INSTALLER_QUOTE:
        return None

    quote = quote_input_from_config(config)
    arithmetic = check_quote(quote)
    recommended = (
        recommended_plan
        or recommendations.combined_plan
        or recommendations.financial_plan
    )
    issues: list[InstallerQuoteIssue] = []

    size_difference = None
    price_difference = None
    expected_generation_difference = None
    if recommended is None:
        issues.append(InstallerQuoteIssue.REQUIRES_MORE_INFORMATION)
    else:
        size_difference = (
            (quote.system_size_kw - recommended.system_size_kw)
            / recommended.system_size_kw
            * 100
            if recommended.system_size_kw > 0
            else None
        )
        if size_difference is not None and size_difference > 10:
            issues.append(InstallerQuoteIssue.OVERSIZED)
        elif size_difference is not None and size_difference < -10:
            issues.append(InstallerQuoteIssue.UNDERSIZED)

        price_difference = quote.total_quote_pkr - recommended.upfront_cost_pkr
        if price_difference > max(100_000.0, recommended.upfront_cost_pkr * 0.15):
            issues.append(InstallerQuoteIssue.TOO_EXPENSIVE)

        if quote.expected_generation_kwh > 0:
            expected_generation_difference = (
                (quote.expected_generation_kwh - recommended.first_year_generation_kwh)
                / recommended.first_year_generation_kwh
                * 100
                if recommended.first_year_generation_kwh > 0
                else None
            )
            if (
                expected_generation_difference is not None
                and abs(expected_generation_difference) > 20
            ):
                issues.append(InstallerQuoteIssue.REQUIRES_MORE_INFORMATION)

    if arithmetic.missing_components:
        issues.append(InstallerQuoteIssue.INCOMPLETE)
    if quoted.plan.cash_npv_pkr <= 0:
        issues.append(InstallerQuoteIssue.FINANCIALLY_WEAK)
    if config.backup_requirement_mode != RequirementMode.NOT_REQUIRED and not (
        quoted.constraints.backup_hours_met
        and quoted.constraints.battery_energy_met
        and quoted.constraints.inverter_continuous_power_met
        and quoted.constraints.inverter_surge_power_met
        and quoted.constraints.battery_discharge_power_met
        and quoted.constraints.approximate_daily_recharge_met
    ):
        issues.append(InstallerQuoteIssue.BACKUP_INADEQUATE)

    issues = list(dict.fromkeys(issues))
    if not issues:
        issues.append(InstallerQuoteIssue.APPROPRIATE)

    if InstallerQuoteIssue.INCOMPLETE in issues:
        status = ComponentStatus.INCOMPLETE
    elif InstallerQuoteIssue.TOO_EXPENSIVE in issues:
        status = ComponentStatus.HIGH
    elif issues == [InstallerQuoteIssue.APPROPRIATE]:
        status = ComponentStatus.GOOD
    else:
        status = ComponentStatus.MAYBE

    if InstallerQuoteIssue.BACKUP_INADEQUATE in issues:
        action = (
            "Do not purchase the current proposal as backup-ready; request the "
            "recommended battery and inverter ratings."
        )
    elif InstallerQuoteIssue.FINANCIALLY_WEAK in issues:
        action = (
            "Do not purchase the current proposal without a materially revised "
            "price or configuration."
        )
    elif InstallerQuoteIssue.TOO_EXPENSIVE in issues:
        action = (
            "Above the current screening estimate; compare equipment, installation "
            "scope, protections, taxes, and warranties before concluding that it "
            "is expensive."
        )
    elif InstallerQuoteIssue.INCOMPLETE in issues:
        action = (
            "Request the missing equipment, protection, warranty, and "
            "after-sales details before deciding."
        )
    else:
        action = "Proceed to qualified-installer confirmation and contract review."

    issue_labels = {
        InstallerQuoteIssue.TOO_EXPENSIVE: "above the current screening estimate",
    }
    issue_text = ", ".join(issue_labels.get(issue, issue.value) for issue in issues)
    return InstallerQuoteAssessment(
        arithmetic=arithmetic,
        issues=tuple(issues),
        quote_total_pkr=quote.total_quote_pkr,
        recommended_total_pkr=(
            recommended.upfront_cost_pkr if recommended is not None else None
        ),
        quoted_solar_size_kw=quote.system_size_kw,
        recommended_solar_size_kw=(
            recommended.system_size_kw if recommended is not None else None
        ),
        quoted_battery_size_kwh=quote.battery_size_kwh,
        recommended_battery_size_kwh=(
            recommended.battery_size_kwh if recommended is not None else None
        ),
        quoted_inverter_size_kw=quote.inverter_rating_kw,
        recommended_inverter_size_kw=(
            recommended.inverter_rating_kw if recommended is not None else None
        ),
        size_difference_percent=size_difference,
        price_difference_pkr=price_difference,
        expected_generation_difference_percent=expected_generation_difference,
        status=status,
        summary=f"The installer quotation is assessed as: {issue_text}.",
        recommended_action=action,
        quoted_pv_inverter_size_kw=quote.pv_inverter_rating_kw,
        quoted_battery_inverter_size_kw=quote.battery_inverter_continuous_kw,
        quoted_architecture=quote.system_architecture,
    )
