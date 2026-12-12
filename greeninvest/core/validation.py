from __future__ import annotations

import math

from greeninvest.config.system_limits import (
    MAX_LARGE_BATTERY_KWH,
    MAX_LARGE_INVERTER_KW,
    MAX_LARGE_SOLAR_KW,
)
from greeninvest.core.models import (
    BatteryPurpose,
    BillTargetMode,
    BillTargetRequirementMode,
    DecisionMode,
    PlanConfig,
    RequirementMode,
    SystemArchitecture,
    ValidationMessage,
)


def _message(
    code: str, level: str, field: str, message: str, response: str
) -> ValidationMessage:
    return ValidationMessage(code, level, field, message, response)


def validate_plan_config(config: PlanConfig) -> tuple[ValidationMessage, ...]:
    messages: list[ValidationMessage] = []
    from greeninvest.services.market_pricing_service import validate_market_selection

    try:
        validate_market_selection(config)
    except (ValueError, TypeError) as error:
        messages.append(
            _message(
                "pricing.selection",
                "error",
                "equipment_pricing_mode",
                str(error),
                "Review equipment prices.",
            )
        )
    for field in (
        "additional_charge_pkr_kwh",
        "monthly_surcharge_pkr",
        "tax_percent",
        "minimum_monthly_bill_pkr",
    ):
        value = getattr(config, field)
        if (
            not math.isfinite(value)
            or value < 0
            or (field == "tax_percent" and value > 100)
        ):
            messages.append(
                _message(
                    "billing.adjustment",
                    "error",
                    field,
                    "Bill adjustments must be finite and non-negative; tax cannot exceed 100%.",
                    "Copy applicable charges from your bill; do not include arrears.",
                )
            )

    if len(config.monthly_consumption_kwh) != 12:
        messages.append(
            _message(
                "consumption.month_count",
                "error",
                "monthly_consumption_kwh",
                "Exactly twelve monthly consumption values are required.",
                "Provide January through December consumption.",
            )
        )
    if any(value < 0 for value in config.monthly_consumption_kwh):
        messages.append(
            _message(
                "consumption.non_positive",
                "error",
                "monthly_consumption_kwh",
                "Monthly electricity consumption cannot be negative.",
                "Use zero or a positive kWh value for every month.",
            )
        )
    if sum(config.monthly_consumption_kwh) <= 0:
        messages.append(
            _message(
                "consumption.zero_annual",
                "error",
                "monthly_consumption_kwh",
                "Annual electricity consumption must be above zero.",
                "Enter consumption for at least one month.",
            )
        )
    if config.selected_system_size_kw <= 0:
        messages.append(
            _message(
                "solar.size",
                "error",
                "selected_system_size_kw",
                "Solar size must be greater than zero.",
                "Choose a positive proposed size or use automatic sizing.",
            )
        )
    elif config.selected_system_size_kw > MAX_LARGE_SOLAR_KW:
        messages.append(
            _message(
                "solar.screening_ceiling",
                "error",
                "selected_system_size_kw",
                f"GreenInvest currently screens solar systems up to {MAX_LARGE_SOLAR_KW:,.0f} kW.",
                "Use a proposed size at or below 4 MW; larger projects need a project-specific engineering and procurement model.",
            )
        )
    if not math.isfinite(config.roof_area_m2) or config.roof_area_m2 < 0:
        messages.append(
            _message(
                "roof.area",
                "error",
                "roof_area_m2",
                "Total roof area cannot be negative.",
                "Enter zero when roof area is unknown, or a positive area in square metres.",
            )
        )
    if not math.isfinite(config.usable_roof_percent) or not (
        0 <= config.usable_roof_percent <= 100
    ):
        messages.append(
            _message(
                "roof.usable_share",
                "error",
                "usable_roof_percent",
                "Usable roof share must be between 0% and 100%.",
                "Enter the estimated share that remains after access, shade, and obstructions.",
            )
        )
    if config.roof_requirement_mode != RequirementMode.NOT_REQUIRED and (
        config.roof_area_m2 <= 0 or config.usable_roof_percent <= 0
    ):
        messages.append(
            _message(
                "roof.missing_limit",
                "error",
                "roof_requirement_mode",
                "A roof-space preference or mandatory limit needs a usable roof area.",
                "Enter the total area and usable share, or mark roof space as unknown.",
            )
        )
    quote_mode = config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
    if quote_mode and config.solar_quote_pkr <= 0:
        messages.append(
            _message(
                "solar.quote",
                "error",
                "solar_quote_pkr",
                "The installer quotation must be above zero.",
                "Enter the complete quoted solar price.",
            )
        )
    if config.import_tariff_pkr_kwh < 0 or config.export_rate_pkr_kwh < 0:
        messages.append(
            _message(
                "tariff.negative",
                "error",
                "tariff",
                "Import and export electricity rates cannot be negative.",
                "Correct the tariff inputs.",
            )
        )
    if config.export_rate_pkr_kwh > config.import_tariff_pkr_kwh:
        messages.append(
            _message(
                "tariff.export_above_import",
                "warning",
                "export_rate_pkr_kwh",
                "The export credit is above the import tariff.",
                "Confirm the export rule; this assumption can materially overstate returns.",
            )
        )
    if config.connection_load_kw < 0:
        messages.append(
            _message(
                "tariff.connection_load",
                "error",
                "connection_load_kw",
                "Connected load cannot be negative.",
                "Enter the sanctioned or connected load shown on the bill.",
            )
        )
    if config.residential_connection_phase not in {"Single-phase", "Three-phase"}:
        messages.append(
            _message(
                "tariff.connection_phase",
                "error",
                "residential_connection_phase",
                "Residential connection phase must be single-phase or three-phase.",
                "Select the connection phase shown on the bill.",
            )
        )
    if config.battery_size_kwh < 0:
        messages.append(
            _message(
                "battery.size",
                "error",
                "battery_size_kwh",
                "Battery size cannot be negative.",
                "Enter zero or a positive battery capacity.",
            )
        )
    elif config.battery_size_kwh > MAX_LARGE_BATTERY_KWH:
        messages.append(
            _message(
                "battery.screening_ceiling",
                "error",
                "battery_size_kwh",
                f"GreenInvest currently screens storage up to {MAX_LARGE_BATTERY_KWH / 1_000:,.0f} MWh.",
                "Use a proposed capacity at or below the published screening limit.",
            )
        )
    if config.battery_purpose == BatteryPurpose.NONE and config.battery_required:
        messages.append(
            _message(
                "battery.purpose_mismatch",
                "error",
                "battery_purpose",
                "Battery purpose is No battery, but a battery is enabled.",
                "Choose a battery purpose or disable the battery.",
            )
        )
    if (
        config.backup_requirement_mode == RequirementMode.MANDATORY
        and not config.battery_required
        and quote_mode
    ):
        messages.append(
            _message(
                "backup.no_battery",
                "error",
                "backup_requirement_mode",
                "Mandatory outage backup requires an evaluated battery.",
                "Enable a battery or change backup to a preference.",
            )
        )
    for field, value in (
        ("battery_efficiency_percent", config.battery_efficiency_percent),
        (
            "battery_depth_of_discharge_percent",
            config.battery_depth_of_discharge_percent,
        ),
    ):
        if not 0 < value <= 100:
            messages.append(
                _message(
                    f"battery.{field}",
                    "error",
                    field,
                    "Battery efficiency and usable depth must be above 0% and at most 100%.",
                    "Correct the battery technical assumption.",
                )
            )
    if not 0 <= config.battery_reserve_percent < 100:
        messages.append(
            _message(
                "battery.reserve",
                "error",
                "battery_reserve_percent",
                "Battery reserve must be between 0% and less than 100%.",
                "Choose a practical outage reserve.",
            )
        )
    minimum_soc = max(
        config.battery_minimum_soc_percent,
        100 - config.battery_depth_of_discharge_percent,
    )
    if config.battery_maximum_soc_percent <= minimum_soc:
        messages.append(
            _message(
                "battery.soc_window",
                "error",
                "battery_maximum_soc_percent",
                "Maximum battery SOC must exceed the minimum SOC/DoD floor.",
                "Increase maximum SOC or lower the minimum SOC within product limits.",
            )
        )
    for field, value in (
        ("battery_maximum_soc_percent", config.battery_maximum_soc_percent),
        ("battery_minimum_soc_percent", config.battery_minimum_soc_percent),
        ("expected_outage_soc_percent", config.expected_outage_soc_percent),
    ):
        if not 0 <= value <= 100:
            messages.append(
                _message(
                    f"battery.{field}.range",
                    "error",
                    field,
                    "Battery SOC values must be between 0% and 100%.",
                    "Correct the battery state-of-charge assumption.",
                )
            )
    if config.expected_outage_soc_percent < minimum_soc:
        messages.append(
            _message(
                "battery.outage_soc_below_minimum",
                "error",
                "expected_outage_soc_percent",
                "Expected outage SOC cannot be below the permitted minimum SOC.",
                "Increase the expected outage SOC or correct the minimum SOC/DoD.",
            )
        )
    if config.battery_total_cost_pkr < 0:
        messages.append(
            _message(
                "battery.cost",
                "error",
                "battery_total_cost_pkr",
                "Battery cost cannot be negative.",
                "Enter zero or a positive total quotation.",
            )
        )
    inverter_unknown_quote = (
        quote_mode and config.system_architecture == SystemArchitecture.UNKNOWN
    )
    if not inverter_unknown_quote and (
        config.inverter_rating_kw <= 0 or config.inverter_surge_rating_kw <= 0
    ):
        messages.append(
            _message(
                "inverter.rating",
                "error",
                "inverter_rating_kw",
                "Continuous and surge inverter ratings must be above zero.",
                "Enter data-sheet continuous and surge ratings.",
            )
        )
    if any(
        value > MAX_LARGE_INVERTER_KW
        for value in (
            config.inverter_rating_kw,
            config.pv_inverter_rating_kw,
            config.battery_inverter_continuous_kw,
        )
    ):
        messages.append(
            _message(
                "inverter.screening_ceiling",
                "error",
                "inverter_rating_kw",
                f"GreenInvest currently screens continuous inverter capacity up to {MAX_LARGE_INVERTER_KW / 1_000:,.0f} MW.",
                "Use ratings within the published screening envelope; larger projects need a project-specific electrical design.",
            )
        )
    backup_screen_requested = (
        config.backup_requirement_mode != RequirementMode.NOT_REQUIRED
        or config.battery_purpose
        in {BatteryPurpose.BACKUP, BatteryPurpose.FINANCIAL_AND_BACKUP}
    )
    if backup_screen_requested and (
        config.critical_load_kw <= 0 or config.critical_surge_load_kw <= 0
    ):
        messages.append(
            _message(
                "backup.critical_load",
                "error",
                "critical_load_kw",
                "Critical continuous and surge loads must be above zero.",
                "In detailed mode, mark at least one appliance for backup on "
                "My Decision. In quick mode, enter the critical loads there.",
            )
        )
    if (
        backup_screen_requested
        and config.critical_surge_load_kw < config.critical_load_kw
    ):
        messages.append(
            _message(
                "backup.surge_below_running",
                "warning",
                "critical_surge_load_kw",
                "Critical surge load is below continuous load.",
                "Check appliance starting watts.",
            )
        )
    if config.backup_hours_required <= 0:
        messages.append(
            _message(
                "backup.hours",
                "error",
                "backup_hours_required",
                "Backup duration must be above zero.",
                "Enter a positive outage duration.",
            )
        )
    if (
        config.budget_requirement_mode == RequirementMode.MANDATORY
        and config.budget_pkr <= 0
    ):
        messages.append(
            _message(
                "budget.mandatory_zero",
                "error",
                "budget_pkr",
                "A mandatory budget limit must be above zero.",
                "Enter the available upfront budget.",
            )
        )
    if config.current_average_monthly_bill_pkr < 0:
        messages.append(
            _message(
                "bill.current_negative",
                "error",
                "current_average_monthly_bill_pkr",
                "Current average monthly bill cannot be negative.",
                "Enter zero or a positive amount from recent bills.",
            )
        )
    if (
        config.bill_target_mode == BillTargetMode.TARGET_AVERAGE
        and config.target_average_monthly_bill_pkr < 0
    ):
        messages.append(
            _message(
                "bill.target_negative",
                "error",
                "target_average_monthly_bill_pkr",
                "Target average monthly bill cannot be negative.",
                "Enter zero or a positive post-solar bill target.",
            )
        )
    if not 0 <= config.target_bill_reduction_percent <= 100:
        messages.append(
            _message(
                "bill.reduction_range",
                "error",
                "target_bill_reduction_percent",
                "Bill-reduction target must be between 0% and 100%.",
                "Choose a percentage from 0 to 100.",
            )
        )
    if (
        config.bill_target_mode == BillTargetMode.MAXIMUM_PEAK
        and config.maximum_peak_month_bill_pkr <= 0
    ):
        messages.append(
            _message(
                "bill.peak_target_missing",
                "error",
                "maximum_peak_month_bill_pkr",
                "A peak-month target must be above zero.",
                "Enter the maximum acceptable post-solar peak-month bill.",
            )
        )
    if (
        config.bill_target_requirement_mode == BillTargetRequirementMode.MANDATORY
        and config.effective_average_bill_target_pkr is None
        and config.effective_peak_bill_target_pkr is None
    ):
        messages.append(
            _message(
                "bill.mandatory_target_missing",
                "error",
                "bill_target_mode",
                "A mandatory bill target requires a specific average or peak amount.",
                "Choose an average-bill, reduction-percentage, or peak-month target.",
            )
        )
    if config.battery_cycles_per_year < 0:
        messages.append(
            _message(
                "battery.cycles",
                "error",
                "battery_cycles_per_year",
                "Battery cycles cannot be negative.",
                "Use zero or a positive annual cycle limit.",
            )
        )
    if not 0 <= config.battery_degradation_percent < 100:
        messages.append(
            _message(
                "battery.degradation",
                "error",
                "battery_degradation_percent",
                "Battery degradation must be between 0% and less than 100%.",
                "Correct the annual degradation assumption.",
            )
        )
    for field, value in (
        ("tariff_escalation_percent", config.tariff_escalation_percent),
        (
            "export_rate_escalation_percent",
            config.export_rate_escalation_percent,
        ),
        (
            "maintenance_escalation_percent",
            config.maintenance_escalation_percent,
        ),
    ):
        if value <= -100:
            messages.append(
                _message(
                    f"finance.{field}",
                    "error",
                    field,
                    "An escalation rate cannot be -100% or lower.",
                    "Choose a rate that keeps future values non-negative.",
                )
            )
    replacements = config.replacements
    for field, year in (
        ("inverter_replacement_year", replacements.inverter_replacement_year),
        ("battery_replacement_year", replacements.battery_replacement_year),
        ("major_maintenance_year", replacements.major_maintenance_year),
    ):
        if year > config.analysis_years:
            messages.append(
                _message(
                    f"replacement.{field}",
                    "info",
                    field,
                    f"Replacement year {year} is outside the {config.analysis_years}-year analysis.",
                    "Extend the analysis period if this lifecycle cost should be included.",
                )
            )
    tou_fractions = (
        config.daytime_energy_fraction,
        config.evening_energy_fraction,
        config.overnight_energy_fraction,
    )
    if any(not math.isfinite(value) or value < 0 for value in tou_fractions) or not (
        math.isclose(sum(tou_fractions), 1.0, abs_tol=1e-6)
    ):
        messages.append(
            _message(
                "load.time_of_use_fractions",
                "error",
                "daytime_energy_fraction",
                "Daytime, evening, and overnight fractions must be non-negative and sum to 100%.",
                "Correct the three time-of-use fractions in the appliance inventory.",
            )
        )
    future_tou_fractions = (
        config.future_daytime_energy_fraction,
        config.future_evening_energy_fraction,
        config.future_overnight_energy_fraction,
    )
    if any(
        not math.isfinite(value) or value < 0 for value in future_tou_fractions
    ) or not math.isclose(sum(future_tou_fractions), 1.0, abs_tol=1e-6):
        messages.append(
            _message(
                "future.time_of_use_fractions",
                "error",
                "future_daytime_energy_fraction",
                "Future daytime, evening, and overnight fractions must be non-negative and sum to 100%.",
                "Correct the future-load time-of-use fractions.",
            )
        )
    for field, value in (
        (
            "future_additional_consumption_percent",
            config.future_additional_consumption_percent,
        ),
        ("future_load_growth_percent", config.future_load_growth_percent),
    ):
        if not math.isfinite(value) or value < 0:
            messages.append(
                _message(
                    f"future.{field}",
                    "error",
                    field,
                    "Future additions and post-activation growth cannot be negative.",
                    "Enter a non-negative percentage.",
                )
            )
    if config.future_load_start_year < 1:
        messages.append(
            _message(
                "future.start_year",
                "error",
                "future_load_start_year",
                "Future-load start year must be at least year 1.",
                "Enter the first analysis year in which the additional load appears.",
            )
        )
    if config.monthly_pv_shares and (
        len(config.monthly_pv_shares) != 12
        or any(
            not math.isfinite(value) or value < 0 for value in config.monthly_pv_shares
        )
        or not math.isclose(sum(config.monthly_pv_shares), 1.0, abs_tol=1e-6)
    ):
        messages.append(
            _message(
                "solar.monthly_city_profile",
                "error",
                "monthly_pv_shares",
                "The selected city solar profile must contain twelve non-negative shares summing to 100%.",
                "Refresh the validated city resource data.",
            )
        )
    annual_yield_guess = (
        config.selected_system_size_kw * config.city_pvout_kwh_per_kw_year
    )
    ratio = annual_yield_guess / max(config.annual_consumption_kwh, 1)
    if ratio > 1.5:
        messages.append(
            _message(
                "solar.load_mismatch",
                "warning",
                "selected_system_size_kw",
                "The proposed system appears large relative to annual consumption.",
                "Use automatic sizing or check the export-dependence result.",
            )
        )
    if config.load_data_source == "Average monthly estimate":
        messages.append(
            _message(
                "data.average_only",
                "warning",
                "monthly_consumption_kwh",
                "The plan uses one average month rather than twelve actual bills.",
                "Enter a twelve-month history to improve seasonal sizing confidence.",
            )
        )

    return tuple(messages)


def has_errors(messages: tuple[ValidationMessage, ...]) -> bool:
    return any(message.level == "error" for message in messages)
