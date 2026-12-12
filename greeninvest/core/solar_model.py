from __future__ import annotations

import math

from greeninvest.config.defaults import (
    DAYS_IN_MONTH,
    MONTH_NAMES,
    PROFILE_ASSUMPTIONS,
    SOLAR_MONTHLY_SHARES,
)
from greeninvest.core.battery_state import battery_capacity_state
from greeninvest.core.finance import calculate_financials
from greeninvest.core.identifiers import build_identifiers
from greeninvest.core.models import (
    BillingResult,
    ExportSettlementRule,
    MonthlyEnergy,
    PlanConfig,
    PlanResult,
)
from greeninvest.core.validation import validate_plan_config
from greeninvest.services.load_profile_service import (
    future_monthly_energy_for_year,
    future_time_of_use_fractions_for_year,
)


def direct_use_fraction(config: PlanConfig) -> float:
    if config.load_profile == "Custom screening percentage":
        return max(0, min(1, config.custom_direct_use_percent / 100))
    assumption = PROFILE_ASSUMPTIONS.get(
        config.load_profile,
        PROFILE_ASSUMPTIONS["Mixed daytime and evening use"],
    )
    return assumption.direct_use_fraction


def calculate_monthly_energy(
    config: PlanConfig,
    pvout_kwh_per_kw_year: float,
    system_size_kw: float,
    battery_size_kwh: float,
    *,
    consumption_kwh: tuple[float, ...] | None = None,
    time_of_use_fractions: tuple[float, float, float] | None = None,
    pv_capacity_factor: float = 1.0,
    battery_capacity_factor: float = 1.0,
) -> tuple[MonthlyEnergy, ...]:
    retained_fraction = 1 - config.losses.total_percent / 100
    unclipped_annual_generation = (
        pvout_kwh_per_kw_year
        * retained_fraction
        * system_size_kw
        * max(0.0, pv_capacity_factor)
    )
    pv_inverter_kw = max(
        0.0,
        config.pv_inverter_rating_kw or config.inverter_rating_kw,
    )
    clipping_factor = (
        min(1.0, pv_inverter_kw / max(0.001, system_size_kw * 0.8))
        if system_size_kw > 0
        else 1.0
    )
    delivered_annual_generation = unclipped_annual_generation * clipping_factor
    shares = config.monthly_pv_shares or SOLAR_MONTHLY_SHARES
    share_total = sum(shares)
    if len(shares) != 12 or share_total <= 0:
        shares = SOLAR_MONTHLY_SHARES
        share_total = sum(shares)
    shares = tuple(max(0.0, value) / share_total for value in shares)
    consumption_values = consumption_kwh or config.monthly_consumption_kwh
    if len(consumption_values) != 12:
        raise ValueError("Exactly twelve monthly consumption values are required.")
    rows: list[MonthlyEnergy] = []
    capacity = battery_capacity_state(
        config,
        battery_size_kwh,
        capacity_factor=battery_capacity_factor,
    )
    shiftable_battery_capacity = capacity.everyday_usable_kwh
    efficiency = config.battery_efficiency_percent / 100
    cycles_per_day = config.battery_cycles_per_year / 365
    daytime_input, evening_input, overnight_input = time_of_use_fractions or (
        config.daytime_energy_fraction,
        config.evening_energy_fraction,
        config.overnight_energy_fraction,
    )
    daytime_fraction = min(1.0, max(0.0, daytime_input))
    evening_fraction = min(1.0, max(0.0, evening_input))
    overnight_fraction = min(1.0, max(0.0, overnight_input))
    fraction_total = daytime_fraction + evening_fraction + overnight_fraction
    if fraction_total <= 0:
        daytime_fraction, evening_fraction, overnight_fraction = 0.6, 0.28, 0.12
    else:
        daytime_fraction /= fraction_total
        evening_fraction /= fraction_total
        overnight_fraction /= fraction_total

    for index, month in enumerate(MONTH_NAMES):
        consumption = consumption_values[index]
        generation = delivered_annual_generation * shares[index]
        daytime_load = consumption * daytime_fraction
        evening_load = consumption * evening_fraction
        overnight_load = consumption * overnight_fraction
        direct = min(daytime_load, generation)
        surplus = max(0, generation - direct)
        remaining_load = max(0, consumption - direct)

        if battery_size_kwh <= 0 or efficiency <= 0:
            charge_input = 0.0
            solar_to_battery = 0.0
            battery_to_load = 0.0
            losses = 0.0
        else:
            days = DAYS_IN_MONTH[index]
            daily_remaining = remaining_load / days
            daily_surplus = surplus / days
            daily_energy_limit = shiftable_battery_capacity * cycles_per_day
            inverter_power = max(0.0, config.battery_inverter_continuous_kw)
            charge_power = min(
                max(0.0, config.battery_charge_power_kw),
                inverter_power,
            )
            discharge_power = min(
                max(0.0, config.battery_max_discharge_kw),
                inverter_power,
            )
            charge_input_daily = min(
                daily_surplus,
                daily_energy_limit / max(efficiency, 0.001),
                charge_power * max(0.0, config.battery_charge_hours_per_day),
            )
            delivered_daily = min(
                daily_remaining,
                charge_input_daily * efficiency,
                discharge_power * max(0.0, config.battery_discharge_hours_per_day),
            )
            battery_to_load = max(0, delivered_daily * days)
            charge_input = min(
                surplus,
                battery_to_load / max(efficiency, 0.001),
            )
            # Stored energy and conversion loss are separate ledger terms.
            solar_to_battery = max(
                0.0,
                charge_input - (charge_input - battery_to_load),
            )
            losses = max(0, charge_input - solar_to_battery)

        residual_solar = max(0, surplus - charge_input)
        if config.export_settlement_rule == ExportSettlementRule.ZERO_EXPORT:
            export = 0.0
            curtailed = residual_solar
        else:
            export = residual_solar
            curtailed = 0.0
        grid_import = max(0, remaining_load - battery_to_load)
        daytime_grid = max(0.0, daytime_load - direct)
        battery_evening = min(evening_load, battery_to_load)
        battery_overnight = min(
            overnight_load,
            max(0.0, battery_to_load - battery_evening),
        )
        evening_grid = max(0.0, evening_load - battery_evening)
        overnight_grid = max(0.0, overnight_load - battery_overnight)
        rows.append(
            MonthlyEnergy(
                month=month,
                consumption_kwh=consumption,
                generation_kwh=generation,
                direct_self_use_kwh=direct,
                solar_to_battery_kwh=solar_to_battery,
                battery_to_load_kwh=battery_to_load,
                battery_losses_kwh=losses,
                export_kwh=export,
                grid_import_kwh=grid_import,
                curtailed_solar_kwh=curtailed,
                change_in_stored_energy_kwh=0.0,
                outage_unserved_energy_kwh=0.0,
                daytime_load_kwh=daytime_load,
                evening_load_kwh=evening_load,
                overnight_load_kwh=overnight_load,
                daytime_grid_import_kwh=daytime_grid,
                evening_grid_import_kwh=evening_grid,
                overnight_grid_import_kwh=overnight_grid,
                battery_to_evening_kwh=battery_evening,
                battery_to_overnight_kwh=battery_overnight,
            )
        )
    return tuple(rows)


