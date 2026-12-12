from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from calculator import SELF_CONSUMPTION_CASES
from greeninvest.core.identifiers import configuration_hash
from greeninvest.core.models import PlanConfig
from greeninvest.core.validation import validate_plan_config
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.ui.state import default_plan_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def base_config() -> PlanConfig:
    return default_plan_config(
        load_city_data(ROOT / "data" / "city_pvout.csv"),
        load_cost_data(ROOT / "data" / "default_costs.csv"),
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("city", "Karachi"),
        ("monthly_consumption_kwh", (700.0,) * 12),
        ("selected_system_size_kw", 7.0),
        ("solar_quote_pkr", 900_000.0),
        ("battery_total_cost_pkr", 500_000.0),
        ("import_tariff_pkr_kwh", 70.0),
        ("export_rate_pkr_kwh", 0.0),
        ("discount_rate_percent", 15.0),
        ("tariff_escalation_percent", 2.0),
        ("analysis_years", 20),
        ("panel_degradation_percent", 1.0),
    ],
)
def test_important_assumption_changes_hash(
    base_config: PlanConfig, field: str, value: object
) -> None:
    changed = replace(base_config, **{field: value})

    assert configuration_hash(changed) != configuration_hash(base_config)


def test_hash_is_deterministic_for_same_configuration(
    base_config: PlanConfig,
) -> None:
    assert configuration_hash(base_config) == configuration_hash(replace(base_config))


def test_legacy_sensitivity_cases_use_valid_shared_values() -> None:
    assert SELF_CONSUMPTION_CASES == ("Low", "Medium", "High", "Max")


def test_validation_returns_structured_errors_and_warnings(
    base_config: PlanConfig,
) -> None:
    invalid = replace(
        base_config,
        battery_size_kwh=-1,
        battery_efficiency_percent=0,
        battery_cycles_per_year=-5,
        export_rate_pkr_kwh=100,
        import_tariff_pkr_kwh=50,
    )
    messages = validate_plan_config(invalid)
    codes = {message.code for message in messages}

    assert "battery.size" in codes
    assert "battery.battery_efficiency_percent" in codes
    assert "battery.cycles" in codes
    assert "tariff.export_above_import" in codes
    assert all(message.response for message in messages)


def test_impossible_escalation_is_an_error(base_config: PlanConfig) -> None:
    messages = validate_plan_config(
        replace(base_config, tariff_escalation_percent=-100)
    )

    assert any(
        message.code == "finance.tariff_escalation_percent" and message.level == "error"
        for message in messages
    )
