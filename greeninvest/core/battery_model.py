from __future__ import annotations

import math

from greeninvest.core.finance import calculate_irr, calculate_payback
from greeninvest.core.models import (
    BackupCase,
    BackupInputs,
    BackupResult,
    IncrementalBatteryFinance,
    LevelisedStorageCost,
    PlanResult,
)


def calculate_backup(inputs: BackupInputs) -> BackupResult:
    essential_kw = max(0, inputs.essential_load_watts) / 1000
    maximum_soc = min(100.0, max(0.0, inputs.maximum_soc_percent))
    minimum_soc = min(
        maximum_soc,
        max(
            0.0,
            inputs.minimum_soc_percent,
            100.0 - min(100.0, max(0.0, inputs.usable_depth_percent)),
        ),
    )
    reserve_soc = min(maximum_soc, max(minimum_soc, inputs.reserve_percent))
    expected_soc = min(
        maximum_soc,
        max(minimum_soc, inputs.expected_soc_percent),
    )
    everyday_fraction = max(0.0, (maximum_soc - reserve_soc) / 100)
    reserved_fraction = max(0.0, (reserve_soc - minimum_soc) / 100)
    outage_fraction = max(0.0, (expected_soc - minimum_soc) / 100)
    efficiency = max(0.0, inputs.efficiency_percent / 100)
    temperature_factor = 1 - max(0.0, inputs.temperature_derating_percent) / 100
    everyday_energy = inputs.battery_size_kwh * everyday_fraction
    reserved_energy = inputs.battery_size_kwh * reserved_fraction
    outage_start_energy = inputs.battery_size_kwh * outage_fraction
    delivered_energy = outage_start_energy * efficiency * temperature_factor
    estimated_hours = delivered_energy / essential_kw if essential_kw > 0 else math.inf
    required_delivered = essential_kw * max(0, inputs.required_hours)
    required_nominal = (
        required_delivered
        / max(efficiency * temperature_factor, 0.001)
        / max(outage_fraction, 0.001)
    )
    minimum_inverter = essential_kw * 1.25
    surge_kw = max(essential_kw, inputs.surge_load_watts / 1000)
    minimum_inverter_surge = surge_kw * 1.1
    inverter_ok = inputs.inverter_rating_kw >= minimum_inverter
    inverter_surge_ok = inputs.inverter_surge_rating_kw >= minimum_inverter_surge
    battery_power_ok = inputs.maximum_discharge_kw >= essential_kw
    energy_ok = estimated_hours >= inputs.required_hours
    available_charge_power = min(
        max(0.0, inputs.available_solar_recharge_kw - inputs.daytime_competing_load_kw),
        max(0.0, inputs.battery_charge_power_kw),
    )
    recharge_input = required_delivered / max(efficiency, 0.001)
    recharge_hours = (
        recharge_input / available_charge_power if available_charge_power > 0 else None
    )
    if inputs.worst_month_daily_solar_surplus_kwh > 0:
        recharge_days = recharge_input / inputs.worst_month_daily_solar_surplus_kwh
    elif recharge_hours is not None:
        recharge_days = recharge_hours / 4
    else:
        recharge_days = None
    recharge_ok = recharge_days is not None and recharge_days <= max(
        0.01, inputs.maximum_recharge_days
    )

    def case(label: str, soc_percent: float, degradation: float = 0.0) -> BackupCase:
        accessible_fraction = max(
            0.0,
            (min(maximum_soc, max(minimum_soc, soc_percent)) - minimum_soc) / 100,
        )
        age_factor = 1 - min(100.0, max(0.0, degradation)) / 100
        delivered = (
            inputs.battery_size_kwh
            * accessible_fraction
            * efficiency
            * temperature_factor
            * age_factor
        )
        hours = delivered / essential_kw if essential_kw > 0 else math.inf
        return BackupCase(
            label=label,
            starting_soc_percent=soc_percent,
            available_delivered_energy_kwh=delivered,
            estimated_hours=hours,
            shortfall_hours=max(0.0, inputs.required_hours - hours),
        )

    full_case = case("Full-charge best case", maximum_soc)
    expected_case = case(
        "Expected state-of-charge case",
        inputs.expected_soc_percent,
    )
    reserved_case = BackupCase(
        label="Reserved-backup case",
        starting_soc_percent=reserve_soc,
        available_delivered_energy_kwh=(
            reserved_energy * efficiency * temperature_factor
        ),
        estimated_hours=(
            reserved_energy * efficiency * temperature_factor / essential_kw
            if essential_kw > 0
            else math.inf
        ),
        shortfall_hours=0.0,
    )
    reserved_case = BackupCase(
        label=reserved_case.label,
        starting_soc_percent=reserved_case.starting_soc_percent,
        available_delivered_energy_kwh=reserved_case.available_delivered_energy_kwh,
        estimated_hours=reserved_case.estimated_hours,
        shortfall_hours=max(
            0.0,
            inputs.required_hours - reserved_case.estimated_hours,
        ),
    )
    degraded_case = case(
        "Degraded-battery case",
        inputs.expected_soc_percent,
        inputs.battery_degradation_percent,
    )

    if inverter_ok and inverter_surge_ok and battery_power_ok and energy_ok:
        verdict = "Backup target passes the screening power and energy checks."
    else:
        failed = []
        if not inverter_ok:
            failed.append("inverter rating")
        if not battery_power_ok:
            failed.append("battery discharge power")
        if not inverter_surge_ok:
            failed.append("inverter surge power")
        if not energy_ok:
            failed.append("usable battery energy")
        verdict = "Backup target fails: " + ", ".join(failed) + "."
    return BackupResult(
        estimated_backup_hours=estimated_hours,
        required_battery_capacity_kwh=required_nominal,
        minimum_inverter_kw=minimum_inverter,
        inverter_power_sufficient=inverter_ok,
        battery_power_sufficient=battery_power_ok,
        battery_energy_sufficient=energy_ok,
        estimated_solar_recharge_hours=recharge_hours,
        verdict=verdict,
        minimum_inverter_surge_kw=minimum_inverter_surge,
        inverter_surge_sufficient=inverter_surge_ok,
        backup_shortfall_hours=max(0.0, inputs.required_hours - estimated_hours),
        required_delivered_energy_kwh=required_delivered,
        minimum_usable_battery_kwh=(
            required_delivered / max(efficiency * temperature_factor, 0.001)
        ),
        selected_usable_battery_kwh=everyday_energy,
        outage_unserved_energy_kwh=max(
            0.0,
            required_delivered - delivered_energy,
        ),
        full_charge_case=full_case,
        expected_soc_case=expected_case,
        reserved_case=reserved_case,
        degraded_case=degraded_case,
        estimated_recharge_days=recharge_days,
        approximate_daily_recharge_met=recharge_ok,
        consecutive_outage_capability=(
            "Can approximately recharge within the selected interval."
            if recharge_ok
            else "A repeat target outage may arrive before full recharge."
        ),
        nominal_capacity_kwh=inputs.battery_size_kwh,
        everyday_usable_capacity_kwh=everyday_energy,
        reserved_backup_capacity_kwh=reserved_energy,
        outage_start_available_capacity_kwh=outage_start_energy,
    )


