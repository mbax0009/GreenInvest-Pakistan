from __future__ import annotations

import argparse
import math
import sys
from dataclasses import asdict, replace
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from greeninvest.config.defaults import CUSTOMER_PROFILE_DEFAULT
from greeninvest.config.model_version import MODEL_VERSION
from greeninvest.core.models import BatteryPurpose, CustomerType
from greeninvest.services.data_service import (
    city_details,
    load_city_data,
    load_cost_data,
)
from greeninvest.services.profile_service import default_plan_config, seasonal_values
from greeninvest.services.research_service import (
    DeterministicConfigurationResult,
    calculate_one_configuration,
    with_output_metadata,
)

ROOT = Path(__file__).resolve().parents[2]

LOAD_CATEGORIES = {
    "household-low": (CustomerType.HOUSEHOLD, 300.0),
    "household-medium": (CustomerType.HOUSEHOLD, 600.0),
    "household-high": (CustomerType.HOUSEHOLD, 1_200.0),
    "shop-small": (CustomerType.SHOP, 1_000.0),
    "office-small": (CustomerType.OFFICE, 2_000.0),
    "small-industry": (CustomerType.SMALL_INDUSTRY, 5_000.0),
}


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        description=(
            "Generate a versioned deterministic screening library in city "
            "batches. This is not a Monte Carlo simulation."
        )
    )
    command.add_argument(
        "--city-data",
        type=Path,
        default=ROOT / "data" / "city_pvout.csv",
    )
    command.add_argument(
        "--cost-data",
        type=Path,
        default=ROOT / "data" / "default_costs.csv",
    )
    command.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "scenario_results_v3.parquet",
    )
    command.add_argument(
        "--cashflow-output",
        type=Path,
        default=ROOT / "outputs" / "annual_cashflows_v3.parquet",
    )
    command.add_argument("--city", action="append")
    command.add_argument(
        "--candidate-mode",
        choices=("specified", "grid"),
        default="specified",
        help="Calculate listed configurations or an explicit independent size grid.",
    )
    command.add_argument("--system-size", type=float, action="append")
    command.add_argument("--battery-size", type=float, action="append")
    command.add_argument("--inverter-size", type=float, action="append")
    command.add_argument("--solar-min", type=float, default=5.0)
    command.add_argument("--solar-max", type=float, default=100.0)
    command.add_argument("--solar-step", type=float, default=5.0)
    command.add_argument("--battery-min", type=float, default=0.0)
    command.add_argument("--battery-max", type=float, default=100.0)
    command.add_argument("--battery-step", type=float, default=5.0)
    command.add_argument("--inverter-min", type=float, default=5.0)
    command.add_argument("--inverter-max", type=float, default=100.0)
    command.add_argument("--inverter-step", type=float, default=5.0)
    command.add_argument(
        "--monthly-consumption",
        action="append",
        help=(
            "Independent load scenario: one average monthly kWh value or twelve "
            "comma-separated January-to-December values. May be repeated."
        ),
    )
    command.add_argument(
        "--load-category",
        action="append",
        choices=tuple(LOAD_CATEGORIES),
    )
    command.add_argument("--load-min", type=float)
    command.add_argument("--load-max", type=float)
    command.add_argument("--load-step", type=float)
    command.add_argument(
        "--customer-profile",
        action="append",
        choices=tuple(
            item.value for item in CustomerType if item != CustomerType.CUSTOM
        ),
    )
    command.add_argument("--model-version", default=MODEL_VERSION)
    command.add_argument("--overwrite", action="store_true")
    return command


def _inclusive_grid(
    minimum: float,
    maximum: float,
    step: float,
    *,
    allow_zero: bool,
) -> tuple[float, ...]:
    lower_bound = 0.0 if allow_zero else 1e-9
    if minimum < lower_bound or maximum < minimum or step <= 0:
        raise ValueError(
            "Grid bounds must be non-negative, ordered, and use a positive step."
        )
    count = int(math.floor((maximum - minimum) / step + 1e-9))
    values = [minimum + index * step for index in range(count + 1)]
    if not values or abs(values[-1] - maximum) > 1e-9:
        values.append(maximum)
    return tuple(sorted({round(float(value), 6) for value in values}))


