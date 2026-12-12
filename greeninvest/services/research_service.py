from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from greeninvest.config.model_version import (
    COST_DATA_VERSION,
    MODEL_VERSION,
    OUTPUT_SCHEMA_VERSION,
    SOLAR_RESOURCE_DATA_VERSION,
)
from greeninvest.config.tariffs import ILLUSTRATIVE_TARIFF
from greeninvest.core.confidence import assess_confidence
from greeninvest.core.models import (
    CandidateEvaluation,
    ConfidenceResult,
    PlanConfig,
    PlanResult,
)
from greeninvest.core.validation import has_errors, validate_plan_config
from greeninvest.services.candidate_service import evaluate_selected_plan
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.data_service import city_details
from greeninvest.services.load_profile_service import apply_authoritative_load_profile


class SchemaError(ValueError):
    """Raised when a research output has no compatible explicit schema."""


@dataclass(frozen=True)
class DeterministicConfigurationResult:
    result: PlanResult
    evaluation: CandidateEvaluation
    confidence: ConfidenceResult


def calculate_one_configuration(
    config: PlanConfig,
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
) -> DeterministicConfigurationResult:
    """Calculate exactly one specified configuration without recommendation search."""
    config, _ = apply_authoritative_load_profile(config)
    validation = validate_plan_config(config)
    if has_errors(validation):
        raise ValueError(
            "; ".join(
                message.message for message in validation if message.level == "error"
            )
        )
    details = city_details(city_data, config.city)
    evaluation = evaluate_selected_plan(
        config,
        float(details["pvout_kwh_per_kw_year"]),
        cost_data,
        solar_resource_confidence=str(details["confidence"]),
    )
    confidence = assess_confidence(
        evaluation.plan.configuration,
        solar_resource_confidence=str(details["confidence"]),
        catalogue_supported=evaluation.catalogue_supported,
        price_source=evaluation.price_source,
        price_confidence=evaluation.price_confidence,
    )
    return DeterministicConfigurationResult(
        result=evaluation.plan,
        evaluation=evaluation,
        confidence=confidence,
    )


LEGACY_RENAMES = {
    "npv_pkr": "cash_npv_pkr",
    "payback_years": "simple_payback_years",
    "total_project_cost_pkr": "upfront_cost_pkr",
    "first_year_exported_kwh": "first_year_export_kwh",
    "first_year_generation_kwh": "first_year_generation_kwh",
}


def _frame_configuration_set_hash(frame: pd.DataFrame) -> str:
    if "configuration_hash" in frame:
        values = sorted(frame["configuration_hash"].dropna().astype(str).unique())
        payload = "|".join(values)
    else:
        payload = frame.to_json(
            orient="records",
            date_format="iso",
            double_precision=15,
        )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _attach_source_set_identity(
    output: pd.DataFrame,
    source: pd.DataFrame,
) -> pd.DataFrame:
    identified = output.copy()
    identified["configuration_hash"] = _frame_configuration_set_hash(source)
    identified["configuration_hash_kind"] = "source-set-sha256"
    return identified


def migrate_legacy_output(frame: pd.DataFrame) -> pd.DataFrame:
    """Explicitly migrate non-financial column names without inventing inputs."""
    migrated = frame.copy()
    for old, new in LEGACY_RENAMES.items():
        if old in migrated and new not in migrated:
            migrated[new] = migrated[old]
    migrated["source_schema_version"] = "legacy-unversioned"
    migrated["schema_version"] = "2.0-explicit-legacy-migration"
    if "configuration_hash" not in migrated:
        migrated["configuration_hash"] = [
            hashlib.sha256(row.to_json(double_precision=15).encode("utf-8")).hexdigest()
            for _, row in migrated.iterrows()
        ]
        migrated["configuration_hash_kind"] = "legacy-row-content-sha256"
    return migrated


def read_analysis_table(
    path: Path,
    *,
    allow_legacy: bool = False,
) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")
    if path.suffix.lower() in {".parquet", ".pq"}:
        frame = pd.read_parquet(path)
    else:
        frame = pd.read_csv(path)
    if "schema_version" not in frame.columns:
        if not allow_legacy:
            raise SchemaError(
                "The input has no schema_version. Regenerate it or pass "
                "--allow-legacy to use the documented, explicit migration."
            )
        frame = migrate_legacy_output(frame)
    return frame


