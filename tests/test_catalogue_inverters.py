from dataclasses import replace

import pytest

from greeninvest.core import inverter_catalogue as catalogue
from greeninvest.core.equipment_catalogue import SNAPSHOT_PATH, market_catalogue
from greeninvest.core.inverter_catalogue import inverter_for_config, select_inverter
from greeninvest.core.models import PlanConfig, SystemArchitecture
from greeninvest.core.solar_model import calculate_screening_plan
from greeninvest.services.architecture_service import configure_inverter_architecture
from greeninvest.services.cost_catalogue_service import load_cost_catalogue
from greeninvest.services.cost_service import estimate_equipment_cost
from greeninvest.services.inverter_sizing_service import inverter_sizing_evidence
from greeninvest.services.market_pricing_service import (
    market_price,
    validate_market_selection,
)


@pytest.mark.parametrize(
    "kind, duty, capacity",
    [
        ("pv_inverter", 7, 8),
        ("pv_inverter", 10.2, 10.2),
        ("pv_inverter", 42, 50),
        ("hybrid", 6.6, 6.6),
        ("hybrid", 8.5, 8.5),
        ("hybrid", 9, 9.2),
        ("hybrid", 18, 18),
    ],
)
def test_real_model_capacity_source_and_whole_unit_price(kind, duty, capacity):
    selected = select_inverter(duty, kind)
    product = next(
        p for p in market_catalogue()["products"] if p["id"] == selected.product_id
    )
    assert selected.capacity_kw == capacity == product["capacity"]
    assert selected.units == 1
    assert selected.product_name == product["name"]
    assert selected.source_url == product["source_url"]
    assert selected.total_price_pkr == product["price_pkr"]
    assert not selected.extrapolated


def test_large_bank_uses_real_units_and_prices_not_synthetic_ratings():
    selected = select_inverter(4000)
    assert selected.units == 16
    assert selected.unit_capacity_kw == 253
    assert selected.capacity_kw == 4048
    assert selected.total_price_pkr == selected.units * selected.unit_price_pkr
    assert selected.method == "LISTED_BANK"
    assert "manufacturer support" in selected.explanation


def test_unmatched_small_pv_is_explicit_extrapolation_only_after_catalogue_search():
    selected = select_inverter(1)
    price = market_price(PlanConfig(equipment_pricing_mode="average"), "pv_inverter", 1)
    assert selected.capacity_kw == 1
    assert selected.product_id is None and selected.units is None
    assert selected.extrapolated
    reference = next(
        p
        for p in market_catalogue()["products"]
        if p["id"] == selected.reference_product_id
    )
    assert reference["capacity"] == 5
    assert selected.total_price_pkr == reference["price_pkr"] / 5
    assert price.total_price_pkr == selected.total_price_pkr
    assert price.confidence == "Low" and price.extrapolated
    assert price.pricing_method == "EXTRAPOLATED_REFERENCE"
    assert select_inverter(4).capacity_kw == 5
    assert not select_inverter(4).extrapolated


def test_phase_and_unsupported_output_are_not_silently_selected():
    three = select_inverter(18, "hybrid", "Three-phase")
    single = select_inverter(18, "hybrid", "Single-phase")
    assert three.capacity_kw == 18
    assert three.phase == "Three-phase"
    assert single.capacity_kw == 20
    assert single.phase != "Three-phase"
    unsuitable = next(
        p
        for p in market_catalogue()["products"]
        if "simulated sine" in p["name"].lower()
    )
    assert not unsuitable["eligible"]
    with pytest.raises(ValueError, match="compatible"):
        validate_market_selection(
            PlanConfig(
                equipment_pricing_mode="components", market_hybrid_id=three.product_id
            )
        )
    with pytest.raises(ValueError, match="compatible"):
        validate_market_selection(
            PlanConfig(
                equipment_pricing_mode="components", market_hybrid_id=unsuitable["id"]
            )
        )


@pytest.mark.parametrize(
    "mode, tier", [("average", 3), *[("tier", n) for n in range(1, 6)]]
)
def test_automatic_price_modes_charge_a_real_listing(mode, tier):
    config = PlanConfig(equipment_pricing_mode=mode, equipment_price_tier=tier)
    selection = inverter_for_config(config, "hybrid", 6)
    price = market_price(config, "hybrid", 6)
    assert price.record_ids == (selection.product_id,)
    assert (
        price.total_price_pkr == selection.total_price_pkr == selection.unit_price_pkr
    )
    assert price.requested_size == selection.capacity_kw


