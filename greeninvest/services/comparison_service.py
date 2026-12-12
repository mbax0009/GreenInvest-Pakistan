from __future__ import annotations

import math

import pandas as pd

from greeninvest.core.constraints import mandatory_violation_details
from greeninvest.core.models import (
    AnalysisBundle,
    CandidateEvaluation,
    PlanConfig,
    SavedExactPlan,
)
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.saved_plan_service import plan_result_hash


def _find_evaluation(
    bundle: AnalysisBundle,
    plan,
) -> CandidateEvaluation | None:
    if plan is None:
        return None
    return next(
        (item for item in bundle.retained_evaluations if item.plan is plan),
        None,
    ) or next(
        (
            item
            for item in bundle.retained_evaluations
            if item.plan.identifiers.configuration_hash
            == plan.identifiers.configuration_hash
        ),
        None,
    )


def _peak(plan) -> tuple[float, str]:
    if plan.billing is None or not plan.billing.monthly:
        return plan.first_year_bill_after_pkr / 12, "Unavailable"
    row = max(plan.billing.monthly, key=lambda item: item.bill_after_solar_pkr)
    return row.bill_after_solar_pkr, row.month


def _row(
    role: str,
    evaluation: CandidateEvaluation,
    config: PlanConfig,
) -> dict[str, object]:
    plan = evaluation.plan
    average_bill = plan.first_year_bill_after_pkr / 12
    peak_bill, peak_month = _peak(plan)
    average_target = config.effective_average_bill_target_pkr
    peak_target = config.effective_peak_bill_target_pkr
    price_records = sorted(
        {
            record_id
            for evidence in evaluation.price_evidence
            for record_id in getattr(evidence, "record_ids", ())
        }
    )
    components = sorted(
        {
            component
            for evidence in evaluation.price_evidence
            for component in getattr(evidence, "included_components", ())
        }
    )
    violations = mandatory_violation_details(evaluation, config)
    return {
        "Role": role,
        "Mandatory compliance": (
            "PASS"
            if evaluation.all_mandatory_constraints_met
            else "FAIL — diagnostic alternative"
        ),
        "Failed mandatory requirements": (
            ", ".join(evaluation.failed_mandatory_constraints)
            if evaluation.failed_mandatory_constraints
            else "None"
        ),
        "Violation evidence": (
            "; ".join(
                f"{label}: target {target:,.2f}, actual {actual:,.2f}, "
                f"normalized gap {normalized:.3f}"
                for label, target, actual, normalized in violations
            )
            or "None"
        ),
        "Solar size (kW)": plan.system_size_kw,
        "Battery size (kWh)": plan.battery_size_kwh,
        "PV inverter (kW)": plan.pv_inverter_rating_kw,
        "Battery inverter continuous (kW)": (plan.battery_inverter_continuous_kw),
        "Battery inverter surge (kW)": plan.battery_inverter_surge_kw,
        "Architecture": plan.system_architecture.value,
        "Catalogue record IDs": ", ".join(price_records) or "Unavailable",
        "Included components": ", ".join(components) or "None recorded",
        "Upfront cost (PKR)": plan.upfront_cost_pkr,
        "Average bill (PKR/month)": average_bill,
        "Peak bill (PKR/month)": peak_bill,
        "Peak month": peak_month,
        "Average-target gap (PKR)": (
            max(0.0, average_bill - average_target)
            if average_target is not None
            else None
        ),
        "Peak-target gap (PKR)": (
            max(0.0, peak_bill - peak_target) if peak_target is not None else None
        ),
        "Budget gap (PKR)": max(0.0, plan.upfront_cost_pkr - config.budget_pkr),
        "Export share (%)": plan.export_share_percent,
        "Grid imports (kWh/year)": plan.first_year_grid_import_kwh,
        "Backup shortfall (hours)": max(
            0.0,
            config.backup_hours_required - evaluation.backup.estimated_backup_hours,
        ),
        "Cash NPV (PKR)": plan.cash_npv_pkr,
        "Simple payback (years)": plan.simple_payback_years,
        "Configuration hash": plan.identifiers.configuration_hash,
        "Result hash": plan_result_hash(plan),
        "Confidence": evaluation.confidence_level,
        "Price evidence": evaluation.price_source.value,
        "Price confidence": evaluation.price_confidence,
    }


