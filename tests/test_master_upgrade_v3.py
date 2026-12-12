from __future__ import annotations

import csv
import shutil
from dataclasses import replace
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from greeninvest.cli.migrate_default_costs import migrate
from greeninvest.core.models import (
    ApplianceEntry,
    DecisionMode,
    EstimateMode,
    RequirementMode,
    SystemArchitecture,
)
from greeninvest.services.cost_catalogue_service import (
    COST_CATALOGUE_COLUMNS,
    CatalogueValidationError,
    CostCatalogueStore,
    find_price,
    load_cost_catalogue,
)
from greeninvest.services.cost_service import (
    estimate_equipment_cost,
    estimate_solar_cost,
)
from greeninvest.services.data_service import load_city_data
from greeninvest.services.load_profile_service import (
    LoadProfileValidationError,
    appliance_inventory_hash,
    apply_authoritative_load_profile,
    build_detailed_load_profile,
)
from greeninvest.services.profile_service import default_plan_config
from greeninvest.services.research_service import with_output_metadata
from greeninvest.services.scenario_service import build_analysis_bundle
from greeninvest.services.simulation_service import run_uncertainty

ROOT = Path(__file__).resolve().parents[1]
COSTS = ROOT / "data" / "default_costs.csv"
LEGACY = ROOT / "data" / "archive" / "default_costs_legacy_backup.csv"
CITIES = ROOT / "data" / "city_pvout.csv"


def _catalogue_rows() -> list[dict[str, str]]:
    with COSTS.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COST_CATALOGUE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _base_appliance(**changes) -> ApplianceEntry:
    values = {
        "appliance_id": "load-1",
        "category": "Cooling",
        "name": "Fan",
        "quantity": 4,
        "running_power_w_each": 75.0,
        "starting_power_w_each": 100.0,
        "hours_per_day": 8.0,
        "days_per_week": 7.0,
        "active_months": tuple(range(1, 13)),
        "daytime_fraction": 0.4,
        "evening_fraction": 0.4,
        "overnight_fraction": 0.2,
        "simultaneity_group": "Cooling",
        "maximum_simultaneous_quantity": 2,
        "included_in_current_use": True,
        "included_in_future_use": False,
        "included_in_backup": False,
        "future_start_year": None,
        "backup_priority": "Optional",
        "notes": "",
    }
    values.update(changes)
    return ApplianceEntry(**values)


def test_legacy_solar_prices_migrate_exactly(tmp_path: Path) -> None:
    source = tmp_path / "default_costs.csv"
    backup = tmp_path / "default_costs_legacy_backup.csv"
    shutil.copyfile(LEGACY, source)
    report = migrate(source, backup)
    catalogue = load_cost_catalogue(source)
    migrated = {
        record.size_exact: record.total_cost_pkr
        for record in catalogue.active_records
        if record.equipment_type == "solar_system" and record.pricing_mode == "exact"
    }
    assert migrated == {
        1.0: 150_000.0,
        2.0: 250_000.0,
        3.0: 350_000.0,
        4.0: 400_000.0,
        5.0: 550_000.0,
        6.0: 650_000.0,
        7.0: 850_000.0,
        8.0: 900_000.0,
        10.0: 1_200_000.0,
        15.0: 1_400_000.0,
        20.0: 1_800_000.0,
    }
    assert backup.read_bytes() == LEGACY.read_bytes()
    assert "completed" in report.lower()


def test_migration_refuses_existing_backup_without_overwrite(tmp_path: Path) -> None:
    source = tmp_path / "default_costs.csv"
    backup = tmp_path / "backup.csv"
    shutil.copyfile(LEGACY, source)
    backup.write_text("do not replace", encoding="utf-8")
    original = source.read_bytes()
    with pytest.raises(FileExistsError):
        migrate(source, backup)
    assert source.read_bytes() == original
    assert backup.read_text(encoding="utf-8") == "do not replace"