def calculate_incremental_battery_finance(
    solar_only: PlanResult,
    with_battery: PlanResult,
) -> IncrementalBatteryFinance:
    initial_cost = with_battery.upfront_cost_pkr - solar_only.upfront_cost_pkr
    annual_values = [
        battery.net_benefit_pkr - solar.net_benefit_pkr
        for solar, battery in zip(
            solar_only.annual_cashflows,
            with_battery.annual_cashflows,
            strict=True,
        )
    ]
    incremental_npv = with_battery.cash_npv_pkr - solar_only.cash_npv_pkr
    irr_value = calculate_irr([-initial_cost, *annual_values])
    shifted_lifetime = sum(
        row.battery_to_load_kwh for row in with_battery.annual_cashflows
    )
    cost_per_shifted = (
        initial_cost / shifted_lifetime if shifted_lifetime > 0 else math.inf
    )
    return IncrementalBatteryFinance(
        incremental_npv_pkr=incremental_npv,
        incremental_irr_percent=(irr_value * 100 if irr_value is not None else None),
        simple_incremental_payback_years=calculate_payback(annual_values, initial_cost),
        discounted_incremental_payback_years=calculate_payback(
            annual_values,
            initial_cost,
            with_battery.configuration.discount_rate_percent / 100,
        ),
        break_even_purchase_price_pkr=initial_cost + incremental_npv,
        lifetime_shifted_energy_kwh=shifted_lifetime,
        purchase_cost_per_shifted_kwh_pkr=cost_per_shifted,
        incremental_npv_ratio=(
            incremental_npv / initial_cost if initial_cost > 0 else 0.0
        ),
        equivalent_full_cycles_first_year=(
            with_battery.first_year_battery_to_load_kwh / with_battery.battery_size_kwh
            if with_battery.battery_size_kwh > 0
            else 0.0
        ),
        remaining_value_at_project_end_pkr=max(
            0.0,
            with_battery.annual_cashflows[-1].residual_value_pkr
            - solar_only.annual_cashflows[-1].residual_value_pkr,
        ),
    )


