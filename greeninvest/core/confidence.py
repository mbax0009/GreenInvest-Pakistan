from __future__ import annotations

from greeninvest.core.models import (
    ConfidenceDimension,
    ConfidenceResult,
    PlanConfig,
    PriceSource,
)

_LEVEL_SCORE = {"Low": 0, "Moderate": 1, "High": 2}


def _dimension(
    name: str,
    level: str,
    reason: str,
    improvement: str,
) -> ConfidenceDimension:
    return ConfidenceDimension(name, level, reason, improvement)


def assess_confidence(
    config: PlanConfig,
    *,
    solar_resource_confidence: str,
    catalogue_supported: bool,
    price_source: PriceSource | None = None,
    price_confidence: str | None = None,
) -> ConfidenceResult:
    load = (
        _dimension(
            "Load-data confidence",
            "Moderate",
            "Twelve monthly consumption values are included, but no interval load is available.",
            "Upload interval data or validate daytime and evening demand with an energy audit.",
        )
        if config.load_data_source != "Average monthly estimate"
        else _dimension(
            "Load-data confidence",
            "Low",
            "Seasonality is inferred from one average month.",
            "Provide twelve complete monthly bills.",
        )
    )
    solar_level = "Moderate" if solar_resource_confidence.upper() == "A" else "Low"
    solar = _dimension(
        "Annual solar-yield confidence",
        solar_level,
        (
            "The city value is a direct reference-site value."
            if solar_level == "Moderate"
            else "The city value is a regional map-based screening estimate."
        ),
        "Confirm site-specific solar resource with a qualified installer.",
    )
    tariff = _dimension(
        "Tariff confidence",
        "Moderate",
        (
            "User-entered rates are used, but the complete bill structure is not verified."
            if config.tariff_manual_override
            else "The GreenInvest 2026 reference schedule is applied to the selected consumer category."
        ),
        "Compare the category, rates, fixed charges, taxes, demand charges, and export settlement rule with a recent bill.",
    )
    if price_source == PriceSource.USER_QUOTATION:
        equipment = _dimension(
            "Equipment-cost confidence",
            "Moderate",
            "An exact user-provided quotation is used, but it has not been "
            "independently verified or reconciled to an itemised scope.",
            "Confirm an itemised quotation, equipment models, taxes, installation, "
            "integration, warranties, and inverter scope.",
        )
    elif price_source == PriceSource.REFERENCE_CATALOGUE:
        catalogue_level = {
            "high": "High",
            "medium": "Moderate",
            "moderate": "Moderate",
            "low": "Low",
        }.get((price_confidence or "").casefold(), "Low")
        equipment = _dimension(
            "Equipment-cost confidence",
            catalogue_level,
            "The exact equipment size uses the confidence attached to its active catalogue record.",
            "Confirm the exact itemised installer quotation before purchase.",
        )
    elif price_source == PriceSource.INTERPOLATED_CATALOGUE:
        catalogue_level = {
            "high": "High",
            "medium": "Moderate",
            "moderate": "Moderate",
            "low": "Low",
        }.get((price_confidence or "").casefold(), "Low")
        equipment = _dimension(
            "Equipment-cost confidence",
            catalogue_level,
            "The exact capacity is priced by interpolation or transparent curve "
            "extrapolation from editable market anchors.",
            "Confirm the final itemised installer quotation and equipment models.",
        )
    elif price_source == PriceSource.RANGE_CATALOGUE:
        equipment = _dimension(
            "Equipment-cost confidence",
            "Low",
            "The option is provisionally priced from a dated low-confidence "
            "range in the active default-cost catalogue.",
            "Replace every provisional range with an itemised quotation for "
            "the exact configuration.",
        )
    elif price_source == PriceSource.UNPRICED:
        equipment = _dimension(
            "Equipment-cost confidence",
            "Low",
            "The configuration has no supported total price and cannot be ranked "
            "as a financial recommendation.",
            "Provide a complete itemised quotation or explicit commercial pricing assumptions.",
        )
    else:
        equipment = _dimension(
            "Equipment-cost confidence",
            "Low",
            (
                "The size is inside the low-confidence reference catalogue."
                if catalogue_supported
                else "The price is interpolated or outside direct catalogue evidence."
            )
            + (
                f" The price-confidence label is {price_confidence}."
                if price_confidence
                else ""
            ),
            "Provide an itemised installer quotation for the exact solar, battery, "
            "and inverter configuration.",
        )
    battery = (
        _dimension(
            "Battery-model confidence",
            "Low",
            "Monthly dispatch cannot resolve hourly state of charge, temperature, or actual cycle ageing.",
            "Provide interval load, battery data-sheet limits, chemistry, cycle life, and temperature conditions.",
        )
        if config.battery_required
        else _dimension(
            "Battery-model confidence",
            "N/A",
            "The authoritative plan contains no battery, so battery dispatch is not applicable.",
            "No battery evidence is required unless storage is added.",
        )
    )
    backup = (
        _dimension(
            "Backup-model confidence",
            "Low",
            "Backup is a static screening calculation and does not simulate outage timing.",
            "Confirm appliance running and surge loads and validate the design with the installer.",
        )
        if config.backup_requirement_mode.value != "not_required"
        else _dimension(
            "Backup-model confidence",
            "N/A",
            "No outage-backup requirement is active for the authoritative plan.",
            "Set a backup target only if outage support is required.",
        )
    )
    monthly_level = {
        "high": "High",
        "medium": "Moderate",
        "moderate": "Moderate",
        "low": "Low",
    }.get(config.city_monthly_profile_confidence.casefold(), "Low")
    monthly_profile = _dimension(
        "Monthly solar-profile confidence",
        monthly_level,
        "The explicit confidence supplied with the selected city's monthly profile is used.",
        "Replace the screening profile with measured or authoritative monthly PVOUT.",
    )
    if config.battery_required:
        dispatch = _dimension(
            "Dispatch confidence",
            "Low",
            "Monthly battery dispatch cannot resolve hourly state of charge, "
            "temperature, or control behaviour.",
            "Provide interval generation and load data and validate battery controls.",
        )
    elif (
        config.load_data_source == "Detailed appliance inventory"
        and monthly_level in {"Moderate", "High"}
    ):
        dispatch = _dimension(
            "Dispatch confidence",
            "Moderate",
            "Solar-only monthly dispatch uses a detailed appliance profile and an "
            "explicit monthly solar profile, but not interval metering.",
            "Use interval data to validate intraday self-consumption.",
        )
    else:
        dispatch = _dimension(
            "Dispatch confidence",
            "Low",
            "Monthly dispatch is limited by estimated load timing and solar-profile inputs.",
            "Provide interval generation and load data.",
        )

    financial_level = "Moderate" if equipment.level in {"Moderate", "High"} else "Low"
    financial_assumptions = _dimension(
        "Financial-assumption confidence",
        financial_level,
        (
            "User-entered tariffs and supported equipment pricing are used, while "
            "lifecycle escalation and maintenance remain screening assumptions."
            if financial_level == "Moderate"
            else "Escalation, maintenance, replacement, financing, and discount-rate "
            "assumptions remain provisional screening inputs."
        ),
        "Confirm lending terms, lifecycle costs, escalation, and the decision discount rate.",
    )
    dimensions = (
        load,
        solar,
        monthly_profile,
        tariff,
        equipment,
        battery,
        backup,
        dispatch,
        financial_assumptions,
    )
    material_dimensions = [item for item in dimensions if item.level != "N/A"]
    average_score = sum(_LEVEL_SCORE[item.level] for item in material_dimensions) / max(
        1, len(material_dimensions)
    )
    applicable_levels = {item.level for item in material_dimensions}
    if price_source == PriceSource.UNPRICED:
        overall_level = "Low"
    elif average_score >= 1.5 and "Low" not in applicable_levels:
        # A high overall rating requires consistently strong evidence. A low
        # load, tariff, dispatch, or financial dimension caps the screening
        # result at Moderate even when several other dimensions are High.
        overall_level = "High"
    elif average_score >= 0.75:
        overall_level = "Moderate"
    else:
        overall_level = "Low"
    overall = _dimension(
        "Overall decision confidence",
        overall_level,
        "The overall level reflects the combined strength of applicable evidence; "
        "non-applicable battery or backup dimensions do not reduce it.",
        "Resolve the low-confidence items before making a purchase decision.",
    )
    return ConfidenceResult(
        load_data=load,
        solar_resource=solar,
        tariff=tariff,
        equipment_cost=equipment,
        battery_model=battery,
        backup_model=backup,
        overall=overall,
        monthly_solar_profile=monthly_profile,
        dispatch=dispatch,
        financial_assumptions=financial_assumptions,
    )
