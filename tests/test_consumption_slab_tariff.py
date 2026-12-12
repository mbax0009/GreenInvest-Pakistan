from __future__ import annotations

from dataclasses import replace

import pytest

from greeninvest.config.tariffs import (
    ILLUSTRATIVE_TARIFF,
    PAKISTAN_CONSUMPTION_SLAB_VERSION,
    consumption_slab,
    residential_energy_charge,
    tariff_disclosure,
)
from greeninvest.core.billing import billing_balance_error, calculate_billing
from greeninvest.core.models import CustomerType, MonthlyEnergy, PlanConfig


def _energy(
    load_kwh: float,
    grid_import_kwh: float | None = None,
    *,
    peak_share: float = 0.35,
) -> MonthlyEnergy:
    grid = load_kwh if grid_import_kwh is None else grid_import_kwh
    return MonthlyEnergy(
        month="Test month",
        consumption_kwh=load_kwh,
        generation_kwh=max(0.0, load_kwh - grid),
        direct_self_use_kwh=max(0.0, load_kwh - grid),
        solar_to_battery_kwh=0.0,
        battery_to_load_kwh=0.0,
        battery_losses_kwh=0.0,
        export_kwh=0.0,
        grid_import_kwh=grid,
        evening_load_kwh=load_kwh * peak_share,
        evening_grid_import_kwh=grid * peak_share,
    )


def _schedule_config(**changes) -> PlanConfig:
    base = PlanConfig(
        tariff_version=PAKISTAN_CONSUMPTION_SLAB_VERSION,
        import_tariff_pkr_kwh=ILLUSTRATIVE_TARIFF.import_tariff_pkr_kwh,
        fixed_monthly_charge_pkr=0.0,
        tariff_manual_override=False,
        tax_percent=0.0,
        monthly_surcharge_pkr=0.0,
        minimum_monthly_bill_pkr=0.0,
    )
    return replace(base, **changes)


@pytest.mark.parametrize(
    ("units", "rate"),
    (
        (0.0, 3.95),
        (50.0, 3.95),
        (50.01, 7.74),
        (100.0, 7.74),
        (100.01, 9.82),
        (200.0, 9.82),
        (200.01, 14.37),
        (300.01, 16.29),
        (400.01, 20.88),
        (500.01, 25.43),
        (600.01, 38.41),
        (700.01, 47.69),
    ),
)
def test_residential_band_boundaries(units: float, rate: float) -> None:
    assert consumption_slab(units).base_rate_pkr_kwh == pytest.approx(rate)


def test_residential_energy_is_progressive_and_uses_phase_fixed_charge() -> None:
    expected_100 = 50 * 3.95 + 50 * 7.74
    expected_250 = expected_100 + 100 * 9.82 + 50 * 14.37
    assert residential_energy_charge(100) == pytest.approx(expected_100)
    assert residential_energy_charge(250) == pytest.approx(expected_250)

    single = calculate_billing(_schedule_config(), (_energy(250),)).monthly[0]
    three = calculate_billing(
        _schedule_config(residential_connection_phase="Three-phase"),
        (_energy(250),),
    ).monthly[0]
    assert single.grid_import_energy_charge_pkr == pytest.approx(expected_250)
    assert single.fixed_charge_after_pkr == 75.0
    assert three.fixed_charge_after_pkr == 150.0
    assert (
        billing_balance_error(calculate_billing(_schedule_config(), (_energy(250),)))
        < 1e-8
    )


def test_solar_recalculates_progressive_residential_grid_energy() -> None:
    result = calculate_billing(_schedule_config(), (_energy(650.0, 180.0),))
    row = result.monthly[0]
    assert row.baseline_energy_charge_pkr == pytest.approx(
        residential_energy_charge(650)
    )
    assert row.grid_import_energy_charge_pkr == pytest.approx(
        residential_energy_charge(180)
    )
    assert row.fixed_charge_before_pkr == 75.0
    assert row.fixed_charge_after_pkr == 75.0


def test_commercial_categories_use_connected_load_tou_and_fixed_charge() -> None:
    small = calculate_billing(
        _schedule_config(customer_type=CustomerType.COMMERCIAL, connection_load_kw=2.0),
        (_energy(100.0),),
    ).monthly[0]
    assert small.grid_import_energy_charge_pkr == pytest.approx(100 * 27.50)
    assert small.fixed_charge_after_pkr == pytest.approx(2 * 300)

    medium = calculate_billing(
        _schedule_config(customer_type=CustomerType.COMMERCIAL, connection_load_kw=5.0),
        (_energy(100.0, peak_share=0.35),),
    ).monthly[0]
    assert medium.grid_import_energy_charge_pkr == pytest.approx(
        100 * (0.35 * 31.25 + 0.65 * 25.75)
    )
    assert medium.fixed_charge_after_pkr == pytest.approx(5 * 360)

    large = calculate_billing(
        _schedule_config(
            customer_type=CustomerType.COMMERCIAL, connection_load_kw=12.0
        ),
        (_energy(100.0, peak_share=0.20),),
    ).monthly[0]
    assert large.grid_import_energy_charge_pkr == pytest.approx(
        100 * (0.20 * 33.25 + 0.80 * 24.50)
    )
    assert large.fixed_charge_after_pkr == pytest.approx(12 * 380)


def test_industrial_regular_and_tou_paths() -> None:
    regular = calculate_billing(
        _schedule_config(
            customer_type=CustomerType.INDUSTRIAL,
            connection_load_kw=40.0,
            industrial_time_of_use_meter=False,
        ),
        (_energy(100.0),),
    ).monthly[0]
    assert regular.grid_import_energy_charge_pkr == pytest.approx(100 * 34.33)
    assert regular.fixed_charge_after_pkr == pytest.approx(40 * 500)

    tou = calculate_billing(
        _schedule_config(
            customer_type=CustomerType.INDUSTRIAL,
            connection_load_kw=60.0,
            industrial_time_of_use_meter=True,
        ),
        (_energy(100.0, peak_share=0.25),),
    ).monthly[0]
    assert tou.grid_import_energy_charge_pkr == pytest.approx(
        100 * (0.25 * 37.83 + 0.75 * 32.12)
    )
    assert tou.fixed_charge_after_pkr == pytest.approx(60 * 600)


def test_manual_bill_rates_override_every_supplied_category() -> None:
    config = _schedule_config(
        customer_type=CustomerType.INDUSTRIAL,
        tariff_manual_override=True,
        import_tariff_pkr_kwh=50.0,
        fixed_monthly_charge_pkr=500.0,
    )
    row = calculate_billing(config, (_energy(900.0),)).monthly[0]
    assert row.grid_import_energy_charge_pkr == pytest.approx(45_000.0)
    assert row.fixed_charge_after_pkr == pytest.approx(500.0)


def test_consumer_disclosure_names_variable_bill_items() -> None:
    disclosure = tariff_disclosure(False).casefold()
    for phrase in (
        "taxes",
        "fuel",
        "quarterly adjustments",
        "duties",
        "surcharges",
        "meter or service charges",
        "arrears",
        "excluded unless you enter them",
    ):
        assert phrase in disclosure


def test_agriculture_is_not_a_supported_customer_type() -> None:
    assert all("agric" not in member.value.casefold() for member in CustomerType)
