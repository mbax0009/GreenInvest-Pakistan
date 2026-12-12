from __future__ import annotations

from greeninvest.core.models import (
    CandidateEvaluation,
    DecisionEvidence,
    DecisionResult,
    PlanConfig,
)


def build_decision_trace(
    config: PlanConfig,
    decision: DecisionResult,
    selected: CandidateEvaluation,
) -> tuple[DecisionEvidence, ...]:
    """Build the complete auditable trace kept outside the consumer summary."""
    assessed_plan_role = "primary authoritative evaluation"
    role_by_key = {
        "solar_installation": "solar-only financial plan",
        "recommended_solar_size": "independent sizing recommendation",
        "battery_financial": "solar-plus-battery versus solar-only",
        "battery_backup": "selected configuration",
        "backup_target": "selected configuration",
        "bill_target": "primary recommendation",
        "budget": assessed_plan_role,
        "backup_budget": "backup-compliant alternative",
        "installer_quote": "selected quotation",
        "combined_feasibility": "combined recommendation",
        "confidence": "evidence quality",
    }
    traces = [
        DecisionEvidence(
            rule_code=f"GI-V3-{component.key.upper().replace('_', '-')}",
            component=component.label,
            status=component.status.value,
            metric_name="Component screening evidence",
            metric_value=component.evidence,
            threshold=component.changes_verdict,
            explanation=component.meaning,
            source_plan_role=role_by_key.get(component.key, "selected configuration"),
            confidence=decision.confidence_level,
        )
        for component in decision.individual_verdicts
    ]
    traces.append(
        DecisionEvidence(
            rule_code="GI-V3-OVERALL",
            component="Overall summary",
            status=decision.overall_verdict.value,
            metric_name="Main action",
            metric_value=decision.recommended_action,
            threshold="Independent component hierarchy",
            explanation=decision.headline,
            source_plan_role="consumer decision",
            confidence=decision.confidence_level,
        )
    )
    traces.extend(
        (
            DecisionEvidence(
                rule_code="GI-V3-BUDGET-SELECTED",
                component=("Primary plan budget"),
                status=(
                    "PASS"
                    if selected.plan.upfront_cost_pkr <= config.budget_pkr
                    else "FAIL"
                ),
                metric_name="Selected upfront cost (PKR)",
                metric_value=selected.plan.upfront_cost_pkr,
                threshold=config.budget_pkr,
                explanation=(
                    f"The {assessed_plan_role} budget is assessed independently "
                    "of full-backup affordability."
                ),
                source_plan_role=assessed_plan_role,
                confidence=selected.price_confidence,
            ),
            DecisionEvidence(
                rule_code="GI-V3-PRICE",
                component="Pricing evidence",
                status="PRICED" if selected.priced else "UNPRICED",
                metric_name="Pricing method",
                metric_value=", ".join(
                    dict.fromkeys(
                        evidence.pricing_method for evidence in selected.price_evidence
                    )
                ),
                threshold="Active catalogue coverage or exact selected quotation",
                explanation=selected.cost_basis,
                source_plan_role="primary authoritative evaluation",
                confidence=selected.price_confidence,
            ),
        )
    )
    return tuple(traces)


__all__ = ["build_decision_trace"]