def require_columns(frame: pd.DataFrame, columns: set[str]) -> None:
    missing = columns - set(frame.columns)
    if missing:
        raise SchemaError(
            "Input schema is incompatible; missing columns: "
            + ", ".join(sorted(missing))
        )


def filter_city(frame: pd.DataFrame, city: str | None) -> pd.DataFrame:
    if not city:
        return frame
    require_columns(frame, {"city"})
    filtered = frame[frame["city"].astype(str).str.casefold() == city.casefold()]
    if filtered.empty:
        raise ValueError(f"No rows found for city: {city}")
    return filtered.copy()


def with_output_metadata(
    frame: pd.DataFrame,
    *,
    random_seed: int | None = None,
    cost_catalogue: CostCatalogue | None = None,
) -> pd.DataFrame:
    output = frame.copy()
    if "configuration_hash" not in output:
        output["configuration_hash"] = _frame_configuration_set_hash(frame)
        output["configuration_hash_kind"] = "source-set-sha256"
    elif "configuration_hash_kind" not in output:
        output["configuration_hash_kind"] = "plan-configuration"
    else:
        output["configuration_hash_kind"] = output["configuration_hash_kind"].fillna(
            "plan-configuration"
        )
    output["generated_timestamp_utc"] = datetime.now(UTC).isoformat()
    output["model_version"] = MODEL_VERSION
    output["schema_version"] = OUTPUT_SCHEMA_VERSION
    if "tariff_version" not in output:
        output["tariff_version"] = ILLUSTRATIVE_TARIFF.version
    if "solar_resource_data_version" not in output:
        output["solar_resource_data_version"] = SOLAR_RESOURCE_DATA_VERSION
    if "cost_data_version" not in output:
        output["cost_data_version"] = COST_DATA_VERSION
    if cost_catalogue is not None:
        metadata = cost_catalogue.metadata
        output["cost_catalogue_schema_version"] = metadata.schema_version
        output["cost_catalogue_file_sha256"] = metadata.file_sha256
        output["cost_catalogue_active_records_sha256"] = metadata.active_records_sha256
        output["cost_catalogue_latest_effective_date"] = (
            metadata.latest_effective_date.isoformat()
            if metadata.latest_effective_date is not None
            else ""
        )
    if random_seed is not None:
        output["random_seed"] = random_seed
    return output


def write_analysis_table(
    frame: pd.DataFrame,
    path: Path,
    *,
    overwrite: bool,
    random_seed: int | None = None,
    cost_catalogue: CostCatalogue | None = None,
) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Output exists: {path}. Pass --overwrite to replace it.")
    path.parent.mkdir(parents=True, exist_ok=True)
    output = with_output_metadata(
        frame,
        random_seed=random_seed,
        cost_catalogue=cost_catalogue,
    )
    if path.suffix.lower() in {".parquet", ".pq"}:
        output.to_parquet(path, index=False)
    else:
        output.to_csv(path, index=False)


def battery_summary(frame: pd.DataFrame) -> pd.DataFrame:
    require_columns(
        frame,
        {
            "city",
            "system_size_kw",
            "battery_size_kwh",
            "cash_npv_pkr",
            "simple_payback_years",
            "upfront_cost_pkr",
        },
    )
    battery = frame[frame["battery_size_kwh"].fillna(0) > 0].copy()
    battery["financial_label"] = np.where(
        (battery["cash_npv_pkr"] > 0) & np.isfinite(battery["simple_payback_years"]),
        "Positive project value; incremental battery value still required",
        "Financially weak project",
    )
    columns = [
        "city",
        "system_size_kw",
        "battery_size_kwh",
        "upfront_cost_pkr",
        "cash_npv_pkr",
        "simple_payback_years",
        "financial_label",
    ]
    optional = [
        "configuration_hash",
        "configuration_hash_kind",
        "parent_plan_id",
        "first_year_export_kwh",
        "battery_utilization_percent",
    ]
    return battery[
        columns + [column for column in optional if column in battery]
    ].sort_values("cash_npv_pkr", ascending=False)


