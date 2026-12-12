from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from greeninvest.cli.generate_scenarios import main as generate_scenarios
from greeninvest.core.models import (
    BatteryPurpose,
    BillTargetMode,
    PriceSource,
    RequirementMode,
)
from greeninvest.services.candidate_service import (
    STANDARD_BATTERY_SIZES_KWH,
    battery_candidate_sizes,
    build_recommendation_bundle,
    build_sizing_summary,
    evaluate_candidate_grid,
    evaluate_selected_plan,
    inverter_candidate_sizes,
    solar_candidate_sizes,
)
from greeninvest.services.cost_service import (
    estimate_battery_cost,
    estimate_solar_cost,
)
from greeninvest.services.data_service import load_city_data, load_cost_data
from greeninvest.services.monthly_data_service import (
    MAX_MONTHLY_FILE_BYTES,
    validate_monthly_csv,
)
from greeninvest.services.plan_contract_service import build_authoritative_plan_contract
from greeninvest.services.profile_service import default_plan_config
from greeninvest.services.scenario_service import build_analysis_bundle

ROOT = Path(__file__).resolve().parents[1]


def _reference_data():
    return (
        load_city_data(ROOT / "data" / "city_pvout.csv"),
        load_cost_data(ROOT / "data" / "default_costs.csv"),
    )


def test_solar_generation_contains_every_two_kw_from_20_to_100() -> None:
    cities, costs = _reference_data()
    config = default_plan_config(cities, costs)
    sizes = solar_candidate_sizes(config, costs, load_match_kw=42.1)

    assert set(range(20, 101, 2)).issubset(set(sizes))
    assert {40.0, 42.0, 42.1, 44.0}.issubset(set(sizes))
    assert config.selected_system_size_kw in sizes


def test_solar_generation_covers_bill_target_and_roof_limit_neighborhood() -> None:
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        current_average_monthly_bill_pkr=50_000,
        bill_target_mode=BillTargetMode.TARGET_AVERAGE,
        target_average_monthly_bill_pkr=25_000,
        roof_area_m2=110,
        usable_roof_percent=75,
        roof_requirement_mode=RequirementMode.PREFERENCE,
    )
    load_match_kw = 40.0
    sizes = solar_candidate_sizes(config, costs, load_match_kw)

    # A 50% bill reduction estimates a 20 kW target neighborhood.
    assert {18.0, 20.0, 22.0}.issubset(set(sizes))
    assert {14.5, 15.0, 15.5}.issubset(set(sizes))
    without_roof_fields = solar_candidate_sizes(
        replace(config, roof_area_m2=0, usable_roof_percent=0),
        costs,
        load_match_kw,
    )
    assert 14.5 not in without_roof_fields
    assert 15.5 not in without_roof_fields


def test_inert_legacy_roof_values_do_not_change_candidate_sizes() -> None:
    cities, costs = _reference_data()
    base = default_plan_config(cities, costs)
    with_inert_roof = replace(
        base,
        roof_area_m2=110,
        usable_roof_percent=75,
        roof_requirement_mode=RequirementMode.NOT_REQUIRED,
    )

    assert solar_candidate_sizes(with_inert_roof, costs, 40.0) == solar_candidate_sizes(
        base,
        costs,
        40.0,
    )


def test_battery_standard_set_and_custom_requirement_are_not_capped() -> None:
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        battery_required=True,
        battery_purpose=BatteryPurpose.BACKUP,
        critical_load_kw=5.9,
        backup_hours_required=12,
        battery_efficiency_percent=90,
        battery_depth_of_discharge_percent=80,
        battery_reserve_percent=20,
    )
    sizes = battery_candidate_sizes(config)

    assert set(STANDARD_BATTERY_SIZES_KWH).issubset(set(sizes))
    assert {155.0, 160.0, 165.0}.issubset(set(sizes))
    assert max(sizes) >= 165


def test_battery_generation_includes_12_point_5_and_every_five_to_100() -> None:
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
    )

    sizes = set(battery_candidate_sizes(config))

    assert 12.5 in sizes
    assert set(float(value) for value in range(0, 101, 5)).issubset(sizes)