def test_valid_unified_catalogue_and_metadata_load() -> None:
    catalogue = load_cost_catalogue(COSTS)
    assert catalogue.metadata.active_record_count == len(catalogue.active_records)
    assert catalogue.metadata.active_record_count >= 44
    assert any(
        record.equipment_type == "balance_of_system"
        for record in catalogue.active_records
    )
    assert len(catalogue.metadata.file_sha256) == 64
    assert len(catalogue.metadata.active_records_sha256) == 64
    assert catalogue.metadata.latest_effective_date == date(2026, 8, 27)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda frame: frame.drop(columns=["source"]), "missing columns"),
        (
            lambda frame: frame.assign(
                record_id=["DUPLICATE"] * len(frame),
            ),
            "duplicated",
        ),
        (
            lambda frame: frame.assign(
                confidence=["Invalid"] + frame["confidence"].tolist()[1:],
            ),
            "confidence",
        ),
        (
            lambda frame: frame.assign(
                active=["Maybe"] + frame["active"].tolist()[1:],
            ),
            "active",
        ),
        (
            lambda frame: frame.assign(
                effective_date=["not-a-date"] + frame["effective_date"].tolist()[1:],
            ),
            "effective_date",
        ),
        (
            lambda frame: frame.assign(
                fixed_cost_pkr=["-1"] + frame["fixed_cost_pkr"].tolist()[1:],
            ),
            "negative",
        ),
    ],
)
def test_invalid_catalogue_is_rejected_atomically(
    tmp_path: Path,
    mutation,
    message: str,
) -> None:
    frame = pd.read_csv(COSTS, dtype=str, keep_default_na=False)
    edited = mutation(frame)
    path = tmp_path / "invalid.csv"
    edited.to_csv(path, index=False)
    with pytest.raises(CatalogueValidationError) as exc:
        load_cost_catalogue(path)
    assert message.lower() in str(exc.value).lower()


@pytest.mark.parametrize(
    "equipment_type",
    ["solar_system", "battery", "pv_inverter", "battery_inverter"],
)
def test_overlapping_active_ranges_are_rejected(
    tmp_path: Path,
    equipment_type: str,
) -> None:
    rows = _catalogue_rows()
    reference = next(
        row
        for row in rows
        if row["equipment_type"] == equipment_type and row["pricing_mode"] == "range"
    )
    reference["active"] = "Yes"
    duplicate = dict(reference)
    duplicate["record_id"] = f"OVERLAP-{equipment_type}"
    rows.append(duplicate)
    path = tmp_path / "overlap.csv"
    _write_rows(path, rows)
    with pytest.raises(CatalogueValidationError, match="overlaps"):
        load_cost_catalogue(path)


def test_exact_interpolation_range_and_unpriced_priority() -> None:
    catalogue = load_cost_catalogue(COSTS)
    exact = find_price(
        catalogue,
        equipment_type="solar_system",
        requested_size=5,
        size_unit="kW",
        technology="standard",
    )
    interpolation = find_price(
        catalogue,
        equipment_type="solar_system",
        requested_size=9,
        size_unit="kW",
        technology="standard",
    )
    ranged = find_price(
        catalogue,
        equipment_type="solar_system",
        requested_size=30,
        size_unit="kW",
        technology="commercial",
    )
    gap = find_price(
        catalogue,
        equipment_type="solar_system",
        requested_size=20.5,
        size_unit="kW",
        technology="commercial",
    )
    beyond = find_price(
        catalogue,
        equipment_type="solar_system",
        requested_size=4_001,
        size_unit="kW",
        technology="commercial",
    )
    assert exact.pricing_method == "EXACT_REFERENCE"
    assert exact.total_price_pkr == 550_000
    assert interpolation.pricing_method == "INTERPOLATED_REFERENCE"
    assert interpolation.total_price_pkr == pytest.approx(1_050_000)
    assert ranged.pricing_method == "COMMERCIAL_ESTIMATE"
    assert ranged.total_price_pkr == 2_550_000
    assert ranged.screening_low_pkr == pytest.approx(2_295_000)
    assert ranged.screening_high_pkr == pytest.approx(2_805_000)
    assert gap.total_price_pkr is None
    assert beyond.total_price_pkr is None