def calculate_screening_plan(
    config: PlanConfig,
    pvout_kwh_per_kw_year: float,
    *,
    system_size_kw: float | None = None,
    solar_cost_pkr: float | None = None,
    battery_size_kwh: float | None = None,
    battery_cost_pkr: float | None = None,
    year_energy_cache: dict[int, tuple[MonthlyEnergy, ...]] | None = None,
    year_billing_cache: dict[int, BillingResult] | None = None,
) -> PlanResult:
    size = (
        config.selected_system_size_kw
        if system_size_kw is None
        else float(system_size_kw)
    )
    solar_cost = (
        config.solar_quote_pkr if solar_cost_pkr is None else float(solar_cost_pkr)
    )
    battery_size = (
        config.battery_size_kwh
        if battery_size_kwh is None and config.battery_required
        else float(battery_size_kwh or 0)
    )
    battery_cost = (
        config.battery_total_cost_pkr
        if battery_cost_pkr is None and battery_size > 0
        else float(battery_cost_pkr or 0)
    )

    def energy_for_year(year: int) -> tuple[MonthlyEnergy, ...]:
        if year_energy_cache is not None and year in year_energy_cache:
            return year_energy_cache[year]
        demand_factor = (1 + config.consumption_growth_percent / 100) ** (year - 1)
        future = future_monthly_energy_for_year(config, year)
        current = tuple(
            value * demand_factor for value in config.monthly_consumption_kwh
        )
        consumption = tuple(
            current_value + added
            for current_value, added in zip(current, future, strict=True)
        )
        current_total = sum(current)
        future_total = sum(future)
        future_fractions = future_time_of_use_fractions_for_year(config, year)
        combined_total = current_total + future_total
        time_of_use_fractions = (
            (
                (
                    current_total * config.daytime_energy_fraction
                    + future_total * future_fractions[0]
                )
                / combined_total,
                (
                    current_total * config.evening_energy_fraction
                    + future_total * future_fractions[1]
                )
                / combined_total,
                (
                    current_total * config.overnight_energy_fraction
                    + future_total * future_fractions[2]
                )
                / combined_total,
            )
            if combined_total > 0
            else None
        )
        panel_factor = (1 - config.panel_degradation_percent / 100) ** (year - 1)
        if battery_size <= 0:
            battery_factor = 1.0
        else:
            replacement_year = config.replacements.battery_replacement_year
            replacement_total_cost = (
                config.replacements.battery_replacement_cost_pkr
                + config.replacements.battery_replacement_installation_cost_pkr
                + config.replacements.battery_replacement_disposal_cost_pkr
            )
            valid_replacement = replacement_year > 0 and replacement_total_cost > 0
            battery_age = (
                year - replacement_year
                if valid_replacement and year >= replacement_year
                else year - 1
            )
            replacement_capacity_factor = (
                config.replacements.battery_replacement_capacity_kwh / battery_size
                if valid_replacement
                and year >= replacement_year
                and config.replacements.battery_replacement_capacity_kwh > 0
                else 1.0
            )
            battery_factor = replacement_capacity_factor * (
                1 - config.battery_degradation_percent / 100
            ) ** max(0, battery_age)
        result = calculate_monthly_energy(
            config,
            pvout_kwh_per_kw_year,
            size,
            battery_size,
            consumption_kwh=consumption,
            time_of_use_fractions=time_of_use_fractions,
            pv_capacity_factor=panel_factor,
            battery_capacity_factor=battery_factor,
        )
        if year_energy_cache is not None:
            year_energy_cache[year] = result
        return result

    monthly = energy_for_year(1)
    financial = calculate_financials(
        config,
        monthly,
        solar_cost,
        battery_cost,
        year_energy_factory=energy_for_year,
        year_billing_cache=year_billing_cache,
    )
    generation = sum(row.generation_kwh for row in monthly)
    direct = sum(row.direct_self_use_kwh for row in monthly)
    battery_to_load = sum(row.battery_to_load_kwh for row in monthly)
    battery_losses = sum(row.battery_losses_kwh for row in monthly)
    exported = sum(row.export_kwh for row in monthly)
    grid_import = sum(row.grid_import_kwh for row in monthly)
    export_share = exported / generation * 100 if generation > 0 else 0
    solar_fraction = (
        (direct + battery_to_load) / config.annual_consumption_kwh * 100
        if config.annual_consumption_kwh > 0
        else 0
    )
    grid_dependence = (
        grid_import / config.annual_consumption_kwh * 100
        if config.annual_consumption_kwh > 0
        else 0
    )
    self_consumption = (
        (direct + battery_to_load) / generation * 100 if generation > 0 else 0
    )
    bill_offset = (
        financial.first_year_bill_savings_pkr
        / financial.first_year_bill_before_pkr
        * 100
        if financial.first_year_bill_before_pkr > 0
        else 0
    )
    operational_factor = config.grid_emissions_factor_kg_co2e_per_kwh
    capacity = battery_capacity_state(config, battery_size)
    efficiency = max(0.0, config.battery_efficiency_percent / 100)
    temperature_factor = (
        1
        - max(
            0.0,
            config.battery_temperature_derating_percent,
        )
        / 100
    )
    pv_inverter_kw = max(
        0.0,
        config.pv_inverter_rating_kw or config.inverter_rating_kw,
    )
    unclipped_generation = (
        pvout_kwh_per_kw_year * (1 - config.losses.total_percent / 100) * size
    )

    return PlanResult(
        identifiers=build_identifiers(config, size, battery_size),
        configuration=config,
        system_size_kw=size,
        solar_cost_pkr=solar_cost,
        battery_size_kwh=battery_size,
        battery_cost_pkr=battery_cost,
        upfront_cost_pkr=solar_cost + battery_cost,
        raw_pvout_kwh_per_kw_year=pvout_kwh_per_kw_year,
        delivered_yield_kwh_per_kw_year=(
            pvout_kwh_per_kw_year * (1 - config.losses.total_percent / 100)
        ),
        total_system_loss_percent=config.losses.total_percent,
        monthly_energy=monthly,
        annual_cashflows=financial.annual_cashflows,
        first_year_generation_kwh=generation,
        first_year_direct_self_use_kwh=direct,
        first_year_battery_to_load_kwh=battery_to_load,
        first_year_battery_losses_kwh=battery_losses,
        first_year_export_kwh=exported,
        first_year_grid_import_kwh=grid_import,
        first_year_bill_before_pkr=financial.first_year_bill_before_pkr,
        first_year_bill_after_pkr=financial.first_year_bill_after_pkr,
        first_year_bill_savings_pkr=financial.first_year_bill_savings_pkr,
        export_dependence_percent=export_share,
        bill_coverage_percent=solar_fraction,
        simple_payback_years=financial.simple_payback_years,
        discounted_payback_years=financial.discounted_payback_years,
        cash_npv_pkr=financial.cash_npv_pkr,
        nominal_net_savings_pkr=financial.nominal_net_savings_pkr,
        irr_percent=financial.irr_percent,
        replacement_total_pkr=financial.replacement_total_pkr,
        financing=financial.financing,
        operational_carbon_self_use_tonnes=(
            (direct + battery_to_load) * operational_factor / 1000
        ),
        operational_carbon_export_tonnes=exported * operational_factor / 1000,
        warnings=validate_plan_config(config),
        billing=financial.first_year_billing,
        self_consumption_ratio_percent=self_consumption,
        solar_fraction_percent=solar_fraction,
        grid_dependence_percent=grid_dependence,
        export_share_percent=export_share,
        bill_offset_percent=bill_offset,
        first_year_net_energy_benefit_pkr=(financial.first_year_net_energy_benefit_pkr),
        inverter_rating_kw=config.inverter_rating_kw,
        inverter_surge_rating_kw=config.inverter_surge_rating_kw,
        battery_usable_capacity_kwh=capacity.everyday_usable_kwh,
        pv_inverter_rating_kw=config.pv_inverter_rating_kw,
        battery_inverter_continuous_kw=config.battery_inverter_continuous_kw,
        battery_inverter_surge_kw=config.battery_inverter_surge_kw,
        backup_circuit_continuous_kw=config.backup_circuit_continuous_kw,
        backup_circuit_surge_kw=config.backup_circuit_surge_kw,
        system_architecture=config.system_architecture,
        architecture_cost_pkr=config.architecture_cost_pkr,
        dc_ac_ratio=(size / pv_inverter_kw if pv_inverter_kw > 0 else math.inf),
        pv_clipping_loss_kwh=max(0.0, unclipped_generation - generation),
        battery_nominal_capacity_kwh=capacity.nominal_kwh,
        battery_everyday_usable_capacity_kwh=capacity.everyday_usable_kwh,
        battery_reserved_backup_capacity_kwh=capacity.reserved_backup_kwh,
        battery_outage_start_available_kwh=(
            capacity.outage_start_available_kwh * efficiency * temperature_factor
        ),
        irr_is_ambiguous=financial.irr_is_ambiguous,
        irr_warning=financial.irr_warning,
    )


def energy_balance_error(result: PlanResult) -> float:
    errors = []
    for row in result.monthly_energy:
        errors.append(
            abs(
                row.generation_kwh
                - (
                    row.direct_self_use_kwh
                    + row.solar_to_battery_kwh
                    + row.battery_losses_kwh
                    + row.export_kwh
                    + row.curtailed_solar_kwh
                )
            )
        )
        errors.append(
            abs(
                row.solar_to_battery_kwh
                - (row.battery_to_load_kwh + row.change_in_stored_energy_kwh)
            )
        )
        errors.append(
            abs(
                row.consumption_kwh
                - (
                    row.direct_self_use_kwh
                    + row.battery_to_load_kwh
                    + row.grid_import_kwh
                    + row.outage_unserved_energy_kwh
                )
            )
        )
    return max(errors, default=0.0)


def finite_years(value: float) -> float | None:
    return value if math.isfinite(value) else None