def test_inverter_generation_uses_bounded_catalogue_anchors_and_site_duties() -> None:
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        inverter_rating_kw=17.0,
        critical_load_kw=13.2,
        critical_surge_load_kw=20.0,
    )
    sizes = inverter_candidate_sizes(config)

    from greeninvest.core.inverter_catalogue import (
        connection_phase,
        listed_inverter_ratings,
    )

    compatible = listed_inverter_ratings("hybrid", connection_phase(config))
    assert set(sizes).issubset(compatible)
    assert {1.2, 8.5, 20}.issubset(sizes)
    assert len(sizes) <= 12
    assert 17 not in sizes  # No 17 kW listing; this duty selects a real 20 kW unit.


def test_versioned_solar_pricing_modes_are_disclosed() -> None:
    cities, costs = _reference_data()
    config = default_plan_config(cities, costs)

    selected = estimate_solar_cost(config, costs, 5.0, selected=True)
    exact = estimate_solar_cost(config, costs, 10.0)
    interpolated = estimate_solar_cost(config, costs, 9.0)
    ranged = estimate_solar_cost(config, costs, 40.0)
    unpriced = estimate_solar_cost(
        config,
        costs,
        4_001.0,
    )

    assert selected.source == PriceSource.USER_QUOTATION
    assert exact.source == PriceSource.REFERENCE_CATALOGUE
    assert interpolated.source == PriceSource.INTERPOLATED_CATALOGUE
    assert ranged.source == PriceSource.RANGE_CATALOGUE
    assert unpriced.source == PriceSource.UNPRICED
    assert not unpriced.priced
    assert all(
        estimate.version
        for estimate in (selected, exact, interpolated, ranged, unpriced)
    )


def test_battery_pricing_uses_quote_catalogue_range_or_unpriced_status() -> None:
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
    )

    assert (
        estimate_battery_cost(
            config,
            costs,
            config.battery_size_kwh,
            selected=True,
        ).source
        == PriceSource.USER_QUOTATION
    )
    assert (
        estimate_battery_cost(config, costs, 40).source
        == PriceSource.INTERPOLATED_CATALOGUE
    )
    assert (
        estimate_battery_cost(
            replace(config, quote_battery_chemistry="Unsupported chemistry"),
            costs,
            40,
        ).source
        == PriceSource.UNPRICED
    )


def test_battery_pricing_itemises_capacity_installation_integration_and_inverter() -> (
    None
):
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
    )

    estimate = estimate_battery_cost(config, costs, 20)
    components = dict(estimate.components)

    assert estimate.total_cost_pkr == 850_000
    assert components == {"Battery equipment": 850_000}
    assert estimate.confidence == "Medium"


def test_recommend_mode_does_not_call_estimated_seed_a_user_quotation() -> None:
    cities, costs = _reference_data()
    bundle = build_analysis_bundle(default_plan_config(cities, costs), cities, costs)

    assert bundle.selected_evaluation.price_source != PriceSource.USER_QUOTATION
    assert bundle.selected_evaluation.price_confidence in {"Low", "Medium"}
    assert (
        bundle.confidence.equipment_cost.reason if bundle.confidence is not None else ""
    )


def test_extended_catalogue_candidates_remain_priced_financial_recommendations() -> (
    None
):
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        quick_monthly_consumption_kwh=(20_000.0,) * 12,
        commercial_solar_cost_per_kw_pkr=0,
        budget_pkr=100_000_000,
    )
    bundle = build_analysis_bundle(config, cities, costs)
    evaluations = {
        item.plan.identifiers.configuration_hash: item
        for item in bundle.retained_evaluations
    }
    financial = bundle.recommendations.financial_plan

    assert bundle.candidate_counts.stage_one_rejected > 0
    assert all(item.priced for item in bundle.retained_evaluations)
    assert financial is not None
    assert evaluations[financial.identifiers.configuration_hash].priced


