from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from greeninvest.core.models import (
    BatteryPurpose,
    CustomerType,
    RequirementMode,
)
from greeninvest.services.cost_catalogue_service import (
    CatalogueValidationError,
    CostCatalogue,
    load_cost_catalogue,
)
from greeninvest.services.data_service import load_city_data
from greeninvest.services.profile_service import default_plan_config, seasonal_values
from greeninvest.services.scenario_service import build_analysis_bundle

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CITY_DATA = PROJECT_ROOT / "data" / "city_pvout.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "outputs" / "pricing_impact_v3.csv"


@dataclass(frozen=True)
class ImpactFixture:
    fixture_id: str
    city: str
    customer_type: CustomerType
    average_monthly_kwh: float
    current_bill_pkr: float
    budget_pkr: float
    backup_required: bool


def _default_fixtures() -> tuple[ImpactFixture, ...]:
    return (
        ImpactFixture(
            "household-lahore",
            "Lahore",
            CustomerType.HOUSEHOLD,
            600,
            33_000,
            1_500_000,
            False,
        ),
        ImpactFixture(
            "backup-rawalpindi",
            "Rawalpindi",
            CustomerType.HOUSEHOLD,
            1_100,
            70_000,
            3_000_000,
            True,
        ),
        ImpactFixture(
            "office-karachi",
            "Karachi",
            CustomerType.OFFICE,
            3_000,
            190_000,
            7_500_000,
            False,
        ),
    )


def _read_fixtures(path: Path | None) -> tuple[ImpactFixture, ...]:
    if path is None:
        return _default_fixtures()
    frame = pd.read_csv(path)
    required = {
        "fixture_id",
        "city",
        "customer_type",
        "average_monthly_kwh",
        "current_bill_pkr",
        "budget_pkr",
        "backup_required",
    }
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Fixture file is missing columns: {sorted(missing)}")
    fixtures = []
    for row in frame.to_dict(orient="records"):
        fixtures.append(
            ImpactFixture(
                fixture_id=str(row["fixture_id"]),
                city=str(row["city"]),
                customer_type=CustomerType(str(row["customer_type"])),
                average_monthly_kwh=float(row["average_monthly_kwh"]),
                current_bill_pkr=float(row["current_bill_pkr"]),
                budget_pkr=float(row["budget_pkr"]),
                backup_required=str(row["backup_required"]).casefold()
                in {"true", "yes", "1"},
            )
        )
    return tuple(fixtures)


def _plan_label(plan) -> str:
    if plan is None:
        return "None"
    return (
        f"{plan.system_size_kw:g} kW solar / "
        f"{plan.battery_size_kwh:g} kWh battery / "
        f"{plan.inverter_rating_kw:g} kW inverter"
    )


def _range_label(bundle) -> str:
    solar = bundle.decision.consumer_decision.solar_decision
    if solar.recommended_range_kw is not None:
        return f"{solar.recommended_range_kw[0]:g}-{solar.recommended_range_kw[1]:g} kW"
    if solar.recommended_size_kw is not None:
        return f"{solar.recommended_size_kw:g} kW"
    return "No priced size"


def _snapshot(bundle) -> dict[str, object]:
    recommendations = bundle.recommendations
    consumer = bundle.decision.consumer_decision
    selected_evaluation = bundle.selected_evaluation
    return {
        "selected_plan_cost_pkr": bundle.selected.upfront_cost_pkr,
        "best_financial_configuration": _plan_label(
            recommendations.financial_plan if recommendations else None
        ),
        "recommended_solar_range": _range_label(bundle),
        "battery_financial_status": consumer.battery_financial_decision.status.value,
        "backup_compliant_configuration": _plan_label(
            recommendations.backup_compliant_plan if recommendations else None
        ),
        "combined_feasibility": (
            "Feasible"
            if recommendations and recommendations.combined_plan is not None
            else "No feasible combined plan"
        ),
        "cash_npv_pkr": bundle.selected.cash_npv_pkr,
        "irr_percent": bundle.selected.irr_percent,
        "simple_payback_years": bundle.selected.simple_payback_years,
        "discounted_payback_years": bundle.selected.discounted_payback_years,
        "annual_bill_after_solar_pkr": bundle.selected.first_year_bill_after_pkr,
        "pricing_confidence": (
            selected_evaluation.price_confidence
            if selected_evaluation is not None
            else "Unavailable"
        ),
        "overall_verdict": bundle.decision.overall_verdict.value,
        "pricing_methods": (
            "; ".join(
                dict.fromkeys(
                    evidence.pricing_method
                    for evidence in selected_evaluation.price_evidence
                )
            )
            if selected_evaluation is not None
            else "UNPRICED"
        ),
    }


