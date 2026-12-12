from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, is_dataclass, replace
from datetime import date, datetime
from enum import Enum
from typing import Any

from greeninvest.config.model_version import MODEL_VERSION, OUTPUT_SCHEMA_VERSION
from greeninvest.core.bill_reconciliation import reconcile_actual_bill
from greeninvest.core.bill_targets import build_bill_target_result
from greeninvest.core.confidence import assess_confidence
from greeninvest.core.constraints import (
    has_active_mandatory_requirements,
    has_active_preferences,
)
from greeninvest.core.identifiers import configuration_hash
from greeninvest.core.models import (
    AnalysisBundle,
    ApplianceEntry,
    AuthoritativePlanContract,
    BatteryPurpose,
    BillTargetMode,
    BillTargetRequirementMode,
    CandidateCounts,
    CustomerType,
    DecisionMode,
    DispatchMode,
    EstimateMode,
    ExportSettlementRule,
    FinancingAssumptions,
    LossAssumptions,
    PlanConfig,
    PlanResult,
    PrimaryGoal,
    PurchaseMode,
    RecommendationBundle,
    ReplacementAssumptions,
    RequirementMode,
    SavedExactPlan,
    SavedPlanKind,
    SavedPlanSnapshot,
    SystemArchitecture,
    TariffMode,
)
from greeninvest.core.recommendations import build_v3_decision, build_v3_risks
from greeninvest.services.decision_trace_service import build_decision_trace
from greeninvest.services.plan_contract_service import evaluation_for_plan

VERIFIED_FROZEN_CALCULATION = "Verified frozen calculation"
UNVERIFIED_HISTORICAL_RECORD = "Imported unverified historical record"