def test_inactive_rows_are_ignored_and_hashes_change(tmp_path: Path) -> None:
    rows = _catalogue_rows()
    base_path = tmp_path / "base.csv"
    _write_rows(base_path, rows)
    base = load_cost_catalogue(base_path)
    rows[0]["active"] = "No"
    edited_path = tmp_path / "edited.csv"
    _write_rows(edited_path, rows)
    edited = load_cost_catalogue(edited_path)
    assert edited.metadata.file_sha256 != base.metadata.file_sha256
    assert edited.metadata.active_records_sha256 != base.metadata.active_records_sha256
    evidence = find_price(
        edited,
        equipment_type="solar_system",
        requested_size=1,
        size_unit="kW",
        technology="standard",
    )
    assert evidence.total_price_pkr is None


def test_stale_record_warning_can_be_configured() -> None:
    catalogue = load_cost_catalogue(
        COSTS,
        stale_after_days=30,
        today=date(2027, 1, 1),
    )
    assert (
        catalogue.metadata.stale_record_count == catalogue.metadata.active_record_count
    )
    assert catalogue.metadata.warnings


def test_invalid_refresh_retains_last_valid_catalogue(tmp_path: Path) -> None:
    path = tmp_path / "costs.csv"
    shutil.copyfile(COSTS, path)
    store = CostCatalogueStore()
    valid = store.refresh(path, force=True)
    assert valid.catalogue is not None
    path.write_text("not,a,catalogue\n", encoding="utf-8")
    invalid = store.refresh(path, force=True)
    assert invalid.retained_last_valid
    assert invalid.catalogue is valid.catalogue
    assert invalid.errors


def test_csv_edit_changes_finance_not_energy(tmp_path: Path) -> None:
    city_data = load_city_data(CITIES)
    original = load_cost_catalogue(COSTS)
    config = replace(
        default_plan_config(city_data, original),
        decision_mode=DecisionMode.REEVALUATE_SAVED_EXACT,
        selected_system_size_kw=5,
        battery_required=False,
    )
    before = build_analysis_bundle(config, city_data, original)
    rows = _catalogue_rows()
    solar = next(row for row in rows if row["record_id"] == "MARKET-PANEL-RATE-001")
    solar["cost_per_unit_pkr"] = str(float(solar["cost_per_unit_pkr"]) + 10)
    edited_path = tmp_path / "edited.csv"
    _write_rows(edited_path, rows)
    edited = load_cost_catalogue(edited_path)
    after = build_analysis_bundle(config, city_data, edited)
    assert before.selected.first_year_generation_kwh == pytest.approx(
        after.selected.first_year_generation_kwh
    )
    assert before.selected.upfront_cost_pkr != after.selected.upfront_cost_pkr
    assert before.selected.cash_npv_pkr != after.selected.cash_npv_pkr


def test_selected_quote_does_not_leak_into_alternative_pricing() -> None:
    city_data = load_city_data(CITIES)
    catalogue = load_cost_catalogue(COSTS)
    config = replace(
        default_plan_config(city_data, catalogue),
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        selected_system_size_kw=5,
        solar_quote_pkr=100_000,
    )
    selected = estimate_solar_cost(config, catalogue, 5, selected=True)
    alternative = estimate_solar_cost(config, catalogue, 5, selected=False)
    assert selected.total_cost_pkr == 100_000
    assert alternative.total_cost_pkr == 550_000


@pytest.mark.parametrize(
    ("architecture", "expected_component"),
    [
        (SystemArchitecture.SEPARATE_PV_BATTERY, "Battery inverter"),
        (SystemArchitecture.SINGLE_HYBRID, "Single hybrid inverter"),
        (SystemArchitecture.AC_COUPLED, "AC-coupled battery system premium"),
        (
            SystemArchitecture.MODULAR_HYBRID,
            "Multiple modular hybrid inverters premium",
        ),
    ],
)
def test_battery_inverter_and_architecture_prices_come_from_catalogue(
    architecture: SystemArchitecture,
    expected_component: str,
) -> None:
    city_data = load_city_data(CITIES)
    catalogue = load_cost_catalogue(COSTS)
    config = replace(
        default_plan_config(city_data, catalogue),
        system_architecture=architecture,
        battery_required=True,
        pv_inverter_rating_kw=5,
        battery_inverter_continuous_kw=3,
    )
    estimate = estimate_equipment_cost(
        config,
        catalogue,
        solar_size_kw=5,
        battery_size_kwh=5,
        inverter_size_kw=3,
    )
    assert estimate.priced
    assert expected_component in dict(estimate.components)
    assert any(
        evidence.record_ids
        for evidence in estimate.price_evidence
        if evidence.total_price_pkr
    )