def _configuration_for_fixture(city_data, catalogue, fixture: ImpactFixture):
    config = default_plan_config(city_data, catalogue)
    monthly = seasonal_values(
        fixture.customer_type.value,
        fixture.average_monthly_kwh,
    )
    return replace(
        config,
        city=fixture.city,
        customer_type=fixture.customer_type,
        monthly_consumption_kwh=monthly,
        quick_monthly_consumption_kwh=monthly,
        current_average_monthly_bill_pkr=fixture.current_bill_pkr,
        budget_pkr=fixture.budget_pkr,
        battery_required=fixture.backup_required,
        battery_purpose=(
            BatteryPurpose.FINANCIAL_AND_BACKUP
            if fixture.backup_required
            else BatteryPurpose.FINANCIAL
        ),
        backup_requirement_mode=(
            RequirementMode.MANDATORY
            if fixture.backup_required
            else RequirementMode.NOT_REQUIRED
        ),
    )


def compare_catalogues(
    old_catalogue: CostCatalogue,
    new_catalogue: CostCatalogue,
    *,
    city_data_path: Path,
    fixtures: tuple[ImpactFixture, ...],
    cost_change_threshold_percent: float,
) -> pd.DataFrame:
    city_data = load_city_data(city_data_path)
    rows: list[dict[str, object]] = []
    for fixture in fixtures:
        try:
            old_config = _configuration_for_fixture(
                city_data,
                old_catalogue,
                fixture,
            )
            new_config = _configuration_for_fixture(
                city_data,
                new_catalogue,
                fixture,
            )
            old_bundle = build_analysis_bundle(
                old_config,
                city_data,
                old_catalogue,
            )
            new_bundle = build_analysis_bundle(
                new_config,
                city_data,
                new_catalogue,
            )
            old = _snapshot(old_bundle)
            new = _snapshot(new_bundle)
            old_cost = float(old["selected_plan_cost_pkr"])
            new_cost = float(new["selected_plan_cost_pkr"])
            cost_change = (
                (new_cost - old_cost) / old_cost * 100 if old_cost > 0 else math.nan
            )
            rows.append(
                {
                    "fixture_id": fixture.fixture_id,
                    "status": "Pass",
                    "old_catalogue_file_sha256": old_catalogue.metadata.file_sha256,
                    "new_catalogue_file_sha256": new_catalogue.metadata.file_sha256,
                    "old_active_records_sha256": (
                        old_catalogue.metadata.active_records_sha256
                    ),
                    "new_active_records_sha256": (
                        new_catalogue.metadata.active_records_sha256
                    ),
                    **{f"old_{key}": value for key, value in old.items()},
                    **{f"new_{key}": value for key, value in new.items()},
                    "selected_cost_change_percent": cost_change,
                    "cost_change_above_threshold": (
                        math.isfinite(cost_change)
                        and abs(cost_change) > cost_change_threshold_percent
                    ),
                    "verdict_changed": (
                        old["overall_verdict"] != new["overall_verdict"]
                    ),
                    "recommended_size_changed": (
                        old["recommended_solar_range"] != new["recommended_solar_range"]
                    ),
                    "newly_unpriced": (
                        "UNPRICED" not in str(old["pricing_methods"])
                        and "UNPRICED" in str(new["pricing_methods"])
                    ),
                    "old_stale_active_records": (
                        old_catalogue.metadata.stale_record_count
                    ),
                    "new_stale_active_records": (
                        new_catalogue.metadata.stale_record_count
                    ),
                    "error": "",
                }
            )
        except (ValueError, ArithmeticError, OverflowError) as exc:
            rows.append(
                {
                    "fixture_id": fixture.fixture_id,
                    "status": "Failed",
                    "old_catalogue_file_sha256": old_catalogue.metadata.file_sha256,
                    "new_catalogue_file_sha256": new_catalogue.metadata.file_sha256,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
    return pd.DataFrame(rows)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Compare two validated GreenInvest default-cost catalogues."
    )
    value.add_argument("--old", type=Path, required=True)
    value.add_argument("--new", type=Path, required=True)
    value.add_argument("--fixtures", type=Path)
    value.add_argument("--city-data", type=Path, default=DEFAULT_CITY_DATA)
    value.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    value.add_argument("--cost-change-threshold-percent", type=float, default=10.0)
    value.add_argument("--overwrite", action="store_true")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.output.exists() and not args.overwrite:
        print(
            f"Output exists: {args.output}. Pass --overwrite to replace it.",
            file=sys.stderr,
        )
        return 2
    try:
        old_catalogue = load_cost_catalogue(args.old)
        new_catalogue = load_cost_catalogue(args.new)
        fixtures = _read_fixtures(args.fixtures)
        output = compare_catalogues(
            old_catalogue,
            new_catalogue,
            city_data_path=args.city_data,
            fixtures=fixtures,
            cost_change_threshold_percent=args.cost_change_threshold_percent,
        )
    except (CatalogueValidationError, OSError, ValueError) as exc:
        print(f"Pricing-impact analysis failed safely: {exc}", file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(args.output, index=False)
    failures = int((output["status"] == "Failed").sum()) if not output.empty else 0
    print(f"Wrote {len(output)} fixture result(s) to {args.output}; {failures} failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