def _serialise(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _serialise(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _serialise(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_serialise(item) for item in value]
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value


def _payload_hash(value: Any) -> str:
    canonical = json.dumps(
        _serialise(value),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def plan_result_hash(plan_or_payload: Any) -> str:
    """Return the canonical immutable result identity used by every surface."""
    if is_dataclass(plan_or_payload) and not isinstance(plan_or_payload, type):
        return _payload_hash(_finite_plan(asdict(plan_or_payload)))
    return _payload_hash(plan_or_payload)


def _finite_plan(value: Any) -> Any:
    """Use JSON null for unavailable payback before hashing new records.
    Older frozen dictionaries keep their original integrity calculation.
    """
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _finite_plan(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_finite_plan(v) for v in value]
    return value


def _record_payload_for_hash(payload: dict[str, Any]) -> dict[str, Any]:
    excluded = {
        "integrity_status",
        "integrity_errors",
        "record_integrity_hash",
    }
    return {key: value for key, value in payload.items() if key not in excluded}


def _ledger_close(left: Any, right: Any) -> bool:
    try:
        left_value = float(left)
        right_value = float(right)
    except (TypeError, ValueError):
        return False
    return math.isclose(left_value, right_value, rel_tol=1e-9, abs_tol=1e-6)


def _frozen_ledger_errors(plan: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for index, row in enumerate(plan.get("monthly_energy") or (), start=1):
        generation_use = (
            float(row.get("direct_self_use_kwh", 0))
            + float(row.get("solar_to_battery_kwh", 0))
            + float(row.get("battery_losses_kwh", 0))
            + float(row.get("export_kwh", 0))
            + float(row.get("curtailed_solar_kwh", 0))
        )
        if not _ledger_close(row.get("generation_kwh"), generation_use):
            errors.append(f"Monthly energy row {index} does not balance generation.")
        stored_energy = float(row.get("battery_to_load_kwh", 0)) + float(
            row.get("change_in_stored_energy_kwh", 0)
        )
        if not _ledger_close(row.get("solar_to_battery_kwh"), stored_energy):
            errors.append(f"Monthly energy row {index} does not balance storage.")
        served_load = (
            float(row.get("direct_self_use_kwh", 0))
            + float(row.get("battery_to_load_kwh", 0))
            + float(row.get("grid_import_kwh", 0))
            + float(row.get("outage_unserved_energy_kwh", 0))
        )
        if not _ledger_close(row.get("consumption_kwh"), served_load):
            errors.append(f"Monthly energy row {index} does not balance load.")

    billing = plan.get("billing")
    if isinstance(billing, dict):
        for index, row in enumerate(billing.get("monthly") or (), start=1):
            after_subtotal = (
                float(row.get("grid_import_energy_charge_pkr", 0))
                + float(row.get("fixed_charge_after_pkr", 0))
                + float(row.get("demand_charge_after_pkr", 0))
                + float(row.get("tax_after_pkr", 0))
                + float(row.get("surcharge_after_pkr", 0))
            )
            reconciled = (
                after_subtotal
                - float(row.get("applied_export_credit_pkr", 0))
                + float(row.get("minimum_bill_adjustment_pkr", 0))
            )
            if not _ledger_close(row.get("bill_after_solar_pkr"), reconciled):
                errors.append(f"Monthly billing row {index} does not reconcile.")
            bill_reduction = float(row.get("bill_before_solar_pkr", 0)) - float(
                row.get("bill_after_solar_pkr", 0)
            )
            if not _ledger_close(row.get("gross_bill_reduction_pkr"), bill_reduction):
                errors.append(
                    f"Monthly billing row {index} has an inconsistent reduction."
                )
            if not _ledger_close(
                row.get("eligible_export_credit_pkr"),
                row.get("applied_export_credit_pkr"),
            ):
                errors.append(
                    f"Monthly billing row {index} has an inconsistent export credit."
                )
    return errors


def _frozen_integrity_errors(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    exact_plan = payload.get("exact_plan")
    exact_config = payload.get("exact_configuration")
    if not isinstance(exact_plan, dict) or not isinstance(exact_config, dict):
        return ["The frozen calculation payload is incomplete."]

    result_hash = str(payload.get("result_hash") or "")
    if not result_hash:
        errors.append("The saved result has no result hash.")
    elif result_hash != _payload_hash(exact_plan):
        errors.append("The saved result hash does not match the frozen result.")

    record_hash = str(payload.get("record_integrity_hash") or "")
    if not record_hash:
        errors.append("The saved result has no record integrity hash.")
    elif record_hash != _payload_hash(_record_payload_for_hash(payload)):
        errors.append("The record integrity hash does not match the saved evidence.")

    identifiers = exact_plan.get("identifiers")
    plan_identity = (
        identifiers.get("configuration_hash") if isinstance(identifiers, dict) else None
    )
    if plan_identity != payload.get("calculation_identity"):
        errors.append("The calculation identity does not match the frozen plan.")

    try:
        expected_assumption_identity = configuration_hash(
            plan_config_from_mapping(exact_config)
        )
    except (TypeError, ValueError) as error:
        errors.append(f"The exact configuration cannot be validated: {error}.")
    else:
        historical_identity_matches = (
            "equipment_pricing_mode" not in exact_config
            and "additional_charge_pkr_kwh" not in exact_config
            and payload.get("assumption_identity") == configuration_hash(exact_config)
        )
        if (
            payload.get("assumption_identity") != expected_assumption_identity
            and not historical_identity_matches
        ):
            errors.append("The assumption identity does not match the configuration.")

    ledger = payload.get("component_cost_ledger")
    if not isinstance(ledger, dict):
        errors.append("The component-cost ledger is missing.")
    else:
        for ledger_key, plan_key in (
            ("solar_cost_pkr", "solar_cost_pkr"),
            ("battery_cost_pkr", "battery_cost_pkr"),
            ("architecture_cost_pkr", "architecture_cost_pkr"),
            ("upfront_cost_pkr", "upfront_cost_pkr"),
        ):
            if not _ledger_close(ledger.get(ledger_key), exact_plan.get(plan_key)):
                errors.append(
                    f"The {ledger_key} component ledger value is inconsistent."
                )

    errors.extend(_frozen_ledger_errors(exact_plan))
    return errors


def exact_configuration_for_plan(
    input_config: PlanConfig,
    plan: PlanResult,
) -> PlanConfig:
    base = plan.configuration
    return replace(
        base,
        city=input_config.city,
        province=input_config.province,
        decision_mode=(
            DecisionMode.CHECK_INSTALLER_QUOTE
            if input_config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
            else DecisionMode.RECOMMEND_SYSTEM
        ),
        selected_system_size_kw=plan.system_size_kw,
        solar_quote_pkr=plan.solar_cost_pkr,
        battery_required=plan.battery_size_kwh > 0,
        battery_size_kwh=plan.battery_size_kwh,
        battery_total_cost_pkr=plan.battery_cost_pkr,
        inverter_rating_kw=plan.inverter_rating_kw,
        inverter_surge_rating_kw=plan.inverter_surge_rating_kw,
        pv_inverter_rating_kw=plan.pv_inverter_rating_kw,
        battery_inverter_continuous_kw=plan.battery_inverter_continuous_kw,
        battery_inverter_surge_kw=plan.battery_inverter_surge_kw,
        backup_circuit_continuous_kw=plan.backup_circuit_continuous_kw,
        backup_circuit_surge_kw=plan.backup_circuit_surge_kw,
        system_architecture=plan.system_architecture,
        architecture_cost_pkr=plan.architecture_cost_pkr,
    )


def _counterfactual_for_saved_plan(
    bundle: AnalysisBundle,
    plan: PlanResult,
    *,
    battery_required: bool,
) -> PlanResult | None:
    matches = [
        item.plan
        for item in bundle.retained_evaluations
        if item.priced
        and (item.plan.battery_size_kwh > 0) == battery_required
        and abs(item.plan.system_size_kw - plan.system_size_kw) <= 1e-9
    ]
    if not matches:
        return plan if (plan.battery_size_kwh > 0) == battery_required else None
    return min(
        matches,
        key=lambda item: (
            abs(item.pv_inverter_rating_kw - plan.pv_inverter_rating_kw),
            abs(item.inverter_rating_kw - plan.inverter_rating_kw),
            -item.cash_npv_pkr,
            item.upfront_cost_pkr,
        ),
    )


def build_saved_exact_plan(
    *,
    name: str,
    kind: SavedPlanKind,
    bundle: AnalysisBundle,
    plan: PlanResult,
    saved_at: str,
    calculation_timestamp: str,
) -> SavedExactPlan:
    """Freeze one exact plan with decision evidence rebuilt for that plan."""
    if bundle.plan_contract is None:
        raise ValueError("The analysis has no authoritative primary-plan contract.")
    exact_config = exact_configuration_for_plan(bundle.config, plan)
    evaluation = evaluation_for_plan(plan, bundle.retained_evaluations)
    if evaluation is None:
        raise ValueError("The exact plan is not present in the retained evidence set.")

    solar_only = (
        _counterfactual_for_saved_plan(bundle, plan, battery_required=False)
        if plan.battery_size_kwh > 0
        else plan
    )
    battery_counterfactual = (
        plan
        if plan.battery_size_kwh > 0
        else _counterfactual_for_saved_plan(bundle, plan, battery_required=True)
    )
    mandatory_active = has_active_mandatory_requirements(exact_config)
    bill_target_active = (
        exact_config.effective_average_bill_target_pkr is not None
        or exact_config.effective_peak_bill_target_pkr is not None
    )
    recommendations = RecommendationBundle(
        selected_plan=plan,
        financial_plan=None,
        backup_compliant_plan=(
            plan if evaluation.constraints.backup_hours_met else None
        ),
        combined_plan=plan,
        alternative_plans=[],
        conflict_messages=[],
        no_solution_reason=None,
        mandatory_requirements_active=mandatory_active,
        mandatory_compliant_plan=(
            plan if evaluation.all_mandatory_constraints_met else None
        ),
        closest_non_compliant_plan=(
            None if evaluation.all_mandatory_constraints_met else plan
        ),
        lowest_bill_plan=None,
        lowest_peak_bill_plan=None,
        cheapest_bill_target_plan=(
            plan
            if bill_target_active and evaluation.constraints.bill_target_met
            else None
        ),
        preferences_active=has_active_preferences(exact_config),
        preferences_met_by_primary=True,
        preference_tradeoff_required=False,
    )
    sizing = replace(
        bundle.sizing,
        selected=plan,
        recommended=None,
        quotation_sizes_kw=(plan.system_size_kw,),
        candidate_count=1,
        primary_objective_label="Saved exact plan (not re-optimized)",
        conservative_alternative_kw=None,
        balanced_alternative_kw=None,
        export_heavy_alternative_kw=None,
        primary_is_export_heavy_alternative=False,
    )
    solar_resource_grade = (
        "A"
        if bundle.confidence is not None
        and bundle.confidence.solar_resource.level in {"High", "Moderate"}
        else "B"
    )
    confidence = assess_confidence(
        exact_config,
        solar_resource_confidence=solar_resource_grade,
        catalogue_supported=evaluation.catalogue_supported,
        price_source=evaluation.price_source,
        price_confidence=evaluation.price_confidence,
    )
    bill_target = build_bill_target_result(
        exact_config,
        recommendations,
        evaluation,
        (evaluation,),
        primary_plan=plan,
    )
    bill_reconciliation = reconcile_actual_bill(exact_config, plan)
    decision = build_v3_decision(
        exact_config,
        recommendations,
        evaluation,
        confidence,
        (evaluation,),
        bill_target,
        None,
        sizing,
        solar_only,
        battery_counterfactual,
        bill_reconciliation,
    )
    neutral_headline = "Saved exact plan — frozen historical result"
    neutral_configuration = f"{plan.system_size_kw:g} kW solar" + (
        f" + {plan.battery_size_kwh:g} kWh battery"
        if plan.battery_size_kwh > 0
        else " without battery"
    )
    consumer = decision.consumer_decision
    decision = replace(
        decision,
        headline=neutral_headline,
        recommended_action=(
            "Review this exact frozen result. Re-evaluate it with current data "
            "before making a new purchase decision."
        ),
        recommended_configuration=neutral_configuration,
        recommended_plan=plan,
        consumer_decision=(
            replace(
                consumer,
                headline=neutral_headline,
                recommended_action=(
                    "Review this exact frozen result; it is displayed as saved "
                    "evidence, not as a newly optimized recommendation."
                ),
                recommended_plan=plan,
            )
            if consumer is not None
            else None
        ),
    )
    risks = build_v3_risks(
        exact_config,
        evaluation,
        recommendations,
        confidence,
    )
    decision_evidence = build_decision_trace(exact_config, decision, evaluation)
    snapshot = SavedPlanSnapshot(
        exact_evaluation=evaluation,
        recommendations=recommendations,
        decision=decision,
        sizing=sizing,
        solar_only_counterfactual=solar_only,
        battery_counterfactual=battery_counterfactual,
        risks=risks,
        validation=bundle.validation,
        confidence=confidence,
        bill_target=bill_target,
        quote_assessment=None,
        bill_reconciliation=bill_reconciliation,
        backup_ladder=(),
        cost_catalogue_metadata=bundle.cost_catalogue_metadata,
        load_profile_summary=bundle.load_profile_summary,
        decision_evidence=decision_evidence,
        future_ready_plan=None,
        future_strategies=(),
        city_data_file_sha256=bundle.city_data_file_sha256,
    )
    catalogue = bundle.cost_catalogue_metadata
    return SavedExactPlan(
        name=name,
        kind=kind,
        exact_configuration=exact_config,
        exact_plan=plan,
        snapshot=snapshot,
        saved_at=saved_at,
        calculation_timestamp=calculation_timestamp,
        model_version=MODEL_VERSION,
        result_schema_version=OUTPUT_SCHEMA_VERSION,
        catalogue_file_sha256=getattr(catalogue, "file_sha256", ""),
        catalogue_active_records_sha256=getattr(
            catalogue,
            "active_records_sha256",
            "",
        ),
        tariff_version=exact_config.tariff_version,
        load_profile_hash=exact_config.appliance_inventory_hash,
        calculation_identity=plan.identifiers.configuration_hash,
    )


def analysis_bundle_from_saved_plan(record: SavedExactPlan) -> AnalysisBundle:
    snapshot = record.snapshot
    evaluation = snapshot.exact_evaluation
    if evaluation is None:
        raise ValueError("The saved plan has no exact evaluation evidence.")
    plan = record.exact_plan
    quote_mode = record.kind == SavedPlanKind.INSTALLER_QUOTATION
    contract = AuthoritativePlanContract(
        input_configuration=record.exact_configuration,
        optimizer_seed_plan=plan,
        primary_recommended_plan=None,
        primary_display_plan=plan,
        exact_quote_plan=plan if quote_mode else None,
        mandatory_compliant_plan=(
            plan if evaluation.all_mandatory_constraints_met else None
        ),
        closest_non_compliant_plan=(
            None if evaluation.all_mandatory_constraints_met else plan
        ),
        financial_plan=None,
        backup_compliant_plan=(
            plan if evaluation.constraints.backup_hours_met else None
        ),
        future_ready_plan=snapshot.future_ready_plan,
        export_heavy_alternative=None,
        display_mode="saved_exact",
        status="SAVED EXACT PLAN — FROZEN HISTORICAL RESULT",
        selected_quote_plan=plan if quote_mode else None,
        backup_compliant_alternative=(
            plan if evaluation.constraints.backup_hours_met else None
        ),
        future_ready_alternative=snapshot.future_ready_plan,
        primary_evaluation=evaluation,
        closest_non_compliant_evaluation=(
            None if evaluation.all_mandatory_constraints_met else evaluation
        ),
        exact_quote_evaluation=evaluation if quote_mode else None,
    )
    historical_sizing = replace(
        snapshot.sizing,
        selected=plan,
        recommended=None,
        primary_objective_label="Saved exact plan (not re-optimized)",
        conservative_alternative_kw=None,
        balanced_alternative_kw=None,
        export_heavy_alternative_kw=None,
        primary_is_export_heavy_alternative=False,
    )
    return AnalysisBundle(
        config=record.exact_configuration,
        selected=plan,
        solar_only=snapshot.solar_only_counterfactual,
        selected_with_battery=(
            snapshot.battery_counterfactual if plan.battery_size_kwh > 0 else plan
        ),
        sizing=historical_sizing,
        decision=snapshot.decision,
        risks=snapshot.risks,
        validation=snapshot.validation,
        recommendations=snapshot.recommendations,
        selected_evaluation=evaluation,
        candidate_summaries=(),
        retained_evaluations=(evaluation,),
        confidence=snapshot.confidence,
        candidate_counts=CandidateCounts(
            solar_sizes_generated=1,
            battery_sizes_generated=1,
            inverter_sizes_generated=1,
            naive_combinations=1,
            physically_eligible=1,
            priced_candidates=int(evaluation.priced),
            budget_eligible=int(evaluation.constraints.budget_limit_met),
            fully_evaluated=1,
            fully_compliant=int(
                evaluation.priced and evaluation.all_mandatory_constraints_met
            ),
            compact_summaries_retained=0,
            full_evaluations_retained=1,
        ),
        bill_target=snapshot.bill_target,
        quote_assessment=snapshot.quote_assessment,
        bill_reconciliation=snapshot.bill_reconciliation,
        backup_ladder=snapshot.backup_ladder,
        cost_catalogue_metadata=snapshot.cost_catalogue_metadata,
        load_profile_summary=snapshot.load_profile_summary,
        decision_evidence=snapshot.decision_evidence,
        future_ready_plan=snapshot.future_ready_plan,
        plan_contract=contract,
        future_strategies=snapshot.future_strategies,
        city_data_file_sha256=snapshot.city_data_file_sha256,
    )


def saved_plan_json(record: SavedExactPlan) -> str:
    evaluation = record.snapshot.exact_evaluation
    payload = {
        "schema_version": record.result_schema_version,
        "record_type": "greeninvest_saved_exact_plan",
        "name": record.name,
        "kind": record.kind.value,
        "saved_at": record.saved_at,
        "calculation_timestamp": record.calculation_timestamp,
        "model_version": record.model_version,
        "catalogue_file_sha256": record.catalogue_file_sha256,
        "catalogue_active_records_sha256": record.catalogue_active_records_sha256,
        "tariff_version": record.tariff_version,
        "load_profile_hash": record.load_profile_hash,
        "calculation_identity": record.calculation_identity,
        "city_data_file_sha256": record.exact_configuration.city_data_file_sha256,
        "assumption_identity": configuration_hash(record.exact_configuration),
        "architecture_search_performed": False,
        "component_cost_ledger": {
            "solar_cost_pkr": record.exact_plan.solar_cost_pkr,
            "battery_cost_pkr": record.exact_plan.battery_cost_pkr,
            "architecture_cost_pkr": record.exact_plan.architecture_cost_pkr,
            "upfront_cost_pkr": record.exact_plan.upfront_cost_pkr,
        },
        "price_evidence": (
            _serialise([asdict(item) for item in evaluation.price_evidence])
            if evaluation is not None
            else []
        ),
        "exact_configuration": _serialise(asdict(record.exact_configuration)),
        "exact_plan": _serialise(_finite_plan(asdict(record.exact_plan))),
    }
    payload["result_hash"] = plan_result_hash(payload["exact_plan"])
    payload["record_integrity_hash"] = _payload_hash(_record_payload_for_hash(payload))
    return json.dumps(payload, indent=2, sort_keys=True)


_ENUM_FIELDS = {
    "customer_type": CustomerType,
    "estimate_mode": EstimateMode,
    "primary_goal": PrimaryGoal,
    "decision_mode": DecisionMode,
    "bill_target_mode": BillTargetMode,
    "bill_target_requirement_mode": BillTargetRequirementMode,
    "battery_purpose": BatteryPurpose,
    "dispatch_mode": DispatchMode,
    "backup_requirement_mode": RequirementMode,
    "budget_requirement_mode": RequirementMode,
    "roof_requirement_mode": RequirementMode,
    "export_requirement_mode": RequirementMode,
    "grid_import_requirement_mode": RequirementMode,
    "payback_requirement_mode": RequirementMode,
    "bill_coverage_requirement_mode": RequirementMode,
    "minimum_npv_requirement_mode": RequirementMode,
    "tariff_mode": TariffMode,
    "export_settlement_rule": ExportSettlementRule,
    "system_architecture": SystemArchitecture,
}


def plan_config_from_mapping(mapping: dict[str, Any]) -> PlanConfig:
    values = dict(mapping)
    for field, enum_type in _ENUM_FIELDS.items():
        if field in values:
            values[field] = enum_type(values[field])
    for field in (
        "monthly_consumption_kwh",
        "quick_monthly_consumption_kwh",
        "future_monthly_consumption_kwh",
        "quote_included_components",
        "export_credit_eligible_components",
        "monthly_pv_shares",
    ):
        if field in values:
            values[field] = tuple(values[field])
    if "tariff_tiers" in values:
        values["tariff_tiers"] = tuple(tuple(item) for item in values["tariff_tiers"])
    values["losses"] = LossAssumptions(**values.get("losses", {}))
    values["replacements"] = ReplacementAssumptions(**values.get("replacements", {}))
    financing = dict(values.get("financing", {}))
    if "purchase_mode" in financing:
        financing["purchase_mode"] = PurchaseMode(financing["purchase_mode"])
    values["financing"] = FinancingAssumptions(**financing)
    entries = []
    for raw in values.get("appliance_entries", []):
        item = dict(raw)
        item["active_months"] = tuple(item.get("active_months", ()))
        entries.append(ApplianceEntry(**item))
    values["appliance_entries"] = tuple(entries)
    return PlanConfig(**values)


def imported_saved_plan_config(payload: bytes) -> tuple[str, SavedPlanKind, PlanConfig]:
    decoded = imported_saved_plan_payload(payload)
    name = str(decoded.get("name") or "Imported exact plan").strip()
    kind = SavedPlanKind(decoded.get("kind", SavedPlanKind.RECOMMENDED_PLAN.value))
    config = plan_config_from_mapping(dict(decoded.get("exact_configuration") or {}))
    # Re-evaluation is a fixed-equipment catalogue calculation, not a user
    # quotation and not a new optimizer request.
    config = replace(
        config,
        decision_mode=DecisionMode.REEVALUATE_SAVED_EXACT,
        recommend_size=False,
    )
    return name, kind, config


def imported_saved_plan_payload(payload: bytes) -> dict[str, Any]:
    try:
        decoded = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Saved-plan JSON could not be read: {error}.") from error
    if decoded.get("record_type") != "greeninvest_saved_exact_plan":
        raise ValueError("This file is not a GreenInvest saved exact plan.")
    if not isinstance(decoded.get("exact_configuration"), dict):
        raise ValueError("The saved plan has no exact configuration evidence.")
    if not isinstance(decoded.get("exact_plan"), dict):
        raise ValueError("The saved plan has no frozen result evidence.")
    integrity_errors = _frozen_integrity_errors(decoded)
    decoded["integrity_status"] = (
        UNVERIFIED_HISTORICAL_RECORD
        if integrity_errors
        else VERIFIED_FROZEN_CALCULATION
    )
    decoded["integrity_errors"] = integrity_errors
    return decoded


__all__ = [
    "build_saved_exact_plan",
    "exact_configuration_for_plan",
    "imported_saved_plan_config",
    "imported_saved_plan_payload",
    "plan_config_from_mapping",
    "saved_plan_json",
    "UNVERIFIED_HISTORICAL_RECORD",
    "VERIFIED_FROZEN_CALCULATION",
    "plan_result_hash",
]
