from __future__ import annotations

import math

from greeninvest.core.models import (
    BackupResult,
    BillTargetRequirementMode,
    CandidateEvaluation,
    ConstraintResult,
    PlanConfig,
    PlanResult,
    RequirementMode,
)
from greeninvest.core.sizing import roof_capacity_limit_kw

ViolationDetail = tuple[str, float, float, float]


def evaluate_constraints(
    plan: PlanResult,
    backup: BackupResult,
    requirements: PlanConfig,
) -> ConstraintResult:
    roof_limit_kw = roof_capacity_limit_kw(
        requirements.roof_area_m2,
        requirements.usable_roof_percent,
    )
    average_bill_after = plan.first_year_bill_after_pkr / 12
    peak_bill_after = (
        max(item.bill_after_solar_pkr for item in plan.billing.monthly)
        if plan.billing and plan.billing.monthly
        else average_bill_after
    )
    average_target = requirements.effective_average_bill_target_pkr
    peak_target = requirements.effective_peak_bill_target_pkr
    average_target_met = (
        average_target is None or average_bill_after <= average_target + 1e-9
    )
    peak_target_met = peak_target is None or peak_bill_after <= peak_target + 1e-9
    available_continuous = max(
        plan.pv_inverter_rating_kw,
        plan.battery_inverter_continuous_kw,
    )
    available_surge = max(
        plan.inverter_surge_rating_kw,
        plan.battery_inverter_surge_kw,
    )
    total_future_critical_load = (
        requirements.critical_load_kw + requirements.future_critical_load_kw
    )
    total_future_critical_surge = (
        requirements.critical_surge_load_kw + requirements.future_critical_surge_load_kw
    )
    future_start_years = [
        entry.future_start_year or 1
        for entry in requirements.appliance_entries
        if entry.effective_future_additional_quantity > 0
    ]
    future_start_year = min(
        future_start_years,
        default=max(1, requirements.future_load_start_year),
    )
    future_energy_active = (
        bool(future_start_years) or sum(requirements.future_monthly_consumption_kwh) > 0
    )
    future_years = tuple(
        row for row in plan.annual_cashflows if row.year >= future_start_year
    )
    future_energy_met = (
        not future_energy_active
        or bool(future_years)
        and all(
            row.generation_kwh + 1e-9 >= row.consumption_kwh for row in future_years
        )
    )
    return ConstraintResult(
        backup_hours_met=backup.estimated_backup_hours
        >= requirements.backup_hours_required,
        battery_energy_met=backup.battery_energy_sufficient,
        inverter_continuous_power_met=backup.inverter_power_sufficient,
        inverter_surge_power_met=backup.inverter_surge_sufficient,
        battery_discharge_power_met=backup.battery_power_sufficient,
        approximate_daily_recharge_met=backup.approximate_daily_recharge_met,
        roof_limit_met=(
            roof_limit_kw is None or plan.system_size_kw <= roof_limit_kw + 1e-9
        ),
        budget_limit_met=plan.upfront_cost_pkr <= requirements.budget_pkr + 1e-9,
        grid_connection_limit_met=True,
        export_limit_met=plan.export_share_percent
        <= requirements.maximum_export_percent + 1e-9,
        minimum_bill_coverage_met=plan.bill_offset_percent
        >= requirements.minimum_bill_coverage_percent - 1e-9,
        payback_limit_met=plan.simple_payback_years
        <= requirements.maximum_payback_years + 1e-9,
        minimum_npv_met=plan.cash_npv_pkr >= requirements.minimum_npv_pkr - 1e-9,
        grid_import_limit_met=plan.grid_dependence_percent
        <= requirements.maximum_grid_import_percent + 1e-9,
        average_bill_target_met=average_target_met,
        peak_bill_target_met=peak_target_met,
        bill_target_met=average_target_met and peak_target_met,
        future_inverter_continuous_met=(
            available_continuous + 1e-9 >= requirements.future_maximum_simultaneous_kw
        ),
        future_inverter_surge_met=(
            available_surge + 1e-9 >= requirements.future_maximum_surge_kw
        ),
        future_battery_inverter_continuous_met=(
            requirements.future_critical_load_kw <= 0
            or plan.battery_inverter_continuous_kw + 1e-9
            >= total_future_critical_load * 1.25
        ),
        future_battery_inverter_surge_met=(
            requirements.future_critical_surge_load_kw <= 0
            or plan.battery_inverter_surge_kw + 1e-9
            >= total_future_critical_surge * 1.1
        ),
        future_annual_energy_met=future_energy_met,
    )