def test_candidate_funnel_counts_are_monotonic() -> None:
    cities, costs = _reference_data()
    bundle = build_analysis_bundle(default_plan_config(cities, costs), cities, costs)
    counts = bundle.candidate_counts

    assert counts.naive_combinations >= counts.physically_eligible
    assert counts.generated_candidates == counts.naive_combinations
    assert counts.safely_pruned == counts.safely_screened_out
    assert counts.safely_pruned == counts.stage_one_rejected
    assert 0 < counts.safely_pruned < counts.naive_combinations
    assert counts.exact_duplicates_removed > 0
    assert counts.mathematically_dominated > 0
    assert counts.full_evaluations_retained <= counts.compact_summaries_retained
    assert counts.fully_compliant <= counts.fully_evaluated


def test_safe_search_and_exhaustive_search_choose_same_controlled_winners() -> None:
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        battery_required=True,
        battery_purpose=BatteryPurpose.FINANCIAL,
        backup_requirement_mode=RequirementMode.PREFERENCE,
    )
    pvout = float(
        cities.loc[
            cities["city"] == config.city,
            "pvout_kwh_per_kw_year",
        ].iloc[0]
    )
    selected = evaluate_selected_plan(
        config,
        pvout,
        costs,
        solar_resource_confidence="Medium",
    )
    grid = {
        "solar_sizes": (3.0, 5.0, 8.0),
        "battery_sizes": (0.0, 5.0, 10.0, 20.0),
        "inverter_sizes": (3.0, 5.0, 8.0, 12.0, 20.0),
    }
    optimized, optimized_counts = evaluate_candidate_grid(
        config,
        pvout,
        costs,
        solar_resource_confidence="Medium",
        selected=selected,
        use_safe_pruning=True,
        **grid,
    )
    exhaustive, exhaustive_counts = evaluate_candidate_grid(
        config,
        pvout,
        costs,
        solar_resource_confidence="Medium",
        selected=selected,
        use_safe_pruning=False,
        **grid,
    )
    optimized_bundle = build_recommendation_bundle(config, optimized, selected)
    exhaustive_bundle = build_recommendation_bundle(config, exhaustive, selected)

    def winner_key(plan):
        return (
            None
            if plan is None
            else (
                plan.system_size_kw,
                plan.battery_size_kwh,
                plan.inverter_rating_kw,
            )
        )

    assert optimized_counts.safely_pruned == 0
    assert exhaustive_counts.safely_pruned == 0
    assert optimized_counts.mathematically_dominated > 0
    assert optimized_counts.fully_evaluated < exhaustive_counts.fully_evaluated
    assert [
        winner_key(optimized_bundle.financial_plan),
        winner_key(optimized_bundle.backup_compliant_plan),
        winner_key(optimized_bundle.combined_plan),
    ] == [
        winner_key(exhaustive_bundle.financial_plan),
        winner_key(exhaustive_bundle.backup_compliant_plan),
        winner_key(exhaustive_bundle.combined_plan),
    ]
    optimized_sizing = build_sizing_summary(
        config,
        optimized,
        selected,
        optimized_bundle,
        costs,
        pvout,
    )
    exhaustive_sizing = build_sizing_summary(
        config,
        exhaustive,
        selected,
        exhaustive_bundle,
        costs,
        pvout,
    )
    optimized_contract, _, _ = build_authoritative_plan_contract(
        config,
        optimizer_seed_plan=selected.plan,
        selected_quote_plan=None,
        sizing=optimized_sizing,
        recommendations=optimized_bundle,
        evaluations=optimized,
        future_ready_plan=None,
    )
    exhaustive_contract, _, _ = build_authoritative_plan_contract(
        config,
        optimizer_seed_plan=selected.plan,
        selected_quote_plan=None,
        sizing=exhaustive_sizing,
        recommendations=exhaustive_bundle,
        evaluations=exhaustive,
        future_ready_plan=None,
    )
    assert [
        winner_key(optimized_contract.primary_recommended_plan),
        winner_key(optimized_contract.mandatory_compliant_plan),
        winner_key(optimized_contract.financial_plan),
        winner_key(optimized_contract.backup_compliant_plan),
        winner_key(optimized_contract.future_ready_plan),
        winner_key(optimized_contract.export_heavy_alternative),
    ] == [
        winner_key(exhaustive_contract.primary_recommended_plan),
        winner_key(exhaustive_contract.mandatory_compliant_plan),
        winner_key(exhaustive_contract.financial_plan),
        winner_key(exhaustive_contract.backup_compliant_plan),
        winner_key(exhaustive_contract.future_ready_plan),
        winner_key(exhaustive_contract.export_heavy_alternative),
    ]


