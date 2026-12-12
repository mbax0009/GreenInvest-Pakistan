from __future__ import annotations

import math

import pytest

from calculator import SolarProjectInput, calculate_solar_project


def lahore_project(**overrides: object) -> SolarProjectInput:
    values: dict[str, object] = {
        "city": "Lahore",
        "province": "Punjab",
        "system_size_kw": 5,
        "pvout_kwh_per_kw_year": 1550,
        "self_consumption_case": "Medium",
        "monthly_consumption_kwh": 600,
        "total_installation_cost_pkr": 550_000,
        "import_tariff_pkr_kwh": 55,
        "export_rate_pkr_kwh": 11,
    }
    values.update(overrides)
    return SolarProjectInput(**values)


def test_solar_only_reference_result_is_stable() -> None:
    result = calculate_solar_project(lahore_project())

    assert result.first_year_generation_kwh == pytest.approx(7_750)
    assert result.first_year_direct_self_consumed_kwh == pytest.approx(4_650)
    assert result.first_year_exported_kwh == pytest.approx(3_100)
    assert result.first_year_net_benefit_pkr == pytest.approx(284_350)
    assert result.payback_years == pytest.approx(1.9390219007902947)
    assert result.npv_pkr == pytest.approx(2_229_145.736899203)
    assert result.final_viability_score == 75


def test_annual_battery_reference_result_is_stable() -> None:
    result = calculate_solar_project(
        lahore_project(
            battery_enabled=True,
            battery_size_kwh=5,
            battery_cost_pkr_per_kwh=75_000,
        )
    )

    assert result.first_year_solar_used_to_charge_battery_kwh == pytest.approx(
        1_333.3333333333333
    )
    assert result.first_year_battery_discharge_to_load_kwh == pytest.approx(1_200)
    assert result.first_year_battery_losses_kwh == pytest.approx(133.33333333333326)
    assert result.first_year_exported_kwh == pytest.approx(1_766.6666666666667)
    assert result.payback_years == pytest.approx(2.7743070740830853)
    assert result.npv_pkr == pytest.approx(2_323_658.865887833)


@pytest.mark.parametrize("battery_size", [0, 5])
def test_annual_energy_balance_is_preserved(battery_size: float) -> None:
    result = calculate_solar_project(
        lahore_project(
            battery_enabled=battery_size > 0,
            battery_size_kwh=battery_size,
            battery_cost_pkr_per_kwh=75_000 if battery_size > 0 else None,
        )
    )

    for row in result.annual_cashflows:
        assert row["generation_kwh"] == pytest.approx(
            row["direct_self_consumed_kwh"]
            + row["solar_used_to_charge_battery_kwh"]
            + row["exported_kwh"],
            abs=1e-7,
        )
        assert row["solar_used_to_charge_battery_kwh"] == pytest.approx(
            row["battery_discharge_to_load_kwh"] + row["battery_losses_kwh"],
            abs=1e-7,
        )
        assert row["exported_kwh"] >= 0
        assert row["battery_losses_kwh"] >= 0


def test_zero_size_battery_reproduces_solar_only_case() -> None:
    solar = calculate_solar_project(lahore_project())
    zero_battery = calculate_solar_project(
        lahore_project(battery_enabled=True, battery_size_kwh=0)
    )

    assert zero_battery.npv_pkr == pytest.approx(solar.npv_pkr)
    assert zero_battery.first_year_exported_kwh == pytest.approx(
        solar.first_year_exported_kwh
    )
    assert zero_battery.first_year_self_consumed_kwh == pytest.approx(
        solar.first_year_self_consumed_kwh
    )


def test_higher_battery_cost_does_not_improve_npv() -> None:
    lower_cost = calculate_solar_project(
        lahore_project(
            battery_enabled=True,
            battery_size_kwh=5,
            battery_cost_pkr_per_kwh=60_000,
        )
    )
    higher_cost = calculate_solar_project(
        lahore_project(
            battery_enabled=True,
            battery_size_kwh=5,
            battery_cost_pkr_per_kwh=100_000,
        )
    )

    assert higher_cost.npv_pkr < lower_cost.npv_pkr


def test_zero_discount_npv_matches_net_benefits_less_initial_cost() -> None:
    result = calculate_solar_project(lahore_project(discount_rate_percent=0))
    expected = (
        sum(row["net_benefit_pkr"] for row in result.annual_cashflows)
        - result.total_project_cost_pkr
    )

    assert result.npv_pkr == pytest.approx(expected)


def test_discounted_payback_is_not_shorter_than_simple_payback() -> None:
    result = calculate_solar_project(lahore_project(discount_rate_percent=10))

    assert math.isinf(result.discounted_payback_years) or (
        result.discounted_payback_years >= result.payback_years
    )