def failed_mandatory_constraints(
    result: ConstraintResult,
    requirements: PlanConfig,
) -> tuple[str, ...]:
    failed: list[str] = []
    if requirements.backup_requirement_mode == RequirementMode.MANDATORY:
        backup_checks = (
            ("backup hours", result.backup_hours_met),
            ("battery energy", result.battery_energy_met),
            ("inverter continuous power", result.inverter_continuous_power_met),
            ("inverter surge power", result.inverter_surge_power_met),
            ("battery discharge power", result.battery_discharge_power_met),
            ("approximate daily recharge", result.approximate_daily_recharge_met),
        )
        failed.extend(label for label, passed in backup_checks if not passed)
    mode_checks = (
        (
            requirements.roof_requirement_mode,
            result.roof_limit_met,
            "roof-space limit",
        ),
        (
            requirements.budget_requirement_mode,
            result.budget_limit_met,
            "budget limit",
        ),
        (
            requirements.export_requirement_mode,
            result.export_limit_met,
            "export limit",
        ),
        (
            requirements.grid_import_requirement_mode,
            result.grid_import_limit_met,
            "grid-import limit",
        ),
        (
            requirements.payback_requirement_mode,
            result.payback_limit_met,
            "payback limit",
        ),
        (
            requirements.bill_coverage_requirement_mode,
            result.minimum_bill_coverage_met,
            "minimum bill coverage",
        ),
        (
            requirements.minimum_npv_requirement_mode,
            result.minimum_npv_met,
            "minimum NPV",
        ),
    )
    failed.extend(
        label
        for mode, passed, label in mode_checks
        if mode == RequirementMode.MANDATORY and not passed
    )
    if requirements.bill_target_requirement_mode == BillTargetRequirementMode.MANDATORY:
        if (
            requirements.effective_average_bill_target_pkr is not None
            and not result.average_bill_target_met
        ):
            failed.append("average bill target")
        if (
            requirements.effective_peak_bill_target_pkr is not None
            and not result.peak_bill_target_met
        ):
            failed.append("peak bill target")
    if requirements.future_load_priority == "Mandatory":
        if not result.future_annual_energy_met:
            failed.append("future annual energy")
        if not result.future_inverter_continuous_met:
            failed.append("future inverter continuous power")
        if not result.future_inverter_surge_met:
            failed.append("future inverter starting power")
        if not result.future_battery_inverter_continuous_met:
            failed.append("future backup inverter continuous power")
        if not result.future_battery_inverter_surge_met:
            failed.append("future backup inverter starting power")
    return tuple(dict.fromkeys(failed))