def _size_grids(
    args: argparse.Namespace,
) -> tuple[
    tuple[float, ...],
    tuple[float, ...],
    tuple[float, ...],
]:
    if args.candidate_mode == "grid":
        if args.system_size or args.battery_size or args.inverter_size:
            raise ValueError(
                "Use either listed sizes in specified mode or min/max/step values "
                "in grid mode, not both."
            )
        return (
            _inclusive_grid(
                args.solar_min,
                args.solar_max,
                args.solar_step,
                allow_zero=False,
            ),
            _inclusive_grid(
                args.battery_min,
                args.battery_max,
                args.battery_step,
                allow_zero=True,
            ),
            _inclusive_grid(
                args.inverter_min,
                args.inverter_max,
                args.inverter_step,
                allow_zero=False,
            ),
        )
    solar = tuple(sorted(set(args.system_size or (5.0,))))
    battery = tuple(sorted(set(args.battery_size or (0.0, 5.0))))
    inverter = tuple(sorted(set(args.inverter_size or (5.0,))))
    if min(solar) <= 0 or min(battery) < 0 or min(inverter) <= 0:
        raise ValueError(
            "Solar and inverter sizes must be positive; battery may be zero."
        )
    return solar, battery, inverter


def _profiles(args: argparse.Namespace) -> tuple[CustomerType, ...]:
    return tuple(
        CustomerType(value)
        for value in (args.customer_profile or (CustomerType.HOUSEHOLD.value,))
    )


def _load_scenarios(
    args: argparse.Namespace,
) -> tuple[tuple[CustomerType, tuple[float, ...], str, str], ...]:
    scenarios: list[tuple[CustomerType, tuple[float, ...], str, str]] = []
    profiles = _profiles(args)
    for raw in args.monthly_consumption or ():
        parts = [part.strip() for part in raw.split(",") if part.strip()]
        if len(parts) not in (1, 12):
            raise ValueError(
                "--monthly-consumption accepts one value or twelve comma-separated values."
            )
        values = tuple(float(part) for part in parts)
        if any(value <= 0 for value in values):
            raise ValueError("Monthly consumption values must be positive.")
        for profile in profiles:
            monthly = (
                seasonal_values(profile.value, values[0])
                if len(values) == 1
                else values
            )
            scenarios.append(
                (
                    profile,
                    monthly,
                    "Explicit research consumption",
                    "explicit",
                )
            )
    for category in args.load_category or ():
        profile, average = LOAD_CATEGORIES[category]
        scenarios.append(
            (
                profile,
                seasonal_values(profile.value, average),
                f"Research load category: {category}",
                category,
            )
        )
    load_grid_requested = any(
        value is not None for value in (args.load_min, args.load_max, args.load_step)
    )
    if load_grid_requested:
        if None in (args.load_min, args.load_max, args.load_step):
            raise ValueError(
                "--load-min, --load-max, and --load-step must be used together."
            )
        load_values = _inclusive_grid(
            args.load_min,
            args.load_max,
            args.load_step,
            allow_zero=False,
        )
        for profile in profiles:
            for average in load_values:
                scenarios.append(
                    (
                        profile,
                        seasonal_values(profile.value, average),
                        "Independent average-monthly consumption grid",
                        "load-grid",
                    )
                )
    if not scenarios:
        for profile in profiles:
            scenarios.append(
                (
                    profile,
                    seasonal_values(profile.value, 600.0),
                    "Default independent research load",
                    "default-600-kwh",
                )
            )
    unique = {
        (profile, monthly, source, category): (
            profile,
            monthly,
            source,
            category,
        )
        for profile, monthly, source, category in scenarios
    }
    return tuple(unique.values())