def generate_comparison(
    config: PlanConfig,
    bundle: AnalysisBundle,
    _city_data: pd.DataFrame,
    _cost_data: CostCatalogue,
) -> pd.DataFrame:
    evaluations = list(bundle.retained_evaluations)
    if not evaluations:
        return pd.DataFrame()
    recommendations = bundle.recommendations
    if recommendations is None:
        raise ValueError("The analysis bundle has no recommendation contract.")
    contract = bundle.plan_contract
    if contract is None:
        raise ValueError("The analysis bundle has no authoritative plan contract.")
    primary = contract.primary_evaluation
    financial = _find_evaluation(bundle, recommendations.financial_plan)
    financial_label = (
        "Highest cash-NPV alternative (provisional price)"
        if financial is not None and financial.price_confidence == "Low"
        else "Highest cash-NPV alternative"
    )
    named: list[tuple[str, CandidateEvaluation | None]] = []
    if primary is not None:
        named.append(("Primary recommendation", primary))
    elif contract.closest_non_compliant_evaluation is not None:
        named.append(
            (
                "Closest non-compliant alternative — diagnostic only",
                contract.closest_non_compliant_evaluation,
            )
        )
    named.extend(
        [
            (financial_label, financial),
            (
                "Minimum backup-compliant alternative",
                _find_evaluation(bundle, recommendations.backup_compliant_plan),
            ),
            (
                "Lowest average-bill alternative",
                _find_evaluation(bundle, recommendations.lowest_bill_plan),
            ),
            (
                "Lowest peak-bill alternative",
                _find_evaluation(bundle, recommendations.lowest_peak_bill_plan),
            ),
            (
                "Cheapest bill-target alternative",
                _find_evaluation(bundle, recommendations.cheapest_bill_target_plan),
            ),
        ]
    )
    ranked = [item for item in evaluations if item.priced] or evaluations
    positive = [item for item in ranked if item.plan.cash_npv_pkr >= 0]
    named.extend(
        [
            (
                "Low-budget alternative",
                min(
                    positive or ranked,
                    key=lambda item: item.plan.upfront_cost_pkr,
                ),
            ),
            (
                "Fastest-payback alternative",
                min(
                    ranked,
                    key=lambda item: (
                        item.plan.simple_payback_years
                        if math.isfinite(item.plan.simple_payback_years)
                        else math.inf,
                        -item.plan.cash_npv_pkr,
                    ),
                ),
            ),
            (
                "Lowest-grid-import alternative",
                min(
                    ranked,
                    key=lambda item: (
                        item.plan.first_year_grid_import_kwh,
                        item.plan.upfront_cost_pkr,
                    ),
                ),
            ),
            (
                "Lowest-export alternative",
                min(
                    ranked,
                    key=lambda item: (
                        item.plan.export_share_percent,
                        -item.plan.cash_npv_pkr,
                    ),
                ),
            ),
        ]
    )
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for role, evaluation in named:
        if evaluation is None:
            continue
        identity = evaluation.plan.identifiers.configuration_hash
        if identity in seen:
            continue
        seen.add(identity)
        rows.append(_row(role, evaluation, config))
    return pd.DataFrame(rows)


def generate_saved_plan_comparison(
    saved_plans: dict[str, SavedExactPlan],
    _city_data: pd.DataFrame,
    _cost_data: CostCatalogue,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for name, record in saved_plans.items():
        evaluation = record.snapshot.exact_evaluation
        if evaluation is None:
            continue
        row = _row(name, evaluation, record.exact_configuration)
        row["Saved plan"] = name
        rows.append(row)
    return pd.DataFrame(rows)