def mandatory_violation_details(
    evaluation: CandidateEvaluation,
    requirements: PlanConfig,
) -> tuple[ViolationDetail, ...]:
    """Return target, actual, gap, and normalized gap for each hard failure."""
    plan = evaluation.plan
    backup = evaluation.backup
    result = evaluation.constraints
    details: list[ViolationDetail] = []

    def excess(label: str, actual: float, target: float) -> None:
        gap = max(0.0, actual - target)
        if gap > 1e-9:
            details.append((label, target, actual, gap / max(abs(target), 1.0)))

    def shortfall(
        label: str, actual: float, target: float, *, scale: float | None = None
    ) -> None:
        gap = max(0.0, target - actual)
        if gap > 1e-9:
            details.append(
                (label, target, actual, gap / max(abs(scale or target), 1.0))
            )

    if requirements.backup_requirement_mode == RequirementMode.MANDATORY:
        shortfall(
            "backup hours",
            backup.estimated_backup_hours,
            requirements.backup_hours_required,
        )
        if not result.battery_energy_met:
            shortfall(
                "battery energy",
                plan.battery_size_kwh,
                backup.required_battery_capacity_kwh,
            )
        if not result.inverter_continuous_power_met:
            shortfall(
                "inverter continuous power",
                plan.battery_inverter_continuous_kw,
                backup.minimum_inverter_kw,
            )
        if not result.inverter_surge_power_met:
            shortfall(
                "inverter surge power",
                plan.battery_inverter_surge_kw,
                backup.minimum_inverter_surge_kw,
            )
        if not result.battery_discharge_power_met:
            shortfall(
                "battery discharge power",
                plan.configuration.battery_max_discharge_kw,
                requirements.critical_load_kw,
            )
        if not result.approximate_daily_recharge_met:
            details.append(("approximate daily recharge", 1.0, 0.0, 1.0))

    mode_excesses = (
        (
            requirements.roof_requirement_mode,
            "roof-space limit",
            plan.system_size_kw,
            roof_capacity_limit_kw(
                requirements.roof_area_m2,
                requirements.usable_roof_percent,
            )
            or math.inf,
        ),
        (
            requirements.budget_requirement_mode,
            "budget limit",
            plan.upfront_cost_pkr,
            requirements.budget_pkr,
        ),
        (
            requirements.export_requirement_mode,
            "export limit",
            plan.export_share_percent,
            requirements.maximum_export_percent,
        ),
        (
            requirements.grid_import_requirement_mode,
            "grid-import limit",
            plan.grid_dependence_percent,
            requirements.maximum_grid_import_percent,
        ),
        (
            requirements.payback_requirement_mode,
            "payback limit",
            plan.simple_payback_years,
            requirements.maximum_payback_years,
        ),
    )
    for mode, label, actual, target in mode_excesses:
        if mode == RequirementMode.MANDATORY:
            excess(label, actual, target)
    if requirements.bill_coverage_requirement_mode == RequirementMode.MANDATORY:
        shortfall(
            "minimum bill coverage",
            plan.bill_offset_percent,
            requirements.minimum_bill_coverage_percent,
        )
    if requirements.minimum_npv_requirement_mode == RequirementMode.MANDATORY:
        shortfall(
            "minimum NPV",
            plan.cash_npv_pkr,
            requirements.minimum_npv_pkr,
            scale=max(abs(requirements.minimum_npv_pkr), plan.upfront_cost_pkr, 1.0),
        )

    if requirements.bill_target_requirement_mode == BillTargetRequirementMode.MANDATORY:
        average = plan.first_year_bill_after_pkr / 12
        average_target = requirements.effective_average_bill_target_pkr
        if average_target is not None:
            excess("average bill target", average, average_target)
        peak_target = requirements.effective_peak_bill_target_pkr
        if peak_target is not None:
            peak = (
                max(row.bill_after_solar_pkr for row in plan.billing.monthly)
                if plan.billing and plan.billing.monthly
                else average
            )
            excess("peak bill target", peak, peak_target)

    if requirements.future_load_priority == "Mandatory":
        total_future_critical = (
            requirements.critical_load_kw + requirements.future_critical_load_kw
        )
        total_future_critical_surge = (
            requirements.critical_surge_load_kw
            + requirements.future_critical_surge_load_kw
        )
        available_continuous = max(
            plan.pv_inverter_rating_kw,
            plan.battery_inverter_continuous_kw,
        )
        available_surge = max(
            plan.inverter_surge_rating_kw,
            plan.battery_inverter_surge_kw,
        )
        shortfall(
            "future inverter continuous power",
            available_continuous,
            requirements.future_maximum_simultaneous_kw,
        )
        shortfall(
            "future inverter starting power",
            available_surge,
            requirements.future_maximum_surge_kw,
        )
        if requirements.future_critical_load_kw > 0:
            shortfall(
                "future backup inverter continuous power",
                plan.battery_inverter_continuous_kw,
                total_future_critical * 1.25,
            )
        if requirements.future_critical_surge_load_kw > 0:
            shortfall(
                "future backup inverter starting power",
                plan.battery_inverter_surge_kw,
                total_future_critical_surge * 1.1,
            )
        if not result.future_annual_energy_met:
            active_rows = [
                row
                for row in plan.annual_cashflows
                if row.consumption_kwh > 0
                and row.generation_kwh + 1e-9 < row.consumption_kwh
            ]
            worst = max(
                active_rows,
                key=lambda row: (row.consumption_kwh - row.generation_kwh)
                / row.consumption_kwh,
                default=None,
            )
            if worst is not None:
                shortfall(
                    "future annual energy",
                    worst.generation_kwh,
                    worst.consumption_kwh,
                )
    return tuple(details)


