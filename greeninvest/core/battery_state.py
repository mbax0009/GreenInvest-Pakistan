from __future__ import annotations

from dataclasses import dataclass

from greeninvest.core.models import PlanConfig


@dataclass(frozen=True)
class BatteryCapacityState:
    nominal_kwh: float
    maximum_soc_percent: float
    minimum_soc_percent: float
    routine_reserve_soc_percent: float
    everyday_usable_kwh: float
    reserved_backup_kwh: float
    outage_start_available_kwh: float


def battery_capacity_state(
    config: PlanConfig,
    nominal_kwh: float,
    *,
    capacity_factor: float = 1.0,
    starting_soc_percent: float | None = None,
) -> BatteryCapacityState:
    """Apply distinct SOC, DoD, and backup-reserve boundaries.

    Depth of discharge establishes the lowest allowed SOC. The backup reserve
    is a routine-cycling floor, not energy that disappears during an outage.
    """
    nominal = max(0.0, nominal_kwh) * max(0.0, capacity_factor)
    maximum_soc = min(100.0, max(0.0, config.battery_maximum_soc_percent))
    dod_minimum = 100.0 - min(
        100.0,
        max(0.0, config.battery_depth_of_discharge_percent),
    )
    minimum_soc = min(
        maximum_soc,
        max(0.0, config.battery_minimum_soc_percent, dod_minimum),
    )
    reserve_soc = min(
        maximum_soc,
        max(minimum_soc, config.battery_reserve_percent),
    )
    outage_start = min(
        maximum_soc,
        max(
            minimum_soc,
            config.expected_outage_soc_percent
            if starting_soc_percent is None
            else starting_soc_percent,
        ),
    )
    everyday = nominal * (maximum_soc - reserve_soc) / 100
    reserved = nominal * (reserve_soc - minimum_soc) / 100
    outage = nominal * (outage_start - minimum_soc) / 100
    return BatteryCapacityState(
        nominal_kwh=nominal,
        maximum_soc_percent=maximum_soc,
        minimum_soc_percent=minimum_soc,
        routine_reserve_soc_percent=reserve_soc,
        everyday_usable_kwh=everyday,
        reserved_backup_kwh=reserved,
        outage_start_available_kwh=outage,
    )


__all__ = ["BatteryCapacityState", "battery_capacity_state"]
