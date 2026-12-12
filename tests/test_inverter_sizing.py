from __future__ import annotations

import json
from dataclasses import replace

import pytest

from greeninvest.core.inverter_catalogue import select_inverter
from greeninvest.core.inverter_sizing import (
    MAX_AUTOMATIC_DC_AC_RATIO,
    PV_INVERTER_RATINGS_KW,
    automatic_pv_inverter_kw,
    dc_ac_ratio,
)
from greeninvest.core.models import PlanConfig, SystemArchitecture
from greeninvest.core.solar_model import calculate_screening_plan
from greeninvest.services.architecture_service import configure_inverter_architecture
from greeninvest.services.inverter_sizing_service import inverter_sizing_evidence
from greeninvest.services.report_service import _primary_plan_payload


@pytest.mark.parametrize(
    "solar", [0.1, 1, 2, 3, 5, 7, 8, 9, 10, 42, 100, 750, 2000, 4000]
)
def test_automatic_pv_capacity_is_supported_and_within_screening_policy(solar):
    rating = automatic_pv_inverter_kw(solar)
    selection = select_inverter(solar)
    assert rating == selection.capacity_kw
    if selection.product_id:
        assert selection.unit_capacity_kw in PV_INVERTER_RATINGS_KW
        assert rating == selection.units * selection.unit_capacity_kw
    else:
        assert selection.extrapolated
        assert selection.method == "EXTRAPOLATED_REFERENCE"
    assert solar / rating <= MAX_AUTOMATIC_DC_AC_RATIO + 1e-9


@pytest.mark.parametrize(
    "solar, expected",
    [
        (3, 3),
        (5, 5),
        (6, 6),
        (7, 8),
        (8, 8),
        (9, 10),
        (10, 10),
        (11, 12),
        (17, 20),
        (42, 50),
        (101, 110),
        (4000, 4048),
    ],
)
def test_solar_selections_round_up_without_undersizing(solar, expected):
    assert automatic_pv_inverter_kw(solar) == expected


def test_full_solar_selection_envelope_has_no_undersized_or_excessive_inverter():
    duties = {0.1, 1, 3, 4, 254, 750, 4000}
    for size in PV_INVERTER_RATINGS_KW:
        duties.update((size - 0.01, size, size + 0.01))
        assert automatic_pv_inverter_kw(size) == size
    for solar in duties:
        rating = automatic_pv_inverter_kw(solar)
        assert solar <= rating + 1e-9
        assert rating <= solar + max(0.5, solar * 0.25) + 1e-9


@pytest.mark.parametrize("solar", [-1, float("nan"), float("inf")])
def test_invalid_solar_capacity_is_rejected(solar):
    with pytest.raises(ValueError):
        automatic_pv_inverter_kw(solar)


def test_no_solar_has_no_phantom_pv_converter_or_undefined_json_ratio():
    assert automatic_pv_inverter_kw(0) == 0
    assert dc_ac_ratio(0, 0) is None
    assert dc_ac_ratio(7, 0) is None


def test_recommendation_does_not_carry_a_tiny_pv_override_into_a_large_array():
    config = configure_inverter_architecture(
        PlanConfig(pv_inverter_rating_kw=3),
        solar_size_kw=40,
        battery_size_kwh=20,
        battery_inverter_kw=8,
    )
    assert config.pv_inverter_rating_kw >= 40 / MAX_AUTOMATIC_DC_AC_RATIO
    assert config.battery_inverter_continuous_kw == 8


def test_quoted_inverter_is_preserved_for_assessment_even_if_undersized():
    config = configure_inverter_architecture(
        PlanConfig(pv_inverter_rating_kw=3, inverter_rating_kw=3),
        solar_size_kw=40,
        battery_size_kwh=0,
        battery_inverter_kw=0,
        selected=True,
    )
    assert config.pv_inverter_rating_kw == 3


def test_hybrid_output_is_shared_while_separate_backup_does_not_resize_pv():
    for architecture, expected_pv in [
        (SystemArchitecture.SINGLE_HYBRID, 10),
        (SystemArchitecture.SEPARATE_PV_BATTERY, 8),
    ]:
        config = configure_inverter_architecture(
            PlanConfig(system_architecture=architecture),
            solar_size_kw=7,
            battery_size_kwh=17.5,
            battery_inverter_kw=10,
        )
        assert config.pv_inverter_rating_kw == expected_pv
        assert config.battery_inverter_continuous_kw == 10