def all_mandatory_constraints_pass(
    result: ConstraintResult,
    requirements: PlanConfig,
) -> bool:
    return not failed_mandatory_constraints(result, requirements)


def has_active_mandatory_requirements(requirements: PlanConfig) -> bool:
    """Return whether recommendation selection is constrained by a hard rule."""
    requirement_modes = (
        requirements.backup_requirement_mode,
        requirements.roof_requirement_mode,
        requirements.budget_requirement_mode,
        requirements.export_requirement_mode,
        requirements.grid_import_requirement_mode,
        requirements.payback_requirement_mode,
        requirements.bill_coverage_requirement_mode,
        requirements.minimum_npv_requirement_mode,
    )
    bill_target_active = (
        requirements.bill_target_requirement_mode == BillTargetRequirementMode.MANDATORY
        and (
            requirements.effective_average_bill_target_pkr is not None
            or requirements.effective_peak_bill_target_pkr is not None
        )
    )
    future_active = requirements.future_load_priority == "Mandatory" and (
        any(
            entry.effective_future_additional_quantity > 0
            for entry in requirements.appliance_entries
        )
        or requirements.future_maximum_simultaneous_kw > 0
        or requirements.future_maximum_surge_kw > 0
        or requirements.future_critical_load_kw > 0
        or requirements.future_critical_surge_load_kw > 0
        or sum(requirements.future_monthly_consumption_kwh) > 0
    )
    return (
        any(mode == RequirementMode.MANDATORY for mode in requirement_modes)
        or bill_target_active
        or future_active
    )


def has_active_preferences(requirements: PlanConfig) -> bool:
    """Return whether at least one soft requirement must affect ranking."""
    requirement_modes = (
        requirements.backup_requirement_mode,
        requirements.roof_requirement_mode,
        requirements.budget_requirement_mode,
        requirements.export_requirement_mode,
        requirements.grid_import_requirement_mode,
        requirements.payback_requirement_mode,
        requirements.bill_coverage_requirement_mode,
        requirements.minimum_npv_requirement_mode,
    )
    bill_target_active = (
        requirements.bill_target_requirement_mode == BillTargetRequirementMode.PREFERRED
        and (
            requirements.effective_average_bill_target_pkr is not None
            or requirements.effective_peak_bill_target_pkr is not None
        )
    )
    future_active = requirements.future_load_priority == "Preferred" and (
        any(
            entry.effective_future_additional_quantity > 0
            for entry in requirements.appliance_entries
        )
        or requirements.future_maximum_simultaneous_kw > 0
        or requirements.future_maximum_surge_kw > 0
        or requirements.future_critical_load_kw > 0
        or requirements.future_critical_surge_load_kw > 0
        or sum(requirements.future_monthly_consumption_kwh) > 0
    )
    return (
        any(mode == RequirementMode.PREFERENCE for mode in requirement_modes)
        or bill_target_active
        or future_active
    )