def calculate_lcos(
    solar_only: PlanResult,
    with_battery: PlanResult,
) -> LevelisedStorageCost:
    config = with_battery.configuration
    discount_rate = config.discount_rate_percent / 100
    initial_cost = max(
        0.0,
        with_battery.upfront_cost_pkr - solar_only.upfront_cost_pkr,
    )
    replacement_cost = 0.0
    maintenance_cost = 0.0
    charging_opportunity_cost = 0.0
    residual_value = 0.0
    discounted_delivery = 0.0
    for solar, battery in zip(
        solar_only.annual_cashflows,
        with_battery.annual_cashflows,
        strict=True,
    ):
        factor = (1 + discount_rate) ** battery.year
        replacement_cost += (
            max(
                0.0,
                battery.replacement_pkr - solar.replacement_pkr,
            )
            / factor
        )
        maintenance_cost += (
            max(
                0.0,
                battery.maintenance_pkr - solar.maintenance_pkr,
            )
            / factor
        )
        charging_opportunity_cost += (
            max(
                0.0,
                solar.export_credit_pkr - battery.export_credit_pkr,
            )
            / factor
        )
        residual_value += (
            max(
                0.0,
                battery.residual_value_pkr - solar.residual_value_pkr,
            )
            / factor
        )
        discounted_delivery += battery.battery_to_load_kwh / factor
    financing_cost = max(
        0.0,
        with_battery.financing.total_financing_cost_pkr
        - solar_only.financing.total_financing_cost_pkr,
    )
    discounted_cost = (
        initial_cost
        + replacement_cost
        + maintenance_cost
        + charging_opportunity_cost
        + financing_cost
        - residual_value
    )
    lcos = (
        discounted_cost / discounted_delivery if discounted_delivery > 0 else math.inf
    )
    return LevelisedStorageCost(
        lcos_pkr_per_delivered_kwh=lcos,
        discounted_cost_pkr=discounted_cost,
        discounted_delivered_energy_kwh=discounted_delivery,
        initial_storage_cost_pkr=initial_cost,
        replacement_cost_pkr=replacement_cost,
        financing_cost_pkr=financing_cost,
        charging_opportunity_cost_pkr=charging_opportunity_cost,
        maintenance_cost_pkr=maintenance_cost,
        residual_value_pkr=residual_value,
        definition=(
            "Discounted initial storage cost, storage-related replacements, "
            "incremental maintenance, financing cost, and charging opportunity "
            "cost, less storage residual value, divided by discounted battery "
            "energy delivered to load."
        ),
    )