def battery_break_even(frame: pd.DataFrame) -> pd.DataFrame:
    require_columns(
        frame,
        {
            "city",
            "system_size_kw",
            "battery_size_kwh",
            "cash_npv_pkr",
        },
    )
    if "parent_plan_id" in frame:
        solar = (
            frame[frame["battery_size_kwh"].fillna(0) <= 0][
                ["parent_plan_id", "cash_npv_pkr"]
            ]
            .drop_duplicates("parent_plan_id")
            .rename(columns={"cash_npv_pkr": "solar_only_npv_pkr"})
        )
        battery = frame[frame["battery_size_kwh"].fillna(0) > 0].merge(
            solar,
            on="parent_plan_id",
            how="left",
            validate="many_to_one",
        )
    else:
        join_keys = [
            column
            for column in (
                "city",
                "system_size_kw",
                "self_consumption_case",
                "monthly_consumption_kwh",
                "import_tariff_pkr_kwh",
                "export_rate_pkr_kwh",
            )
            if column in frame
        ]
        solar = (
            frame[frame["battery_size_kwh"].fillna(0) <= 0][
                [*join_keys, "cash_npv_pkr"]
            ]
            .groupby(join_keys, as_index=False)["cash_npv_pkr"]
            .max()
            .rename(columns={"cash_npv_pkr": "solar_only_npv_pkr"})
        )
        battery = frame[frame["battery_size_kwh"].fillna(0) > 0].merge(
            solar, on=join_keys, how="left", validate="many_to_one"
        )
    battery["incremental_battery_npv_pkr"] = (
        battery["cash_npv_pkr"] - battery["solar_only_npv_pkr"]
    )
    cost_column = next(
        (
            column
            for column in (
                "battery_total_cost_pkr",
                "total_battery_cost_pkr",
            )
            if column in battery
        ),
        None,
    )
    if cost_column is None:
        raise SchemaError(
            "Battery break-even analysis requires an explicit total battery cost."
        )
    battery["break_even_battery_price_pkr"] = (
        battery[cost_column] + battery["incremental_battery_npv_pkr"]
    )
    columns = [
        "city",
        "system_size_kw",
        "battery_size_kwh",
        cost_column,
        "solar_only_npv_pkr",
        "cash_npv_pkr",
        "incremental_battery_npv_pkr",
        "break_even_battery_price_pkr",
    ]
    optional = [
        "configuration_hash",
        "configuration_hash_kind",
        "parent_plan_id",
    ]
    return battery[
        columns + [column for column in optional if column in battery]
    ].dropna()


def tariff_break_even(frame: pd.DataFrame) -> pd.DataFrame:
    require_columns(
        frame,
        {
            "city",
            "system_size_kw",
            "cash_npv_pkr",
            "import_tariff_pkr_kwh",
            "lifetime_self_consumed_kwh",
        },
    )
    output = frame.copy()
    useful = output["lifetime_self_consumed_kwh"].replace(0, np.nan)
    output["nominal_break_even_import_tariff_pkr_kwh"] = (
        output["import_tariff_pkr_kwh"] - output["cash_npv_pkr"] / useful
    ).clip(lower=0)
    output["method_note"] = (
        "Nominal screening threshold; use the live sensitivity service for "
        "discounted user-plan analysis."
    )
    columns = [
        "city",
        "system_size_kw",
        "import_tariff_pkr_kwh",
        "cash_npv_pkr",
        "nominal_break_even_import_tariff_pkr_kwh",
        "method_note",
    ]
    optional = [
        "configuration_hash",
        "configuration_hash_kind",
        "tariff_version",
    ]
    return output[columns + [column for column in optional if column in output]]


def rank_options(frame: pd.DataFrame, objective: str) -> pd.DataFrame:
    require_columns(
        frame,
        {
            "city",
            "system_size_kw",
            "battery_size_kwh",
            "cash_npv_pkr",
            "simple_payback_years",
        },
    )
    analysis_years = (
        frame["project_lifetime_years"]
        if "project_lifetime_years" in frame
        else pd.Series(15, index=frame.index)
    )
    output = frame.copy()
    output["constraint_status"] = np.where(
        (output["cash_npv_pkr"] > 0)
        & (output["simple_payback_years"] <= analysis_years),
        "Passes financial constraints",
        "Trade-off or financially weak",
    )
    if objective == "fastest-payback":
        output = output.sort_values(
            ["simple_payback_years", "cash_npv_pkr"],
            ascending=[True, False],
        )
    elif objective == "lowest-export":
        export_column = (
            "export_share_percent"
            if "export_share_percent" in output
            else "export_share"
        )
        require_columns(output, {export_column})
        output = output.sort_values(
            [export_column, "cash_npv_pkr"], ascending=[True, False]
        )
    elif objective == "low-budget":
        require_columns(output, {"upfront_cost_pkr"})
        output = output.sort_values(
            ["upfront_cost_pkr", "cash_npv_pkr"], ascending=[True, False]
        )
    else:
        output = output.sort_values("cash_npv_pkr", ascending=False)
    output["objective_rank"] = np.arange(1, len(output) + 1)
    return output