def _result_row(
    analysis: DeterministicConfigurationResult,
    *,
    load_category: str,
) -> dict[str, object]:
    result = analysis.result
    evaluation = analysis.evaluation
    confidence = analysis.confidence
    return {
        "calculation_type": "specified_configuration",
        "configuration_hash": result.identifiers.configuration_hash,
        "plan_family_id": result.identifiers.plan_family_id,
        "run_id": result.identifiers.run_id,
        "parent_plan_id": result.identifiers.parent_plan_id,
        "city": result.configuration.city,
        "province": result.configuration.province,
        "customer_type": result.configuration.customer_type.value,
        "load_data_source": result.configuration.load_data_source,
        "load_category": load_category,
        "customer_profile": result.configuration.customer_type.value,
        "monthly_consumption_values_kwh": "|".join(
            f"{value:.6f}" for value in result.configuration.monthly_consumption_kwh
        ),
        "average_monthly_consumption_kwh": (
            result.configuration.average_monthly_consumption_kwh
        ),
        "system_size_kw": result.system_size_kw,
        "battery_size_kwh": result.battery_size_kwh,
        "inverter_rating_kw": result.inverter_rating_kw,
        "solar_cost_pkr": result.solar_cost_pkr,
        "battery_total_cost_pkr": result.battery_cost_pkr,
        "upfront_cost_pkr": result.upfront_cost_pkr,
        "annual_consumption_kwh": result.configuration.annual_consumption_kwh,
        "import_tariff_pkr_kwh": result.configuration.import_tariff_pkr_kwh,
        "export_rate_pkr_kwh": result.configuration.export_rate_pkr_kwh,
        "discount_rate_percent": result.configuration.discount_rate_percent,
        "analysis_years": result.configuration.analysis_years,
        "project_lifetime_years": result.configuration.analysis_years,
        "raw_pvout_kwh_per_kw_year": result.raw_pvout_kwh_per_kw_year,
        "delivered_yield_kwh_per_kw_year": (result.delivered_yield_kwh_per_kw_year),
        "total_system_loss_percent": result.total_system_loss_percent,
        "first_year_generation_kwh": result.first_year_generation_kwh,
        "first_year_direct_self_use_kwh": (result.first_year_direct_self_use_kwh),
        "first_year_battery_to_load_kwh": (result.first_year_battery_to_load_kwh),
        "first_year_solar_to_battery_kwh": sum(
            row.solar_to_battery_kwh for row in result.monthly_energy
        ),
        "first_year_battery_losses_kwh": result.first_year_battery_losses_kwh,
        "first_year_export_kwh": result.first_year_export_kwh,
        "first_year_curtailed_solar_kwh": sum(
            row.curtailed_solar_kwh for row in result.monthly_energy
        ),
        "first_year_grid_import_kwh": result.first_year_grid_import_kwh,
        "first_year_gross_bill_reduction_pkr": result.first_year_bill_savings_pkr,
        "first_year_net_energy_benefit_pkr": (result.first_year_net_energy_benefit_pkr),
        "lifetime_self_consumed_kwh": sum(
            row.direct_self_use_kwh + row.battery_to_load_kwh
            for row in result.annual_cashflows
        ),
        "first_year_bill_before_pkr": result.first_year_bill_before_pkr,
        "first_year_bill_after_pkr": result.first_year_bill_after_pkr,
        "cash_npv_pkr": result.cash_npv_pkr,
        "nominal_net_savings_pkr": result.nominal_net_savings_pkr,
        "simple_payback_years": result.simple_payback_years,
        "discounted_payback_years": result.discounted_payback_years,
        "self_consumption_ratio_percent": result.self_consumption_ratio_percent,
        "solar_fraction_percent": result.solar_fraction_percent,
        "grid_dependence_percent": result.grid_dependence_percent,
        "export_share_percent": result.export_share_percent,
        "bill_offset_percent": result.bill_offset_percent,
        "selected_all_mandatory_constraints_met": (
            evaluation.all_mandatory_constraints_met
        ),
        "selected_failed_mandatory_constraints": "|".join(
            evaluation.failed_mandatory_constraints
        ),
        "selected_price_source": evaluation.price_source.value,
        "selected_price_version": evaluation.price_version,
        "selected_price_confidence": evaluation.price_confidence,
        "selected_cost_basis": evaluation.cost_basis,
        "pricing_method": "; ".join(
            dict.fromkeys(
                evidence.pricing_method for evidence in evaluation.price_evidence
            )
        ),
        "price_source_metadata": "; ".join(
            dict.fromkeys(evidence.source for evidence in evaluation.price_evidence)
        ),
        "overall_confidence": confidence.overall.level,
        "load_confidence": confidence.load_data.level,
        "solar_resource_confidence": confidence.solar_resource.level,
        "tariff_confidence": confidence.tariff.level,
        "equipment_cost_confidence": confidence.equipment_cost.level,
        "battery_model_confidence": confidence.battery_model.level,
        "backup_model_confidence": confidence.backup_model.level,
    }


def _cashflow_rows(result) -> list[dict[str, object]]:
    identifiers = asdict(result.identifiers)
    return [
        {
            **identifiers,
            "city": result.configuration.city,
            "system_size_kw": result.system_size_kw,
            "battery_size_kwh": result.battery_size_kwh,
            **asdict(cashflow),
        }
        for cashflow in result.annual_cashflows
    ]


