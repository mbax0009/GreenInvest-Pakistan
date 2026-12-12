from __future__ import annotations

from greeninvest.core.battery_model import calculate_backup
from greeninvest.core.models import BackupInputs, BackupResult, CriticalAppliance


def aggregate_critical_load(
    appliances: tuple[CriticalAppliance, ...],
) -> tuple[float, float, float]:
    continuous_watts = 0.0
    largest_incremental_surge = 0.0
    required_hours = 0.0
    for appliance in appliances:
        if not appliance.mandatory:
            continue
        coincidence = min(
            1.0,
            max(0.0, appliance.simultaneous_use_percent / 100),
        )
        running = (
            max(0, appliance.quantity) * max(0.0, appliance.running_watts) * coincidence
        )
        continuous_watts += running
        incremental_surge = max(
            0.0,
            appliance.surge_watts - appliance.running_watts,
        )
        largest_incremental_surge = max(
            largest_incremental_surge,
            incremental_surge,
        )
        required_hours = max(required_hours, appliance.required_hours)
    surge_watts = continuous_watts + largest_incremental_surge
    return continuous_watts / 1000, surge_watts / 1000, required_hours


def practical_capacity_range(required_nominal_kwh: float) -> tuple[float, float]:
    lower = max(0.0, 10 * round(required_nominal_kwh / 10))
    return (lower, lower + 10 if lower > 0 else 0.0)


__all__ = [
    "BackupInputs",
    "BackupResult",
    "CriticalAppliance",
    "aggregate_critical_load",
    "calculate_backup",
    "practical_capacity_range",
]
