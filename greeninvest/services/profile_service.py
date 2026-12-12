from __future__ import annotations

from dataclasses import replace

from greeninvest.services import profile_service_engine as _engine


def seasonal_values(customer_type: str, average_monthly: float) -> tuple[float, ...]:
    return _engine.seasonal_values(customer_type, average_monthly)


def default_plan_config(city_data, cost_data):
    """Build the consumer default with neutral manual-tariff input fields."""

    return replace(
        _engine.default_plan_config(city_data, cost_data),
        fixed_monthly_charge_pkr=0.0,
    )


__all__ = ["default_plan_config", "seasonal_values"]