def test_monthly_csv_accepts_optional_columns_and_reports_totals() -> None:
    frame = pd.DataFrame(
        {
            "month": (
                "January",
                "February",
                "March",
                "April",
                "May",
                "June",
                "July",
                "August",
                "September",
                "October",
                "November",
                "December",
            ),
            "consumption_kwh": [100.0] * 12,
            "unit": ["kWh"] * 12,
            "notes": ["bill"] * 12,
            "installer_reference": ["ignored"] * 12,
        }
    )
    result = validate_monthly_csv(frame.to_csv(index=False).encode())

    assert result.valid
    assert result.total_kwh == 1_200
    assert result.average_monthly_kwh == 100
    assert any("installer_reference" in warning for warning in result.warnings)


def test_monthly_csv_requires_january_to_december_order() -> None:
    months = [
        "February",
        "January",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    payload = (
        pd.DataFrame({"month": months, "consumption_kwh": [100] * 12})
        .to_csv(index=False)
        .encode()
    )

    result = validate_monthly_csv(payload)
    assert not result.valid
    assert any("January-to-December order" in error for error in result.errors)


def test_monthly_csv_limit_is_within_requested_range() -> None:
    assert 1_000_000 <= MAX_MONTHLY_FILE_BYTES <= 5_000_000


def test_research_generator_uses_v3_names_and_has_no_ui_import() -> None:
    source = (ROOT / "greeninvest" / "cli" / "generate_scenarios.py").read_text(
        encoding="utf-8"
    )

    assert "scenario_results_v3.parquet" in source
    assert "annual_cashflows_v3.parquet" in source
    assert "greeninvest.ui" not in source
    assert "build_analysis_bundle" not in source
    assert "calculate_one_configuration" in source
    assert "first_year_gross_bill_reduction_pkr" in source
    assert "selected_all_mandatory_constraints_met" in source
    assert "selected_price_source" in source
    assert "overall_confidence" in source


def test_research_generator_writes_v3_contract(tmp_path: Path) -> None:
    output = tmp_path / "scenario_results_v3.parquet"
    cashflows = tmp_path / "annual_cashflows_v3.parquet"

    status = generate_scenarios(
        [
            "--city",
            "Lahore",
            "--system-size",
            "5",
            "--output",
            str(output),
            "--cashflow-output",
            str(cashflows),
            "--overwrite",
        ]
    )
    frame = pd.read_parquet(output)

    assert status == 0
    assert len(frame) == 2
    assert cashflows.exists()
    assert {
        "first_year_gross_bill_reduction_pkr",
        "first_year_net_energy_benefit_pkr",
        "solar_fraction_percent",
        "grid_dependence_percent",
        "export_share_percent",
        "bill_offset_percent",
        "selected_all_mandatory_constraints_met",
        "selected_price_source",
        "overall_confidence",
        "calculation_type",
        "inverter_rating_kw",
        "average_monthly_consumption_kwh",
        "load_category",
    }.issubset(frame.columns)
    assert frame["calculation_type"].eq("specified_configuration").all()
    assert "candidate_fully_evaluated" not in frame


def test_required_backup_custom_candidate_is_evaluated_above_100_kwh() -> None:
    cities, costs = _reference_data()
    config = replace(
        default_plan_config(cities, costs),
        monthly_consumption_kwh=(4_520.0,) * 12,
        battery_required=True,
        battery_purpose=BatteryPurpose.BACKUP,
        backup_requirement_mode=RequirementMode.MANDATORY,
        critical_load_kw=5.9,
        critical_surge_load_kw=7.0,
        backup_hours_required=12,
        budget_pkr=50_000_000,
        maximum_recharge_days=10,
    )
    bundle = build_analysis_bundle(config, cities, costs)

    assert any(item.battery_kwh >= 130 for item in bundle.candidate_summaries)
