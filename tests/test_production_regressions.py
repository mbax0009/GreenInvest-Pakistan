from __future__ import annotations

import csv
import shutil
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from greeninvest.core.models import BillTargetMode, PrimaryGoal
from greeninvest.services.cost_catalogue_service import load_cost_catalogue
from greeninvest.services.data_service import load_city_data
from greeninvest.services.profile_service import default_plan_config, seasonal_values
from greeninvest.services.scenario_service import build_analysis_bundle
from greeninvest.ui.state import catalogue_result_is_stale

ROOT = Path(__file__).resolve().parents[1]
CITIES = ROOT / "data" / "city_pvout.csv"
COSTS = ROOT / "data" / "default_costs.csv"


def _reference_data(cost_path: Path = COSTS):
    return load_city_data(CITIES), load_cost_catalogue(cost_path)


def test_actual_17_point_4_to_52_case_has_a_coherent_primary_range() -> None:
    cities, costs = _reference_data()
    base = default_plan_config(cities, costs)
    monthly = seasonal_values(base.customer_type.value, 3_200.0)
    config = replace(
        base,
        city="Lahore",
        primary_goal=PrimaryGoal.REDUCE_BILL,
        monthly_consumption_kwh=monthly,
        quick_monthly_consumption_kwh=monthly,
        current_average_monthly_bill_pkr=160_000,
        bill_target_mode=BillTargetMode.REDUCTION_PERCENTAGE,
        target_bill_reduction_percent=57.0,
    )

    bundle = build_analysis_bundle(config, cities, costs)
    sizing = bundle.sizing
    solar = bundle.decision.consumer_decision.solar_decision
    bill_target_size = sizing.raw_load_matched_size_kw * 0.57

    assert bill_target_size == pytest.approx(17.4, abs=0.1)
    assert sizing.highest_npv_size_kw > sizing.recommended.system_size_kw
    assert sizing.recommended is bundle.plan_contract.primary_display_plan
    assert solar.recommended_size_kw == pytest.approx(sizing.recommended.system_size_kw)
    assert solar.recommended_range_kw is None
    assert solar.quotation_sizes_kw == pytest.approx(
        (sizing.recommended.system_size_kw,)
    )
    assert sizing.quotation_sizes_kw == pytest.approx(
        (sizing.recommended.system_size_kw,)
    )
    assert sizing.export_heavy_alternative_kw >= sizing.highest_npv_size_kw
    assert sizing.export_heavy_generation_ratio > 1.3
    assert sizing.export_heavy_export_share_percent > 0
    assert sizing.export_heavy_export_kwh > 0
    assert sizing.export_heavy_export_credit_pkr > 0
    assert sizing.export_heavy_npv_pkr > sizing.export_heavy_reduced_export_npv_pkr
    assert (
        sizing.export_heavy_reduced_export_npv_pkr
        > sizing.export_heavy_zero_export_npv_pkr
    )
    assert sizing.export_heavy_pricing_confidence == "Medium"
    assert any("Separate highest-export alternative" in item for item in solar.evidence)


def _change_panel_rate(path: Path, *, increase_per_watt: float) -> None:
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
        fieldnames = tuple(rows[0])
    target = next(row for row in rows if row["record_id"] == "MARKET-PANEL-RATE-001")
    target["cost_per_unit_pkr"] = str(
        float(target["cost_per_unit_pkr"]) + increase_per_watt
    )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_real_csv_price_edit_marks_result_stale_and_only_changes_finance(
    request: pytest.FixtureRequest,
) -> None:
    copied_costs = ROOT / f".test-default-costs-{uuid.uuid4().hex}.csv"
    request.addfinalizer(lambda: copied_costs.unlink(missing_ok=True))
    shutil.copyfile(COSTS, copied_costs)
    cities, original_catalogue = _reference_data(copied_costs)
    base = default_plan_config(cities, original_catalogue)
    monthly = seasonal_values(base.customer_type.value, 630.0)
    config = replace(
        base,
        monthly_consumption_kwh=monthly,
        quick_monthly_consumption_kwh=monthly,
    )
    before = build_analysis_bundle(config, cities, original_catalogue)

    assert before.selected.system_size_kw == pytest.approx(
        round(before.selected.system_size_kw)
    )
    before_metadata = before.cost_catalogue_metadata
    before_generation = before.selected.first_year_generation_kwh
    before_grid_import = before.selected.first_year_grid_import_kwh
    before_npv = before.selected.cash_npv_pkr
    before_solar_cost = before.selected.solar_cost_pkr

    increase_per_watt = 10.0
    _change_panel_rate(copied_costs, increase_per_watt=increase_per_watt)
    refreshed_catalogue = load_cost_catalogue(copied_costs)

    assert (
        refreshed_catalogue.metadata.file_sha256
        != original_catalogue.metadata.file_sha256
    )
    assert (
        refreshed_catalogue.metadata.active_records_sha256
        != original_catalogue.metadata.active_records_sha256
    )
    assert catalogue_result_is_stale(
        has_calculated_result=True,
        calculated_active_hash=before_metadata.active_records_sha256,
        calculated_file_hash=before_metadata.file_sha256,
        current_active_hash=refreshed_catalogue.metadata.active_records_sha256,
        current_file_hash=refreshed_catalogue.metadata.file_sha256,
    )

    refreshed = build_analysis_bundle(config, cities, refreshed_catalogue)
    after = next(
        item.plan
        for item in refreshed.retained_evaluations
        if item.plan.system_size_kw == before.selected.system_size_kw
        and item.plan.battery_size_kwh == before.selected.battery_size_kwh
        and item.plan.pv_inverter_rating_kw == before.selected.pv_inverter_rating_kw
    )

    assert after.first_year_generation_kwh == pytest.approx(before_generation)
    assert after.first_year_grid_import_kwh == pytest.approx(before_grid_import)
    expected_increase = before.selected.system_size_kw * 1_000 * increase_per_watt
    assert after.solar_cost_pkr == pytest.approx(before_solar_cost + expected_increase)
    assert after.cash_npv_pkr != pytest.approx(before_npv)
