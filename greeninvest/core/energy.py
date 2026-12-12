from __future__ import annotations

from greeninvest.core.models import MonthlyEnergy
from greeninvest.core.solar_model import calculate_monthly_energy


def generation_balance_error(row: MonthlyEnergy) -> float:
    return abs(
        row.generation_kwh
        - (
            row.direct_solar_use_kwh
            + row.battery_charge_input_kwh
            + row.export_kwh
            + row.curtailed_solar_kwh
        )
    )


def battery_balance_error(row: MonthlyEnergy) -> float:
    return abs(
        row.battery_charge_input_kwh
        - (
            row.battery_to_load_kwh
            + row.battery_losses_kwh
            + row.change_in_stored_energy_kwh
        )
    )


def load_balance_error(row: MonthlyEnergy) -> float:
    return abs(
        row.load_kwh
        - (
            row.direct_solar_use_kwh
            + row.battery_to_load_kwh
            + row.grid_import_kwh
            + row.outage_unserved_energy_kwh
        )
    )


def ledger_balance_error(rows: tuple[MonthlyEnergy, ...]) -> float:
    return max(
        (
            max(
                generation_balance_error(row),
                battery_balance_error(row),
                load_balance_error(row),
            )
            for row in rows
        ),
        default=0.0,
    )


__all__ = [
    "battery_balance_error",
    "calculate_monthly_energy",
    "generation_balance_error",
    "ledger_balance_error",
    "load_balance_error",
]