def _write_batch(
    writer: pq.ParquetWriter | None,
    frame: pd.DataFrame,
    path: Path,
    cost_catalogue,
) -> pq.ParquetWriter:
    table = pa.Table.from_pandas(
        with_output_metadata(frame, cost_catalogue=cost_catalogue),
        preserve_index=False,
    )
    if writer is None:
        path.parent.mkdir(parents=True, exist_ok=True)
        writer = pq.ParquetWriter(path, table.schema, compression="zstd")
    writer.write_table(table)
    return writer


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.model_version != MODEL_VERSION:
        print(f"Unsupported model version: {args.model_version}", file=sys.stderr)
        return 2
    for path in (args.output, args.cashflow_output):
        if path.exists() and not args.overwrite:
            print(
                f"Output exists: {path}. Pass --overwrite to replace it.",
                file=sys.stderr,
            )
            return 2
    try:
        cities = load_city_data(args.city_data)
        costs = load_cost_data(args.cost_data)
        if args.city:
            requested = {city.casefold() for city in args.city}
            cities = cities[cities["city"].astype(str).str.casefold().isin(requested)]
        solar_sizes, battery_sizes, inverter_sizes = _size_grids(args)
        load_scenarios = _load_scenarios(args)
        if cities.empty:
            raise ValueError("The selected city or size filters returned no rows.")

        result_writer = None
        cashflow_writer = None
        total = 0
        try:
            for _, city_row in cities.iterrows():
                details = city_details(cities, str(city_row["city"]))
                base = default_plan_config(cities, costs)
                result_rows = []
                cashflow_rows = []
                base_discharge_c_rate = (
                    base.battery_max_discharge_kw / base.battery_size_kwh
                    if base.battery_size_kwh > 0
                    else 0.5
                )
                base_charge_c_rate = (
                    base.battery_charge_power_kw / base.battery_size_kwh
                    if base.battery_size_kwh > 0
                    else 0.5
                )
                for profile, monthly, load_source, load_category in load_scenarios:
                    for size in solar_sizes:
                        for battery_size in battery_sizes:
                            for inverter_size in inverter_sizes:
                                config = replace(
                                    base,
                                    city=str(details["city"]),
                                    province=str(details["province"]),
                                    customer_type=profile,
                                    monthly_consumption_kwh=monthly,
                                    quick_monthly_consumption_kwh=monthly,
                                    load_data_source=load_source,
                                    load_profile=CUSTOMER_PROFILE_DEFAULT[
                                        profile.value
                                    ],
                                    selected_system_size_kw=size,
                                    battery_required=battery_size > 0,
                                    battery_purpose=(
                                        BatteryPurpose.FINANCIAL
                                        if battery_size > 0
                                        else BatteryPurpose.NONE
                                    ),
                                    battery_size_kwh=battery_size,
                                    battery_max_discharge_kw=(
                                        battery_size * base_discharge_c_rate
                                    ),
                                    battery_charge_power_kw=(
                                        battery_size * base_charge_c_rate
                                    ),
                                    inverter_rating_kw=inverter_size,
                                    inverter_surge_rating_kw=inverter_size * 1.5,
                                )
                                analysis = calculate_one_configuration(
                                    config,
                                    cities,
                                    costs,
                                )
                                result_rows.append(
                                    _result_row(
                                        analysis,
                                        load_category=load_category,
                                    )
                                )
                                cashflow_rows.extend(_cashflow_rows(analysis.result))
                                total += 1
                result_writer = _write_batch(
                    result_writer,
                    pd.DataFrame(result_rows),
                    args.output,
                    costs,
                )
                cashflow_writer = _write_batch(
                    cashflow_writer,
                    pd.DataFrame(cashflow_rows),
                    args.cashflow_output,
                    costs,
                )
                print(f"Completed {details['city']}: {len(result_rows)} plans")
        finally:
            if result_writer is not None:
                result_writer.close()
            if cashflow_writer is not None:
                cashflow_writer.close()
    except (FileNotFoundError, ValueError, KeyError) as error:
        print(f"Scenario generation failed: {error}", file=sys.stderr)
        return 2
    print(f"Generated {total:,} deterministic plans: {args.output}")
    print(f"Saved annual cashflows: {args.cashflow_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