def quality_report(frame: pd.DataFrame) -> pd.DataFrame:
    checks: list[dict[str, object]] = [
        {
            "check": "Rows",
            "status": "Information",
            "value": len(frame),
        },
        {
            "check": "Schema version present",
            "status": "Pass" if "schema_version" in frame else "Fail",
            "value": "schema_version",
        },
    ]
    if "configuration_hash" in frame:
        duplicate_count = int(frame["configuration_hash"].duplicated().sum())
        checks.append(
            {
                "check": "Duplicate configuration hashes",
                "status": "Pass" if duplicate_count == 0 else "Review",
                "value": duplicate_count,
            }
        )
    balance_columns = {
        "first_year_generation_kwh",
        "first_year_direct_self_use_kwh",
        "first_year_solar_to_battery_kwh",
        "first_year_export_kwh",
        "first_year_curtailed_solar_kwh",
    }
    if balance_columns <= set(frame):
        error = (
            frame["first_year_generation_kwh"]
            - frame["first_year_direct_self_use_kwh"]
            - frame["first_year_solar_to_battery_kwh"]
            - frame["first_year_export_kwh"]
            - frame["first_year_curtailed_solar_kwh"]
        ).abs()
        checks.append(
            {
                "check": "Maximum first-year energy-balance error",
                "status": "Pass" if float(error.max()) < 1e-6 else "Fail",
                "value": float(error.max()),
            }
        )
    return _attach_source_set_identity(pd.DataFrame(checks), frame)


def portfolio_uncertainty(
    frame: pd.DataFrame,
    *,
    simulations: int,
    random_seed: int,
) -> pd.DataFrame:
    require_columns(
        frame,
        {
            "city",
            "cash_npv_pkr",
            "upfront_cost_pkr",
        },
    )
    if simulations <= 0:
        raise ValueError("Number of simulations must be positive.")
    rng = np.random.default_rng(random_seed)
    sampled = frame.sample(
        n=simulations,
        replace=True,
        random_state=random_seed,
    ).reset_index(drop=True)
    tariff_factor = rng.triangular(0.8, 1.0, 1.3, simulations)
    resource_factor = rng.triangular(0.9, 1.0, 1.1, simulations)
    overrun_factor = rng.triangular(1.0, 1.03, 1.15, simulations)
    base_benefit = sampled["cash_npv_pkr"] + sampled["upfront_cost_pkr"]
    sampled["sampled_tariff_factor"] = tariff_factor
    sampled["sampled_solar_resource_factor"] = resource_factor
    sampled["sampled_installation_overrun_factor"] = overrun_factor
    sampled["simulated_npv_pkr"] = (
        base_benefit * tariff_factor * resource_factor
        - sampled["upfront_cost_pkr"] * overrun_factor
    )
    sampled["simulation_type"] = (
        "Portfolio screening resample; not the user-plan uncertainty model"
    )
    sampled["simulation_run"] = np.arange(1, simulations + 1)
    return sampled


def portfolio_sensitivity(frame: pd.DataFrame) -> pd.DataFrame:
    require_columns(frame, {"cash_npv_pkr", "upfront_cost_pkr"})
    base_benefit = frame["cash_npv_pkr"] + frame["upfront_cost_pkr"]
    rows = []
    for driver, low, high in (
        ("Tariff outlook", 0.8, 1.2),
        ("Solar resource", 0.9, 1.1),
        ("Installation cost", 0.85, 1.15),
    ):
        if driver == "Installation cost":
            low_npv = base_benefit - frame["upfront_cost_pkr"] * high
            high_npv = base_benefit - frame["upfront_cost_pkr"] * low
        else:
            low_npv = base_benefit * low - frame["upfront_cost_pkr"]
            high_npv = base_benefit * high - frame["upfront_cost_pkr"]
        rows.append(
            {
                "driver": driver,
                "lower_factor": low,
                "upper_factor": high,
                "median_lower_npv_pkr": float(low_npv.median()),
                "median_upper_npv_pkr": float(high_npv.median()),
                "median_npv_swing_pkr": float((high_npv - low_npv).median()),
                "method_note": (
                    "Portfolio screening perturbation; user-plan sensitivity "
                    "recalculates the full monthly model."
                ),
            }
        )
    return _attach_source_set_identity(pd.DataFrame(rows), frame)
