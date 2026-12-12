from __future__ import annotations

from dataclasses import replace

import pytest

from greeninvest.config.tariffs import (
    ILLUSTRATIVE_TARIFF,
    PAKISTAN_CONSUMPTION_SLAB_VERSION,
    residential_energy_charge,
)
from greeninvest.core import finance_engine
from greeninvest.core.billing import calculate_billing
from greeninvest.core.finance import calculate_financials  # noqa: F401
from greeninvest.core.models import MonthlyEnergy, PlanConfig


def _month(units: float) -> tuple[MonthlyEnergy, ...]:
    return (
        MonthlyEnergy(
            month="Test month",
            consumption_kwh=units,
            generation_kwh=0.0,
            direct_self_use_kwh=0.0,
            solar_to_battery_kwh=0.0,
            battery_to_load_kwh=0.0,
            battery_losses_kwh=0.0,
            export_kwh=0.0,
            grid_import_kwh=units,
        ),
    )


def test_direct_rate_change_remains_a_flat_custom_rate() -> None:
    config = PlanConfig(
        tariff_version=PAKISTAN_CONSUMPTION_SLAB_VERSION,
        import_tariff_pkr_kwh=10.0,
        fixed_monthly_charge_pkr=0.0,
    )
    row = calculate_billing(config, _month(100.0)).monthly[0]
    assert row.grid_import_energy_charge_pkr == pytest.approx(1_000.0)
    assert row.fixed_charge_after_pkr == 0.0


def test_lifecycle_rate_escalation_preserves_the_slab_shape() -> None:
    multiplier = 1.05
    config = PlanConfig(
        tariff_version=PAKISTAN_CONSUMPTION_SLAB_VERSION,
        import_tariff_pkr_kwh=(ILLUSTRATIVE_TARIFF.import_tariff_pkr_kwh * multiplier),
        fixed_monthly_charge_pkr=0.0,
    )
    row = finance_engine.calculate_billing(config, _month(100.0)).monthly[0]
    assert row.grid_import_energy_charge_pkr == pytest.approx(
        residential_energy_charge(100.0) * multiplier
    )
    assert row.fixed_charge_after_pkr == 75.0


def test_manual_override_stays_flat_even_inside_lifecycle_finance() -> None:
    config = replace(
        PlanConfig(tariff_version=PAKISTAN_CONSUMPTION_SLAB_VERSION),
        tariff_manual_override=True,
        import_tariff_pkr_kwh=50.0,
        fixed_monthly_charge_pkr=500.0,
    )
    row = finance_engine.calculate_billing(config, _month(100.0)).monthly[0]
    assert row.grid_import_energy_charge_pkr == pytest.approx(5_000.0)
    assert row.fixed_charge_after_pkr == 500.0
