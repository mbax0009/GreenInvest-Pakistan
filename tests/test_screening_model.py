from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

from greeninvest.core.battery_model import (
    calculate_backup,
    calculate_incremental_battery_finance,
)
from greeninvest.core.models import (
    BackupInputs,
    FinancingAssumptions,
    PlanConfig,
    PurchaseMode,
    ReplacementAssumptions,
)
from greeninvest.core.solar_model import (
    calculate_screening_plan,
    energy_balance_error,
)
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.ui.state import default_plan_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def base_config() -> PlanConfig:
    cities = load_city_data(ROOT / "data" / "city_pvout.csv")
    costs = load_cost_data(ROOT / "data" / "default_costs.csv")
    return default_plan_config(cities, costs)


def plan(
    config: PlanConfig,
    *,
    battery_size: float = 0,
    battery_cost: float = 0,
):
    return calculate_screening_plan(
        config,
        1_550,
        battery_size_kwh=battery_size,
        battery_cost_pkr=battery_cost,
    )


@pytest.mark.parametrize("battery_size", [0.0, 5.0, 15.0])
def test_monthly_energy_balances(base_config: PlanConfig, battery_size: float) -> None:
    result = plan(
        base_config,
        battery_size=battery_size,
        battery_cost=75_000 * battery_size,
    )

    assert energy_balance_error(result) < 1e-7
    for month in result.monthly_energy:
        assert month.export_kwh >= 0
        assert month.battery_losses_kwh >= 0
        assert month.battery_to_load_kwh <= (
            month.consumption_kwh - month.direct_self_use_kwh + 1e-8
        )


def test_battery_discharge_respects_screening_power_and_energy_limits(
    base_config: PlanConfig,
) -> None:
    constrained = replace(
        base_config,
        battery_max_discharge_kw=0.25,
        battery_cycles_per_year=120,
        battery_depth_of_discharge_percent=80,
        battery_reserve_percent=20,
    )
    result = plan(constrained, battery_size=5, battery_cost=300_000)
    usable_capacity = 5 * (0.8 - 0.2)
    daily_cycles = 120 / 365
    days = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

    for row, month_days in zip(result.monthly_energy, days, strict=False):
        assert row.battery_to_load_kwh <= (
            constrained.battery_max_discharge_kw * 4 * month_days + 1e-8
        )
        assert row.battery_to_load_kwh <= (
            usable_capacity * daily_cycles * month_days + 1e-8
        )


def test_zero_battery_reproduces_solar_only(base_config: PlanConfig) -> None:
    solar = plan(base_config)
    zero = plan(
        replace(base_config, battery_required=True),
        battery_size=0,
        battery_cost=0,
    )

    assert zero.cash_npv_pkr == pytest.approx(solar.cash_npv_pkr)
    assert zero.first_year_export_kwh == pytest.approx(solar.first_year_export_kwh)
    assert zero.first_year_grid_import_kwh == pytest.approx(
        solar.first_year_grid_import_kwh
    )


def test_higher_battery_cost_cannot_improve_npv(
    base_config: PlanConfig,
) -> None:
    config = replace(base_config, battery_required=True)
    lower = plan(config, battery_size=5, battery_cost=250_000)
    higher = plan(config, battery_size=5, battery_cost=500_000)

    assert higher.cash_npv_pkr < lower.cash_npv_pkr


def test_zero_discount_npv_identity(base_config: PlanConfig) -> None:
    result = plan(replace(base_config, discount_rate_percent=0))
    expected = (
        sum(row.net_benefit_pkr for row in result.annual_cashflows)
        - result.upfront_cost_pkr
    )

    assert result.cash_npv_pkr == pytest.approx(expected)


def test_discounted_payback_not_shorter_than_simple(
    base_config: PlanConfig,
) -> None:
    result = plan(replace(base_config, discount_rate_percent=12))

    assert math.isinf(result.discounted_payback_years) or (
        result.discounted_payback_years >= result.simple_payback_years
    )


def test_replacement_cost_appears_in_configured_year(
    base_config: PlanConfig,
) -> None:
    replacements = ReplacementAssumptions(
        inverter_replacement_year=7,
        inverter_replacement_cost_pkr=300_000,
        battery_replacement_year=20,
        battery_replacement_cost_pkr=0,
        major_maintenance_year=20,
        major_maintenance_cost_pkr=0,
        replacement_escalation_percent=0,
    )
    result = plan(replace(base_config, replacements=replacements))

    costs_by_year = {row.year: row.replacement_pkr for row in result.annual_cashflows}
    assert costs_by_year[7] == pytest.approx(300_000)
    assert all(cost == 0 for year, cost in costs_by_year.items() if year != 7)


def test_financing_payments_reconcile(base_config: PlanConfig) -> None:
    finance = FinancingAssumptions(
        purchase_mode=PurchaseMode.FINANCING,
        down_payment_pkr=150_000,
        annual_rate_percent=18,
        term_years=5,
        processing_fee_pkr=10_000,
        grace_period_months=3,
        balloon_payment_pkr=50_000,
    )
    result = plan(replace(base_config, financing=finance))
    payment_months = finance.term_years * 12 - finance.grace_period_months
    total_paid = (
        finance.down_payment_pkr
        + finance.processing_fee_pkr
        + result.financing.monthly_instalment_pkr * payment_months
        + finance.balloon_payment_pkr
    )

    assert result.financing.amount_financed_pkr == pytest.approx(
        result.upfront_cost_pkr - finance.down_payment_pkr
    )
    assert result.financing.total_financing_cost_pkr == pytest.approx(
        total_paid - result.upfront_cost_pkr
    )


def test_incremental_battery_npv_identity(base_config: PlanConfig) -> None:
    solar = plan(base_config)
    battery = plan(
        replace(base_config, battery_required=True),
        battery_size=5,
        battery_cost=375_000,
    )
    incremental = battery.cash_npv_pkr - solar.cash_npv_pkr
    metrics = calculate_incremental_battery_finance(solar, battery)

    assert incremental == pytest.approx(battery.cash_npv_pkr - solar.cash_npv_pkr)
    assert metrics.incremental_npv_pkr == pytest.approx(incremental)
    assert math.isinf(metrics.discounted_incremental_payback_years) or (
        metrics.discounted_incremental_payback_years
        >= metrics.simple_incremental_payback_years
    )


def test_backup_checks_both_power_and_energy() -> None:
    result = calculate_backup(
        BackupInputs(
            essential_load_watts=3_000,
            required_hours=4,
            inverter_rating_kw=2,
            battery_size_kwh=20,
            usable_depth_percent=90,
            reserve_percent=10,
            efficiency_percent=90,
            maximum_discharge_kw=2.5,
            available_solar_recharge_kw=2,
            expected_soc_percent=100,
        )
    )

    assert result.battery_energy_sufficient
    assert not result.inverter_power_sufficient
    assert not result.battery_power_sufficient
    assert "fails" in result.verdict.lower()
