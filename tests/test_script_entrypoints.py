from __future__ import annotations

import importlib
from pathlib import Path

import pandas as pd
import pytest

from greeninvest.cli.generate_scenarios import main as generate_scenarios
from greeninvest.cli.generate_scenarios import parser as scenario_parser
from greeninvest.config.model_version import MODEL_VERSION
from greeninvest.services.research_service import (
    SchemaError,
    migrate_legacy_output,
    read_analysis_table,
)

ROOT = Path(__file__).resolve().parents[1]

V3_OUTPUT_DEFAULTS = {
    "greeninvest.cli.analysis": "analysis_overview_v3.csv",
    "greeninvest.cli.battery_analysis": "battery_summary_v3.csv",
    "greeninvest.cli.battery_break_even_cost": "battery_break_even_v3.csv",
    "greeninvest.cli.break_even_tariff_analysis": "tariff_break_even_v3.csv",
    "greeninvest.cli.monte_carlo_simulation": "portfolio_uncertainty_v3.parquet",
    "greeninvest.cli.optimization_analysis": "objective_ranking_v3.csv",
    "greeninvest.cli.quality_check": "quality_report_v3.csv",
    "greeninvest.cli.sensitivity_analysis": "portfolio_sensitivity_v3.csv",
}


@pytest.mark.parametrize(
    "module_name",
    [
        "greeninvest.cli.analysis",
        "greeninvest.cli.battery_analysis",
        "greeninvest.cli.battery_break_even_cost",
        "greeninvest.cli.break_even_tariff_analysis",
        "greeninvest.cli.generate_scenarios",
        "greeninvest.cli.monte_carlo_simulation",
        "greeninvest.cli.optimization_analysis",
        "greeninvest.cli.quality_check",
        "greeninvest.cli.sensitivity_analysis",
    ],
)
def test_research_script_imports_without_running(
    module_name: str,
) -> None:
    module = importlib.import_module(module_name)

    assert callable(module.main)
    assert callable(module.parser)


@pytest.mark.parametrize(
    ("module_name", "expected_output"),
    V3_OUTPUT_DEFAULTS.items(),
)
def test_research_script_defaults_use_v3_filenames(
    module_name: str,
    expected_output: str,
) -> None:
    module = importlib.import_module(module_name)
    args = module.parser().parse_args([])

    assert args.output.name == expected_output
    assert "_v2" not in module.parser().description.lower()


def test_unversioned_research_data_requires_explicit_migration(
    tmp_path: Path,
) -> None:
    source = tmp_path / "legacy.csv"
    pd.DataFrame([{"npv_pkr": 100}]).to_csv(source, index=False)

    with pytest.raises(SchemaError, match="schema_version"):
        read_analysis_table(source)

    migrated = read_analysis_table(source, allow_legacy=True)
    assert migrated.loc[0, "cash_npv_pkr"] == 100
    assert (
        migrate_legacy_output(pd.DataFrame([{"npv_pkr": 200}])).loc[
            0, "source_schema_version"
        ]
        == "legacy-unversioned"
    )


def test_versioned_generator_writes_filtered_parquet_batches(
    tmp_path: Path,
) -> None:
    result_path = tmp_path / "results.parquet"
    cashflow_path = tmp_path / "cashflows.parquet"
    status = generate_scenarios(
        [
            "--city",
            "Lahore",
            "--system-size",
            "5",
            "--output",
            str(result_path),
            "--cashflow-output",
            str(cashflow_path),
        ]
    )
    results = pd.read_parquet(result_path)
    cashflows = pd.read_parquet(cashflow_path)

    assert status == 0
    assert len(results) == 2
    assert len(cashflows) == 30
    assert results["configuration_hash"].nunique() == 2
    assert results["model_version"].eq(MODEL_VERSION).all()
    assert results["schema_version"].notna().all()


def test_research_loads_vary_independently_from_solar_sizes(tmp_path: Path) -> None:
    result_path = tmp_path / "scenario_results_v3.parquet"
    cashflow_path = tmp_path / "annual_cashflows_v3.parquet"
    status = generate_scenarios(
        [
            "--city",
            "Lahore",
            "--system-size",
            "5",
            "--system-size",
            "10",
            "--battery-size",
            "0",
            "--inverter-size",
            "5",
            "--monthly-consumption",
            "400",
            "--monthly-consumption",
            "900",
            "--output",
            str(result_path),
            "--cashflow-output",
            str(cashflow_path),
        ]
    )
    results = pd.read_parquet(result_path)

    assert status == 0
    assert len(results) == 4
    for _, group in results.groupby("system_size_kw"):
        assert set(group["annual_consumption_kwh"].round(6)) == {4_800.0, 10_800.0}
    for _, group in results.groupby("annual_consumption_kwh"):
        assert set(group["system_size_kw"]) == {5.0, 10.0}


def test_explicit_grid_mode_reaches_100_kw_and_100_kwh(tmp_path: Path) -> None:
    result_path = tmp_path / "scenario_results_v3.parquet"
    cashflow_path = tmp_path / "annual_cashflows_v3.parquet"
    status = generate_scenarios(
        [
            "--city",
            "Lahore",
            "--candidate-mode",
            "grid",
            "--solar-min",
            "95",
            "--solar-max",
            "100",
            "--solar-step",
            "5",
            "--battery-min",
            "95",
            "--battery-max",
            "100",
            "--battery-step",
            "5",
            "--inverter-min",
            "95",
            "--inverter-max",
            "100",
            "--inverter-step",
            "5",
            "--monthly-consumption",
            "500",
            "--output",
            str(result_path),
            "--cashflow-output",
            str(cashflow_path),
        ]
    )
    results = pd.read_parquet(result_path)

    assert status == 0
    assert len(results) == 8
    assert results["system_size_kw"].max() == 100
    assert results["battery_size_kwh"].max() == 100
    assert results["inverter_rating_kw"].max() == 100


def test_grid_mode_defaults_are_not_capped_at_20_kw() -> None:
    args = scenario_parser().parse_args(["--candidate-mode", "grid"])

    assert args.output.name == "scenario_results_v3.parquet"
    assert args.cashflow_output.name == "annual_cashflows_v3.parquet"
    assert args.solar_max == 100
    assert args.battery_max == 100
    assert args.inverter_max == 100


def test_all_v3_research_entrypoints_run_on_generated_v3_data(
    tmp_path: Path,
) -> None:
    source = tmp_path / "scenario_results_v3.parquet"
    cashflows = tmp_path / "annual_cashflows_v3.parquet"
    assert (
        generate_scenarios(
            [
                "--city",
                "Lahore",
                "--system-size",
                "5",
                "--output",
                str(source),
                "--cashflow-output",
                str(cashflows),
            ]
        )
        == 0
    )

    for module_name, filename in V3_OUTPUT_DEFAULTS.items():
        module = importlib.import_module(module_name)
        output = tmp_path / filename
        arguments = ["--input", str(source), "--output", str(output)]
        if module_name == "greeninvest.cli.monte_carlo_simulation":
            arguments.extend(["--simulations", "5"])
        assert module.main(arguments) == 0
        assert output.exists()
        frame = (
            pd.read_parquet(output)
            if output.suffix == ".parquet"
            else pd.read_csv(output)
        )
        assert {
            "model_version",
            "schema_version",
            "tariff_version",
            "cost_data_version",
            "solar_resource_data_version",
            "generated_timestamp_utc",
            "configuration_hash",
        }.issubset(frame.columns)