@pytest.mark.parametrize("pinned", [False, True])
def test_selection_is_identical_in_capacity_cost_and_report(pinned):
    config = PlanConfig(
        equipment_pricing_mode="average",
        system_architecture=SystemArchitecture.SINGLE_HYBRID,
    )
    if pinned:
        model = select_inverter(6, "hybrid", "Single-phase")
        config = replace(
            config,
            equipment_pricing_mode="components",
            market_hybrid_id=model.product_id,
        )
    config = configure_inverter_architecture(
        config, solar_size_kw=7, battery_size_kwh=17.5, battery_inverter_kw=6
    )
    costs = estimate_equipment_cost(
        config,
        load_cost_catalogue(SNAPSHOT_PATH.with_name("default_costs.csv")),
        solar_size_kw=7,
        battery_size_kwh=17.5,
        inverter_size_kw=config.inverter_rating_kw,
    )
    plan = calculate_screening_plan(
        config, pvout_kwh_per_kw_year=1500, system_size_kw=7, battery_size_kwh=17.5
    )
    equipment = inverter_sizing_evidence(plan)["equipment"]
    assert len(equipment) == 1
    inverter_price = next(
        p for p in costs.price_evidence if p.equipment_type == "single_hybrid"
    )
    assert (
        equipment[0]["capacity_kw"]
        == inverter_price.requested_size
        == plan.pv_inverter_rating_kw
    )
    assert equipment[0]["total_price_pkr"] == inverter_price.total_price_pkr
    assert inverter_price.record_ids == (equipment[0]["product_id"],)
    assert equipment[0]["units"] == (2 if pinned else 1)
    assert plan.pv_inverter_rating_kw == (12 if pinned else 8)


def test_hybrid_uses_its_own_listed_ratings_without_pv_pre_rounding():
    config = configure_inverter_architecture(
        PlanConfig(system_architecture=SystemArchitecture.SINGLE_HYBRID),
        solar_size_kw=6.5,
        battery_size_kwh=10,
        battery_inverter_kw=5,
    )
    assert config.pv_inverter_rating_kw == config.battery_inverter_continuous_kw == 6.5


def test_no_reference_remains_unpriced_instead_of_fabricating_a_model(monkeypatch):
    catalogue.select_inverter.cache_clear()
    try:
        monkeypatch.setattr(catalogue, "inverter_listings", lambda *args: ())
        selected = catalogue.select_inverter(7)
        assert selected.method == "UNPRICED"
        assert selected.total_price_pkr is None
        assert selected.product_id is None and selected.source_url is None
    finally:
        catalogue.select_inverter.cache_clear()


def test_search_keeps_exact_power_boundaries_without_expanding_every_catalogue_rating():
    from greeninvest.services.candidate_service import inverter_candidate_sizes

    config = PlanConfig(critical_load_kw=5.28, critical_surge_load_kw=0)
    sizes = inverter_candidate_sizes(config)
    assert 6.6 in sizes  # Exact protected-load duty survives sampled search anchors.
    assert len(sizes) <= 12
    assert set(sizes).issubset(
        catalogue.listed_inverter_ratings("hybrid", "Single-phase")
    )


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Hybrid inverter 6.6KW PV 10560W", 6.6),
        ("Inverex Veyron II 3200 Watt 24V MPPT Solar Inverter", 3.2),
        ("Ziewnic Max 1.7kva PV 2500 MPPT Pure SineWave Hybrid Inverter", None),
        ("Ziewnic Max 3.2KVA PV 4200 MPPT Pure Sine Wave Hybrid Inverter", None),
        ("Inverter 7KVA 8500PV Hybrid", None),
        ("Inverter PV 8KW", None),
    ],
)
def test_output_power_never_comes_from_kva_or_pv_input(name, expected):
    from greeninvest.core.equipment_catalogue import inverter_output_kw

    assert inverter_output_kw(name) == expected


def test_catalogue_excludes_controller_ambiguous_power_and_wrong_class():
    from greeninvest.core.equipment_catalogue import inverter_output_kw

    for product in market_catalogue()["products"]:
        if product["kind"] not in {"pv_inverter", "hybrid"}:
            continue
        if product["eligible"]:
            assert product["capacity"] == inverter_output_kw(product["name"])
            assert "charge controller" not in product["name"].lower()
        elif "Max 1.7kva" in product["name"] or "Charge Controller" in product["name"]:
            assert product["exclusion_reason"]
    corrected = next(
        p
        for p in market_catalogue()["products"]
        if "Veyron II 3200 Watt 24V" in p["name"]
    )
    assert corrected["capacity"] == 3.2
    assert corrected["rate"] == pytest.approx(corrected["price_pkr"] / 3.2)