def test_evidence_separates_battery_energy_power_and_unverified_compatibility():
    config = configure_inverter_architecture(
        PlanConfig(critical_load_kw=4, critical_surge_load_kw=7),
        solar_size_kw=7,
        battery_size_kwh=17.5,
        battery_inverter_kw=6,
    )
    plan = calculate_screening_plan(
        config, pvout_kwh_per_kw_year=1500, system_size_kw=7, battery_size_kwh=17.5
    )
    evidence = inverter_sizing_evidence(plan)
    assert evidence["dc_ac_ratio"] == pytest.approx(7 / 8)
    assert evidence["backup_required_continuous_kw"] == 5
    assert evidence["backup_required_surge_kw"] == pytest.approx(7.7)
    assert evidence["backup_continuous_met"] is True
    assert evidence["compatibility_verified"] is False
    assert evidence["shared_hybrid_output"] is False
    assert "not inverter kW" in evidence["explanation"]
    assert "zero real-world clipping" in evidence["clipping_note"]
    assert _primary_plan_payload(plan)["inverter_sizing"] == evidence
    json.dumps(evidence, allow_nan=False)


def test_quote_above_automatic_ratio_is_review_not_manufacturer_failure():
    config = configure_inverter_architecture(
        PlanConfig(pv_inverter_rating_kw=3, inverter_rating_kw=3),
        solar_size_kw=7,
        battery_size_kwh=0,
        battery_inverter_kw=0,
        selected=True,
    )
    plan = calculate_screening_plan(
        config, pvout_kwh_per_kw_year=1500, system_size_kw=7, battery_size_kwh=0
    )
    assert inverter_sizing_evidence(plan)["status"] == "Review DC loading"
    assert (
        inverter_sizing_evidence(replace(plan, pv_inverter_rating_kw=0))["dc_ac_ratio"]
        is None
    )


@pytest.mark.parametrize(
    "architecture",
    [
        SystemArchitecture.SOLAR_ONLY,
        SystemArchitecture.SINGLE_HYBRID,
        SystemArchitecture.SEPARATE_PV_BATTERY,
        SystemArchitecture.AC_COUPLED,
        SystemArchitecture.MODULAR_HYBRID,
    ],
)
@pytest.mark.parametrize("solar", [0, 3, 5, 7, 8, 9, 12, 42, 100, 750, 4000])
def test_candidate_pricing_and_report_use_the_same_full_solar_capacity(
    architecture, solar
):
    from pathlib import Path

    from greeninvest.services.candidate_service import _candidate_power_config
    from greeninvest.services.cost_catalogue_service import load_cost_catalogue
    from greeninvest.services.cost_service import estimate_equipment_cost

    battery = 0 if architecture == SystemArchitecture.SOLAR_ONLY else 17.5
    config = _candidate_power_config(
        PlanConfig(
            system_architecture=architecture,
            equipment_pricing_mode="components",
            manual_panel_rate=40,
            manual_pv_inverter_rate=20000,
            manual_hybrid_rate=30000,
            manual_battery_rate=50000,
        ),
        solar_size_kw=solar,
        battery_size_kwh=battery,
        inverter_size_kw=10,
        discharge_c_rate=0.5,
        charge_c_rate=0.5,
    )
    costs = load_cost_catalogue(
        Path(__file__).resolve().parents[1] / "data/default_costs.csv"
    )
    estimate = estimate_equipment_cost(
        config,
        costs,
        solar_size_kw=solar,
        battery_size_kwh=battery,
        inverter_size_kw=config.inverter_rating_kw,
    )
    plan = calculate_screening_plan(
        config,
        pvout_kwh_per_kw_year=1500,
        system_size_kw=solar,
        battery_size_kwh=battery,
    )
    report = _primary_plan_payload(plan)
    rating = report["pv_inverter_rating_kw"]
    assert rating >= solar
    assert rating == report["inverter_sizing"]["pv_inverter_ac_kw"]
    shared = battery > 0 and architecture == SystemArchitecture.SINGLE_HYBRID
    inverter = next(
        e
        for e in estimate.price_evidence
        if e.equipment_type == ("single_hybrid" if shared else "pv_inverter")
    )
    assert inverter.requested_size == (
        max(rating, report["battery_inverter_continuous_kw"]) if shared else rating
    )
    if solar == 7:
        assert rating == (10 if shared else 8)
        assert inverter.total_price_pkr == (300000 if shared else 160000)


def test_cost_fallback_covers_solar_and_has_no_phantom_converter():
    from pathlib import Path

    from greeninvest.services.cost_catalogue_service import load_cost_catalogue
    from greeninvest.services.cost_service import estimate_equipment_cost

    costs = load_cost_catalogue(
        Path(__file__).resolve().parents[1] / "data/default_costs.csv"
    )
    for solar, expected in [(0, 0), (7, 8), (9, 10), (42, 50)]:
        estimate = estimate_equipment_cost(
            PlanConfig(
                equipment_pricing_mode="components", manual_pv_inverter_rate=20000
            ),
            costs,
            solar_size_kw=solar,
            battery_size_kwh=0,
            inverter_size_kw=5,
        )
        inverter = next(
            e for e in estimate.price_evidence if e.equipment_type == "pv_inverter"
        )
        assert inverter.requested_size == expected
        assert inverter.total_price_pkr == expected * 20000