def test_included_inverter_is_not_double_counted() -> None:
    city_data = load_city_data(CITIES)
    catalogue = load_cost_catalogue(COSTS)
    config = replace(
        default_plan_config(city_data, catalogue),
        decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE,
        battery_required=True,
        quote_included_components=("PV inverter", "Battery inverter"),
        solar_quote_pkr=550_000,
        battery_total_cost_pkr=375_000,
        inverter_quote_pkr=0,
    )
    estimate = estimate_equipment_cost(
        config,
        catalogue,
        solar_size_kw=5,
        battery_size_kwh=5,
        inverter_size_kw=5,
        selected=True,
    )
    components = dict(estimate.components)
    assert components["PV inverter"] == 0
    assert components["Battery inverter"] == 0
    assert estimate.total_cost_pkr == 925_000


def test_connected_simultaneous_and_surge_are_distinct() -> None:
    entry = _base_appliance()
    summary = build_detailed_load_profile((entry,))
    assert summary.connected_load_kw == pytest.approx(0.3)
    assert summary.estimated_maximum_simultaneous_kw == pytest.approx(0.15)
    assert summary.estimated_maximum_surge_kw == pytest.approx(0.175)


def test_daily_energy_days_week_and_seasonality() -> None:
    entry = _base_appliance(
        quantity=2,
        running_power_w_each=100,
        hours_per_day=5,
        days_per_week=3.5,
        active_months=(1,),
    )
    summary = build_detailed_load_profile((entry,))
    assert summary.average_daily_energy_kwh == pytest.approx(15.5 / 365)
    assert summary.monthly_energy_kwh[0] == pytest.approx(15.5)
    assert sum(summary.monthly_energy_kwh[1:]) == 0


def test_invalid_simultaneous_quantity_and_tou_fractions_are_rejected() -> None:
    entry = _base_appliance(
        maximum_simultaneous_quantity=5,
        daytime_fraction=0.5,
        evening_fraction=0.5,
        overnight_fraction=0.5,
    )
    with pytest.raises(LoadProfileValidationError) as exc:
        build_detailed_load_profile((entry,))
    assert "cannot exceed" in str(exc.value)
    assert "sum to 1" in str(exc.value)


def test_future_and_backup_loads_remain_separate() -> None:
    current = _base_appliance(included_in_backup=False)
    future = _base_appliance(
        appliance_id="future",
        name="Future EV",
        quantity=1,
        running_power_w_each=7_000,
        starting_power_w_each=7_000,
        hours_per_day=2,
        included_in_current_use=False,
        included_in_future_use=True,
        included_in_backup=False,
        future_start_year=2,
        maximum_simultaneous_quantity=1,
    )
    backup = _base_appliance(
        appliance_id="backup",
        name="Backup light",
        quantity=2,
        running_power_w_each=10,
        starting_power_w_each=10,
        included_in_current_use=True,
        included_in_backup=True,
        maximum_simultaneous_quantity=2,
    )
    summary = build_detailed_load_profile((current, future, backup))
    assert summary.future_connected_load_kw == 7
    assert summary.connected_load_kw < summary.future_connected_load_kw
    assert summary.critical_continuous_load_kw == pytest.approx(0.02)
    assert summary.critical_continuous_load_kw != summary.connected_load_kw


