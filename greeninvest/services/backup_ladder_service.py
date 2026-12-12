from __future__ import annotations

import math

from greeninvest.core.inverter_catalogue import inverter_for_config
from greeninvest.core.models import BackupAlternative, PlanConfig, PlanResult
from greeninvest.services.architecture_service import configure_inverter_architecture
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.cost_service import estimate_equipment_cost
from greeninvest.services.load_profile_service import backup_load_tiers

BACKUP_HOUR_LEVELS = (2.0, 4.0, 6.0, 8.0, 10.0, 12.0)


def _load_variants(
    config: PlanConfig,
) -> tuple[tuple[str, float, float, str], ...]:
    inventory_tiers = backup_load_tiers(config.appliance_entries)
    if inventory_tiers:
        return inventory_tiers
    current = config.critical_load_kw
    candidates = (
        (
            "Essential-load plan",
            current,
            config.critical_surge_load_kw,
            "No load reduction; retain the current essential-appliance list.",
        ),
        (
            "Reduced-load plan",
            min(current, 4.0),
            min(config.critical_surge_load_kw, 6.0),
            "Remove discretionary cooling, pumps, heating, and simultaneous heavy loads.",
        ),
        (
            "Priority-load plan",
            min(current, 3.0),
            min(config.critical_surge_load_kw, 4.5),
            "Keep refrigeration, lights, internet, fans, and selected electronics only.",
        ),
        (
            "Emergency-load plan",
            min(current, 2.0),
            min(config.critical_surge_load_kw, 3.0),
            "Keep only refrigeration, essential lighting, communications, and medical loads.",
        ),
    )
    unique: dict[float, tuple[str, float, float, str]] = {}
    for item in candidates:
        unique.setdefault(item[1], item)
    return tuple(unique.values())


def build_backup_ladder(
    config: PlanConfig,
    solar_only_plan: PlanResult,
    cost_data: CostCatalogue,
) -> tuple[BackupAlternative, ...]:
    minimum_soc = max(
        config.battery_minimum_soc_percent,
        100.0 - config.battery_depth_of_discharge_percent,
    )
    outage_accessible_fraction = max(
        0.001,
        (config.expected_outage_soc_percent - minimum_soc) / 100,
    )
    efficiency = max(0.001, config.battery_efficiency_percent / 100)
    daily_recharge_energy = max(
        0.0,
        solar_only_plan.first_year_export_kwh / 365,
    )
    alternatives: list[BackupAlternative] = []
    for label, critical_load, reduced_surge, appliance_note in _load_variants(config):
        minimum_inverter = max(
            critical_load * 1.25,
            reduced_surge * 1.1 / 1.5,
        )
        inverter = inverter_for_config(config, "hybrid", minimum_inverter).capacity_kw
        for hours in BACKUP_HOUR_LEVELS:
            required_delivered = critical_load * hours
            required_nominal = required_delivered / (
                outage_accessible_fraction * efficiency
            )
            practical_nominal = math.ceil(required_nominal / 2.5) * 2.5
            architecture = configure_inverter_architecture(
                config,
                solar_size_kw=solar_only_plan.system_size_kw,
                battery_size_kwh=practical_nominal,
                battery_inverter_kw=inverter,
            )
            full_estimate = estimate_equipment_cost(
                architecture,
                cost_data,
                solar_size_kw=solar_only_plan.system_size_kw,
                battery_size_kwh=practical_nominal,
                inverter_size_kw=inverter,
            )
            solar_estimate = estimate_equipment_cost(
                architecture,
                cost_data,
                solar_size_kw=solar_only_plan.system_size_kw,
                battery_size_kwh=0.0,
                inverter_size_kw=inverter,
            )
            priced = full_estimate.priced and solar_estimate.priced
            additional = (
                max(
                    0.0,
                    float(full_estimate.total_cost_pkr or 0.0)
                    - float(solar_estimate.total_cost_pkr or 0.0),
                )
                if priced
                else 0.0
            )
            project_cost = solar_only_plan.upfront_cost_pkr + additional
            recharge_days = (
                required_delivered / daily_recharge_energy
                if daily_recharge_energy > 0
                else None
            )
            alternatives.append(
                BackupAlternative(
                    target_hours=hours,
                    critical_load_kw=critical_load,
                    nominal_battery_required_kwh=practical_nominal,
                    usable_battery_energy_kwh=(
                        practical_nominal * outage_accessible_fraction
                    ),
                    battery_inverter_continuous_kw=architecture.battery_inverter_continuous_kw,
                    battery_inverter_surge_kw=architecture.battery_inverter_surge_kw,
                    expected_solar_recharge_days=recharge_days,
                    estimated_project_cost_pkr=project_cost,
                    additional_cost_over_solar_only_pkr=additional,
                    within_budget=priced and project_cost <= config.budget_pkr,
                    confidence=(
                        f"{full_estimate.confidence} — monthly screening estimate"
                        if priced
                        else "Price unavailable — energy and backup evidence only"
                    ),
                    load_plan_label=label,
                    appliances_to_remove=appliance_note,
                )
            )
    return tuple(alternatives)


__all__ = ["BACKUP_HOUR_LEVELS", "build_backup_ladder"]
