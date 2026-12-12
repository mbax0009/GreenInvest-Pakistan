from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from greeninvest.core.models import (
    BatteryPurpose,
    CustomerType,
    RequirementMode,
)
from greeninvest.core.validation import validate_plan_config
from greeninvest.services.candidate_service import (
    battery_candidate_sizes,
    inverter_candidate_sizes,
    solar_candidate_sizes,
)
from greeninvest.services.cost_service import (
    estimate_battery_cost,
    estimate_equipment_cost,
    estimate_solar_cost,
)
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.services.profile_service import default_plan_config
from greeninvest.services.scenario_service import build_analysis_bundle

ROOT = Path(__file__).resolve().parents[1]


def _large_industrial_config():
    cities = load_city_data(ROOT / "data" / "city_pvout.csv")
    costs = load_cost_data(ROOT / "data" / "default_costs.csv")
    config = replace(
        default_plan_config(cities, costs),
        customer_type=CustomerType.INDUSTRIAL,
        connection_load_kw=4_000,
        monthly_consumption_kwh=(400_000.0,) * 12,
        quick_monthly_consumption_kwh=(400_000.0,) * 12,
        current_average_monthly_bill_pkr=18_000_000,
        budget_pkr=5_000_000_000,
        budget_requirement_mode=RequirementMode.PREFERENCE,
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL_AND_BACKUP,
        backup_requirement_mode=RequirementMode.PREFERENCE,
        critical_load_kw=3_200,
        critical_surge_load_kw=4_500,
        backup_hours_required=4,
    )
    return cities, costs, config


def test_large_industrial_candidate_grid_is_bounded_and_contextual() -> None:
    _, costs, config = _large_industrial_config()
    solar = solar_candidate_sizes(config, costs, load_match_kw=3_720)
    batteries = battery_candidate_sizes(config)
    inverters = inverter_candidate_sizes(config)

    assert 4_000 in solar
    assert max(solar) == 4_000
    assert 28_000 in batteries or 28_500 in batteries
    assert max(batteries) == 100_000
    assert 4_000 in inverters
    assert max(inverters) == 6_000
    assert len(solar) * len(batteries) * len(inverters) < 5_000


def test_scaled_prices_apply_restrained_volume_savings() -> None:
    _, costs, config = _large_industrial_config()
    small = estimate_equipment_cost(
        config,
        costs,
        solar_size_kw=100,
        battery_size_kwh=0,
        inverter_size_kw=100,
    )
    large = estimate_equipment_cost(
        config,
        costs,
        solar_size_kw=4_000,
        battery_size_kwh=0,
        inverter_size_kw=4_000,
    )
    assert small.priced and large.priced
    assert small.total_cost_pkr is not None and large.total_cost_pkr is not None
    small_per_kw = small.total_cost_pkr / 100
    large_per_kw = large.total_cost_pkr / 4_000
    assert small_per_kw * 0.65 <= large_per_kw <= small_per_kw * 0.95

    battery_32 = estimate_battery_cost(config, costs, 32)
    battery_100mwh = estimate_battery_cost(config, costs, 100_000)
    assert battery_32.total_cost_pkr is not None
    assert battery_100mwh.total_cost_pkr is not None
    small_per_kwh = battery_32.total_cost_pkr / 32
    large_per_kwh = battery_100mwh.total_cost_pkr / 100_000
    assert small_per_kwh * 0.65 <= large_per_kwh <= small_per_kwh * 0.85

    boundary_sizes = (100, 101, 250, 251, 500, 501, 1_000, 1_001, 2_000, 2_001, 4_000)
    boundary_totals = [
        estimate_solar_cost(config, costs, size).total_cost_pkr
        for size in boundary_sizes
    ]
    assert all(total is not None for total in boundary_totals)
    assert boundary_totals == sorted(boundary_totals)


def test_four_megawatt_case_completes_with_a_priced_plan() -> None:
    cities, costs, config = _large_industrial_config()
    bundle = build_analysis_bundle(config, cities, costs)
    primary = bundle.plan_contract.primary_display_plan

    assert primary is not None
    assert 0 < primary.system_size_kw <= 4_000
    assert 0 <= primary.battery_size_kwh <= 100_000
    assert 0 < primary.inverter_rating_kw <= 6_000
    assert primary.upfront_cost_pkr > 0
    assert bundle.candidate_counts.naive_combinations < 5_000
    assert bundle.candidate_counts.unpriced_candidates == 0


def test_published_screening_limits_are_enforced_for_exact_quotes() -> None:
    _, _, config = _large_industrial_config()
    invalid = replace(
        config,
        selected_system_size_kw=4_001,
        battery_size_kwh=100_001,
        inverter_rating_kw=6_001,
    )
    codes = {message.code for message in validate_plan_config(invalid)}

    assert "solar.screening_ceiling" in codes
    assert "battery.screening_ceiling" in codes
    assert "inverter.screening_ceiling" in codes
