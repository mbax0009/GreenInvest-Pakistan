import json
from dataclasses import asdict, replace

import pytest
from fastapi.testclient import TestClient

from greeninvest.api.main import app
from greeninvest.core.billing import billing_balance_error, calculate_billing
from greeninvest.core.identifiers import configuration_hash
from greeninvest.core.models import PlanConfig
from greeninvest.core.validation import validate_plan_config
from greeninvest.services.cost_catalogue_service import load_cost_catalogue
from greeninvest.services.cost_service import estimate_equipment_cost
from greeninvest.services.market_pricing_service import (
    SNAPSHOT_PATH,
    market_catalogue,
    market_price,
    validate_market_selection,
)
from greeninvest.services.saved_plan_service import (
    _frozen_integrity_errors,
    _payload_hash,
    _record_payload_for_hash,
)
from tests.test_consumption_slab_tariff import _energy, _schedule_config


def test_snapshot_all_sources_and_categories():
    data = market_catalogue()
    assert len(data["products"]) >= 800
    assert len({p["id"] for p in data["products"]}) == len(data["products"])
    for kind in ("panel", "battery", "hybrid", "pv_inverter"):
        rows = [p for p in data["products"] if p["kind"] == kind and p["eligible"]]
        assert rows
        assert all(p["rate"] > 0 and p["price_pkr"] > 0 for p in rows)
    assert any(
        not p["eligible"] and "Chemistry" in p["exclusion_reason"]
        for p in data["products"]
    )
    assert {p["source_url"].split("/")[2] for p in data["products"]} == {
        "solarpanelprices.pk",
        "www.solarprice.pk",
    }


@pytest.mark.parametrize(
    ("kind", "size"),
    [("panel", 5000), ("hybrid", 6), ("pv_inverter", 10), ("battery", 5)],
)
def test_five_bands_are_monotonic_and_average_is_bounded(kind, size):
    prices = [
        market_price(
            PlanConfig(equipment_pricing_mode="tier", equipment_price_tier=t),
            kind,
            size,
        ).total_price_pkr
        for t in range(1, 6)
    ]
    assert prices == sorted(prices)
    average = market_price(PlanConfig(equipment_pricing_mode="average"), kind, size)
    assert prices[0] <= average.total_price_pkr <= prices[-1]
    assert average.record_ids and average.effective_date


def test_exact_selected_components_round_up_and_manual_prices_take_priority():
    product = next(
        p
        for p in market_catalogue()["products"]
        if p["kind"] == "battery" and p["eligible"]
    )
    config = PlanConfig(
        equipment_pricing_mode="components", market_battery_id=product["id"]
    )
    price = market_price(config, "battery", product["capacity"] * 1.1)
    assert price.total_price_pkr == pytest.approx(2 * product["price_pkr"])
    manual = market_price(replace(config, manual_battery_rate=40000), "battery", 6)
    assert manual.total_price_pkr == 240000


def test_component_rates_include_installation_and_quotes_stay_exact():
    catalogue = load_cost_catalogue(SNAPSHOT_PATH.with_name("default_costs.csv"))
    config = PlanConfig(
        equipment_pricing_mode="components",
        manual_panel_rate=40,
        manual_pv_inverter_rate=20000,
        manual_battery_rate=50000,
    )
    cost = estimate_equipment_cost(
        config, catalogue, solar_size_kw=5, battery_size_kwh=0, inverter_size_kw=5
    )
    components = dict(cost.components)
    assert components["Solar panels"] == 200000
    assert components["Structure, balance of system and installation"] > 0
    quoted = estimate_equipment_cost(
        replace(config, solar_quote_pkr=777000, inverter_quote_pkr=123000),
        catalogue,
        solar_size_kw=5,
        battery_size_kwh=0,
        inverter_size_kw=5,
        selected=True,
    )
    assert dict(quoted.components)["Quoted solar scope"] == 777000