def test_generated_hybrid_selects_listed_rating_covering_backup_requirement():
    config = configure_inverter_architecture(
        PlanConfig(system_architecture=SystemArchitecture.SINGLE_HYBRID),
        solar_size_kw=7,
        battery_size_kwh=17.5,
        battery_inverter_kw=9,
    )
    assert config.pv_inverter_rating_kw == 9.2
    assert config.battery_inverter_continuous_kw == 9.2
    assert config.battery_inverter_surge_kw == pytest.approx(13.8)


def test_screenshot_sized_quote_is_preserved_and_flagged_for_review():
    config = configure_inverter_architecture(
        PlanConfig(pv_inverter_rating_kw=6, inverter_rating_kw=6),
        solar_size_kw=7,
        battery_size_kwh=0,
        battery_inverter_kw=0,
        selected=True,
    )
    plan = calculate_screening_plan(
        config, pvout_kwh_per_kw_year=1500, system_size_kw=7, battery_size_kwh=0
    )
    assert plan.pv_inverter_rating_kw == 6
    assert inverter_sizing_evidence(plan)["status"] == "Review DC loading"


@pytest.mark.parametrize(
    "solar, override, expected", [(7, 3, 8), (40, 3, 40), (7, 9, 10), (0, 9, 0)]
)
def test_direct_cost_call_does_not_preserve_an_unsuitable_generated_pv_rating(
    solar, override, expected
):
    from pathlib import Path

    from greeninvest.services.cost_catalogue_service import load_cost_catalogue
    from greeninvest.services.cost_service import estimate_equipment_cost

    costs = load_cost_catalogue(
        Path(__file__).resolve().parents[1] / "data/default_costs.csv"
    )
    config = PlanConfig(
        pv_inverter_rating_kw=override,
        equipment_pricing_mode="components",
        manual_pv_inverter_rate=20000,
    )
    estimate = estimate_equipment_cost(
        config, costs, solar_size_kw=solar, battery_size_kwh=0, inverter_size_kw=5
    )
    inverter = next(
        e for e in estimate.price_evidence if e.equipment_type == "pv_inverter"
    )
    assert inverter.requested_size == expected
    assert inverter.total_price_pkr == expected * 20000


@pytest.mark.parametrize("battery_kwh", [17.5, 35, 70])
@pytest.mark.parametrize(
    "architecture",
    [
        SystemArchitecture.SINGLE_HYBRID,
        SystemArchitecture.SEPARATE_PV_BATTERY,
        SystemArchitecture.AC_COUPLED,
        SystemArchitecture.MODULAR_HYBRID,
    ],
)
def test_battery_energy_never_becomes_the_inverter_power_rating(
    battery_kwh, architecture
):
    from greeninvest.services.candidate_service import _backup_inverter_minimum

    base = PlanConfig(
        system_architecture=architecture,
        critical_load_kw=4,
        critical_surge_load_kw=7,
        battery_size_kwh=battery_kwh,
    )
    assert _backup_inverter_minimum(base) == pytest.approx(7 * 1.1 / 1.5)
    config = configure_inverter_architecture(
        base, solar_size_kw=7, battery_size_kwh=battery_kwh, battery_inverter_kw=6
    )
    assert config.pv_inverter_rating_kw == 8
    assert config.battery_inverter_continuous_kw == (
        8 if architecture == SystemArchitecture.SINGLE_HYBRID else 6
    )
    plan = calculate_screening_plan(
        config,
        pvout_kwh_per_kw_year=1500,
        system_size_kw=7,
        battery_size_kwh=battery_kwh,
    )
    evidence = inverter_sizing_evidence(plan)
    assert evidence["backup_required_continuous_kw"] == 5
    assert evidence["backup_required_surge_kw"] == pytest.approx(7.7)
    assert evidence["backup_continuous_met"] is True
    assert evidence["backup_surge_met"] is True
    assert "does not by itself call for a larger inverter" in evidence["explanation"]


def test_larger_hybrid_is_justified_by_backup_load_not_battery_kwh():
    from greeninvest.services.candidate_service import _backup_inverter_minimum

    base = PlanConfig(
        system_architecture=SystemArchitecture.SINGLE_HYBRID,
        critical_load_kw=12,
        critical_surge_load_kw=18,
    )
    assert _backup_inverter_minimum(base) == 15
    config = configure_inverter_architecture(
        base, solar_size_kw=7, battery_size_kwh=17.5, battery_inverter_kw=15
    )
    assert config.pv_inverter_rating_kw == 15
    assert config.battery_inverter_continuous_kw == 15
    plan = calculate_screening_plan(
        config, pvout_kwh_per_kw_year=1500, system_size_kw=7, battery_size_kwh=17.5
    )
    evidence = inverter_sizing_evidence(plan)
    assert evidence["backup_required_continuous_kw"] == 15
    assert evidence["backup_required_surge_kw"] == pytest.approx(19.8)
    assert evidence["backup_continuous_met"] is True
    assert evidence["backup_surge_met"] is True