def test_authoritative_mode_preserves_quick_draft_and_uses_detailed_energy() -> None:
    city_data = load_city_data(CITIES)
    catalogue = load_cost_catalogue(COSTS)
    base = default_plan_config(city_data, catalogue)
    quick = base.quick_monthly_consumption_kwh
    entries = (_base_appliance(included_in_backup=True),)
    detailed, summary = apply_authoritative_load_profile(
        replace(
            base,
            estimate_mode=EstimateMode.DETAILED,
            appliance_entries=entries,
        )
    )
    assert detailed.monthly_consumption_kwh == summary.monthly_energy_kwh
    assert detailed.quick_monthly_consumption_kwh == quick
    assert detailed.appliance_inventory_hash == appliance_inventory_hash(entries)
    restored, _ = apply_authoritative_load_profile(
        replace(detailed, estimate_mode=EstimateMode.QUICK)
    )
    assert restored.monthly_consumption_kwh == quick
    assert restored.appliance_entries == entries


def test_detailed_profile_feeds_energy_ledger_and_future_ready_size() -> None:
    city_data = load_city_data(CITIES)
    catalogue = load_cost_catalogue(COSTS)
    current = _base_appliance(included_in_backup=True)
    future = _base_appliance(
        appliance_id="future",
        name="Future load",
        included_in_current_use=False,
        included_in_future_use=True,
        future_start_year=2,
    )
    config = replace(
        default_plan_config(city_data, catalogue),
        estimate_mode=EstimateMode.DETAILED,
        appliance_entries=(current, future),
        future_load_priority="Mandatory",
    )
    bundle = build_analysis_bundle(config, city_data, catalogue)
    assert bundle.config.annual_consumption_kwh == pytest.approx(
        bundle.load_profile_summary.annual_energy_kwh
    )
    assert bundle.sizing.future_ready_size_kw is not None
    assert bundle.sizing.future_ready_size_kw > bundle.sizing.load_matched_size_kw


def test_mandatory_roof_limit_constrains_recommendation() -> None:
    city_data = load_city_data(CITIES)
    catalogue = load_cost_catalogue(COSTS)
    base = default_plan_config(city_data, catalogue)
    constrained = replace(
        base,
        roof_area_m2=1,
        usable_roof_percent=1,
        roof_requirement_mode=RequirementMode.MANDATORY,
        grid_connection_limit_kw=0.1,
    )
    constrained_bundle = build_analysis_bundle(constrained, city_data, catalogue)
    assert constrained_bundle.recommendations.combined_plan is None
    assert constrained_bundle.decision.recommended_plan is None
    assert constrained_bundle.sizing.roof_constrained_size_kw is None
    assert any(
        "roof-space limit" in evaluation.failed_mandatory_constraints
        for evaluation in constrained_bundle.retained_evaluations
    )
    roof_verdict = next(
        verdict
        for verdict in constrained_bundle.decision.individual_verdicts
        if verdict.key == "roof_space"
    )
    assert roof_verdict.status.value == "FAIL"


def test_research_output_contains_catalogue_identity() -> None:
    catalogue = load_cost_catalogue(COSTS)
    output = with_output_metadata(
        pd.DataFrame([{"value": 1}]),
        cost_catalogue=catalogue,
    )
    assert output.loc[0, "cost_catalogue_schema_version"]
    assert output.loc[0, "cost_catalogue_file_sha256"] == (
        catalogue.metadata.file_sha256
    )
    assert output.loc[0, "cost_catalogue_active_records_sha256"] == (
        catalogue.metadata.active_records_sha256
    )


def test_monte_carlo_same_seed_is_reproducible_and_reports_quantiles() -> None:
    city_data = load_city_data(CITIES)
    catalogue = load_cost_catalogue(COSTS)
    bundle = build_analysis_bundle(
        default_plan_config(city_data, catalogue),
        city_data,
        catalogue,
    )
    first = run_uncertainty(bundle.selected.configuration, 1_600, 30, 12345)
    second = run_uncertainty(bundle.selected.configuration, 1_600, 30, 12345)
    pd.testing.assert_frame_equal(first.runs, second.runs)
    assert first.requested_runs == 30
    assert first.valid_runs + first.failed_runs == 30
    assert first.npv_p10_pkr <= first.npv_median_pkr <= first.npv_p90_pkr
    assert first.leading_drivers
    assert "not a prediction" in first.warning