def test_incompatible_and_stale_choices_rejected_and_legacy_unchanged():
    excluded = next(
        p
        for p in market_catalogue()["products"]
        if p["kind"] == "battery" and not p["eligible"]
    )
    with pytest.raises(ValueError, match="compatible"):
        validate_market_selection(
            PlanConfig(
                equipment_pricing_mode="components", market_battery_id=excluded["id"]
            )
        )
    with pytest.raises(ValueError, match="older"):
        validate_market_selection(
            PlanConfig(equipment_pricing_mode="average", market_snapshot_id="old")
        )
    assert market_price(PlanConfig(), "panel", 5000) is None
    assert any(
        v.level == "error"
        for v in validate_plan_config(
            PlanConfig(additional_charge_pkr_kwh=float("nan"))
        )
    )


def test_adjustments_track_imports_not_original_load_and_ledger_balances():
    config = _schedule_config(
        additional_charge_pkr_kwh=3.5, monthly_surcharge_pkr=100, tax_percent=18
    )
    billing = calculate_billing(config, (_energy(800, 200),))
    row = billing.monthly[0]
    assert row.surcharge_before_pkr == 2900
    assert row.surcharge_after_pkr == 800
    assert row.tax_after_pkr == pytest.approx(
        (row.grid_import_energy_charge_pkr + row.fixed_charge_after_pkr + 800) * 0.18
    )
    assert billing_balance_error(billing) < 1e-8
    base = calculate_billing(_schedule_config(), (_energy(800, 200),))
    zero = calculate_billing(
        _schedule_config(additional_charge_pkr_kwh=0), (_energy(800, 200),)
    )
    assert zero == base


def test_api_pricing_contract_and_invalid_selection():
    client = TestClient(app)
    response = client.get("/api/pricing")
    assert response.status_code == 200
    assert response.json()["snapshot_id"] == market_catalogue()["snapshot_id"]
    response = client.post(
        "/api/calculations/sync", json={"config": {"equipment_pricing_mode": "invalid"}}
    )
    assert response.status_code == 422


def test_pre_update_saved_configuration_keeps_its_original_integrity():
    old = asdict(PlanConfig())
    for key in list(old):
        if (
            key.startswith(("equipment_", "market_", "manual_"))
            or key == "additional_charge_pkr_kwh"
        ):
            old.pop(key)
    # Round-trip enums just as the old saved-plan writer did.
    old = json.loads(json.dumps(old, default=lambda value: value.value))
    costs = {
        "solar_cost_pkr": 500000,
        "battery_cost_pkr": 0,
        "architecture_cost_pkr": 0,
        "upfront_cost_pkr": 500000,
    }
    plan = {**costs, "identifiers": {"configuration_hash": "old-plan-identity"}}
    payload = {
        "exact_plan": plan,
        "exact_configuration": old,
        "calculation_identity": "old-plan-identity",
        "assumption_identity": configuration_hash(old),
        "component_cost_ledger": costs,
        "result_hash": _payload_hash(plan),
    }
    payload["record_integrity_hash"] = _payload_hash(_record_payload_for_hash(payload))
    assert _frozen_integrity_errors(payload) == []
    payload["exact_configuration"]["budget_pkr"] += 1
    assert _frozen_integrity_errors(payload)


def test_runtime_cache_does_not_mix_different_battery_price_choices():
    from greeninvest.services import cost_service
    from greeninvest.services.runtime_optimization import enable_runtime_optimizations

    enable_runtime_optimizations()
    catalogue = load_cost_catalogue(SNAPSHOT_PATH.with_name("default_costs.csv"))
    base = PlanConfig(equipment_pricing_mode="components", manual_battery_rate=40000)
    first = cost_service.estimate_battery_cost(base, catalogue, 5)
    second = cost_service.estimate_battery_cost(
        replace(base, manual_battery_rate=60000), catalogue, 5
    )
    assert first.total_cost_pkr == 200000
    assert second.total_cost_pkr == 300000


def test_summary_matches_full_catalogue_without_serializing_all_products():
    client = TestClient(app)
    full = client.get("/api/pricing")
    summary = client.get("/api/pricing?summary=true")
    assert summary.status_code == 200
    assert summary.json() == {
        key: full.json()[key] for key in ("observed_at", "snapshot_id", "tiers")
    }
    assert len(summary.content) < len(full.content) / 100