def failed_preference_constraints(
    result: ConstraintResult,
    requirements: PlanConfig,
) -> tuple[str, ...]:
    """Return unmet soft preferences without turning them into exclusions."""
    failed: list[str] = []
    if requirements.backup_requirement_mode == RequirementMode.PREFERENCE:
        backup_checks = (
            ("backup hours", result.backup_hours_met),
            ("battery energy", result.battery_energy_met),
            ("inverter continuous power", result.inverter_continuous_power_met),
            ("inverter surge power", result.inverter_surge_power_met),
            ("battery discharge power", result.battery_discharge_power_met),
            ("approximate daily recharge", result.approximate_daily_recharge_met),
        )
        failed.extend(label for label, passed in backup_checks if not passed)
    mode_checks = (
        (
            requirements.roof_requirement_mode,
            result.roof_limit_met,
            "roof-space limit",
        ),
        (
            requirements.budget_requirement_mode,
            result.budget_limit_met,
            "budget limit",
        ),
        (
            requirements.export_requirement_mode,
            result.export_limit_met,
            "export limit",
        ),
        (
            requirements.grid_import_requirement_mode,
            result.grid_import_limit_met,
            "grid-import limit",
        ),
        (
            requirements.payback_requirement_mode,
            result.payback_limit_met,
            "payback limit",
        ),
        (
            requirements.bill_coverage_requirement_mode,
            result.minimum_bill_coverage_met,
            "minimum bill coverage",
        ),
        (
            requirements.minimum_npv_requirement_mode,
            result.minimum_npv_met,
            "minimum NPV",
        ),
    )
    failed.extend(
        label
        for mode, passed, label in mode_checks
        if mode == RequirementMode.PREFERENCE and not passed
    )
    if (
        requirements.bill_target_requirement_mode == BillTargetRequirementMode.PREFERRED
        and not result.bill_target_met
    ):
        failed.append("bill target")
    if requirements.future_load_priority == "Preferred":
        if not result.future_annual_energy_met:
            failed.append("future annual energy")
        if not result.future_inverter_continuous_met:
            failed.append("future inverter continuous power")
        if not result.future_inverter_surge_met:
            failed.append("future inverter starting power")
        if not result.future_battery_inverter_continuous_met:
            failed.append("future backup inverter continuous power")
        if not result.future_battery_inverter_surge_met:
            failed.append("future backup inverter starting power")
    return tuple(dict.fromkeys(failed))


def requirement_summary(config: PlanConfig) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {
        "Mandatory": [],
        "Preferences": [],
        "Informational": [],
    }

    def add(mode: RequirementMode, text: str) -> None:
        if mode == RequirementMode.MANDATORY:
            grouped["Mandatory"].append(text)
        elif mode == RequirementMode.PREFERENCE:
            grouped["Preferences"].append(text)
        else:
            grouped["Informational"].append(text)

    add(
        config.backup_requirement_mode,
        f"{config.backup_hours_required:g} hours of critical-load backup",
    )
    roof_limit_kw = roof_capacity_limit_kw(
        config.roof_area_m2,
        config.usable_roof_percent,
    )
    if roof_limit_kw is not None:
        add(
            config.roof_requirement_mode,
            f"Solar size at or below the {roof_limit_kw:.1f} kW roof screening limit",
        )
    add(
        config.budget_requirement_mode,
        f"Upfront cost at or below PKR {config.budget_pkr:,.0f}",
    )
    add(
        config.export_requirement_mode,
        f"Export share at or below {config.maximum_export_percent:g}%",
    )
    add(
        config.grid_import_requirement_mode,
        f"Grid dependence at or below {config.maximum_grid_import_percent:g}%",
    )
    add(
        config.payback_requirement_mode,
        f"Simple payback at or below {config.maximum_payback_years:g} years",
    )
    add(
        config.bill_coverage_requirement_mode,
        f"Bill offset at or above {config.minimum_bill_coverage_percent:g}%",
    )
    add(
        config.minimum_npv_requirement_mode,
        f"Cash NPV at or above PKR {config.minimum_npv_pkr:,.0f}",
    )
    if config.effective_average_bill_target_pkr is not None:
        target_text = (
            "Average post-solar bill at or below "
            f"PKR {config.effective_average_bill_target_pkr:,.0f}/month"
        )
        if config.bill_target_requirement_mode == BillTargetRequirementMode.MANDATORY:
            grouped["Mandatory"].append(target_text)
        elif config.bill_target_requirement_mode == BillTargetRequirementMode.PREFERRED:
            grouped["Preferences"].append(target_text)
        else:
            grouped["Informational"].append(target_text)
    if config.effective_peak_bill_target_pkr is not None:
        target_text = (
            "Peak-month post-solar bill at or below "
            f"PKR {config.effective_peak_bill_target_pkr:,.0f}"
        )
        if config.bill_target_requirement_mode == BillTargetRequirementMode.MANDATORY:
            grouped["Mandatory"].append(target_text)
        elif config.bill_target_requirement_mode == BillTargetRequirementMode.PREFERRED:
            grouped["Preferences"].append(target_text)
        else:
            grouped["Informational"].append(target_text)
    return grouped
