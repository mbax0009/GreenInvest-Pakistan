from __future__ import annotations

from greeninvest.core.models import BillReconciliationResult, PlanConfig, PlanResult


def reconcile_actual_bill(
    config: PlanConfig,
    baseline_plan: PlanResult,
) -> BillReconciliationResult:
    actual = config.current_average_monthly_bill_pkr
    modelled = baseline_plan.first_year_bill_before_pkr / 12
    gap = actual - modelled
    gap_percent = gap / actual * 100 if actual > 0 else 0.0
    threshold = config.bill_reconciliation_warning_threshold_percent
    material = abs(gap_percent) > threshold
    warning = (
        "The simplified tariff model does not closely reproduce your actual "
        "bill. Review fixed charges, taxes, time-of-use rates, demand charges, "
        "or consumption data before relying on the financial recommendation."
        if material
        else "The simplified tariff reconstruction is within the configured tolerance."
    )
    return BillReconciliationResult(
        actual_bill_entered_pkr=actual,
        model_reconstructed_bill_pkr=modelled,
        bill_reconstruction_gap_pkr=gap,
        bill_reconstruction_gap_percent=gap_percent,
        warning_threshold_percent=threshold,
        material_gap=material,
        warning=warning,
        likely_missing_effects=(
            "Fixed monthly charges",
            "Taxes and surcharges",
            "Time-of-use rates",
            "Demand charges",
            "Consumption-period mismatch",
        ),
        financial_confidence="Low" if material else baseline_plan.confidence_level,
    )


__all__ = ["reconcile_actual_bill"]
