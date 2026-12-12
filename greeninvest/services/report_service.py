from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import asdict
from datetime import date, datetime
from enum import Enum
from typing import Any

from greeninvest.config.model_version import (
    COST_DATA_VERSION,
    COST_ESTIMATION_VERSION,
    MODEL_VERSION,
    OUTPUT_SCHEMA_VERSION,
    SOLAR_RESOURCE_DATA_VERSION,
)
from greeninvest.config.tariffs import (
    COMMERCIAL_TARIFFS,
    INDUSTRIAL_TARIFFS,
    PAKISTAN_CONSUMPTION_SLABS,
    supplied_schedule_fixed_charge,
    tariff_customer_class,
    tariff_disclosure,
    uses_pakistan_consumption_slabs,
)
from greeninvest.core.backup import practical_capacity_range
from greeninvest.core.battery_model import (
    calculate_incremental_battery_finance,
    calculate_lcos,
)
from greeninvest.core.models import AnalysisBundle
from greeninvest.services.inverter_sizing_service import inverter_sizing_evidence
from greeninvest.services.saved_plan_service import (
    exact_configuration_for_plan,
    plan_result_hash,
)


def _serialise(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _serialise(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_serialise(item) for item in value]
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value


def _primary_plan(bundle: AnalysisBundle):
    return (
        (
            bundle.selected_evaluation.plan
            if bundle.selected_evaluation is not None
            else None
        )
        if bundle.plan_contract is not None
        else bundle.selected
    )


def _diagnostic_evaluation(bundle: AnalysisBundle):
    if bundle.plan_contract is not None:
        return bundle.plan_contract.closest_non_compliant_evaluation
    return None


def _tariff_assumptions_payload(config: Any) -> dict[str, Any]:
    uses_slabs = uses_pakistan_consumption_slabs(
        config.tariff_version,
        manual_override=config.tariff_manual_override,
    )
    category = tariff_customer_class(config.customer_type)
    lower = 0
    schedule: list[dict[str, Any]] = []
    if uses_slabs:
        if category == "Residential":
            fixed = supplied_schedule_fixed_charge(
                customer_type=config.customer_type,
                connected_load_kw=config.connection_load_kw,
                residential_phase=config.residential_connection_phase,
            )
            for slab in PAKISTAN_CONSUMPTION_SLABS:
                upper = (
                    None
                    if slab.upper_bound_kwh == float("inf")
                    else int(slab.upper_bound_kwh)
                )
                schedule.append(
                    {
                        "label": slab.label,
                        "lower_kwh": lower,
                        "upper_kwh": upper,
                        "base_rate_pkr_kwh": slab.base_rate_pkr_kwh,
                        "fixed_grid_charge_pkr": fixed,
                    }
                )
                if upper is not None:
                    lower = upper + 1
        else:
            rows = (
                COMMERCIAL_TARIFFS if category == "Commercial" else INDUSTRIAL_TARIFFS
            )
            for row in rows:
                schedule.append(
                    {
                        "label": row.label,
                        "upper_load_kw": (
                            None
                            if row.upper_load_kw == float("inf")
                            else row.upper_load_kw
                        ),
                        "regular_rate_pkr_kwh": row.regular_rate_pkr_kwh,
                        "peak_rate_pkr_kwh": row.peak_rate_pkr_kwh,
                        "offpeak_rate_pkr_kwh": row.offpeak_rate_pkr_kwh,
                        "fixed_charge_pkr_kw_month": row.fixed_charge_pkr_kw_month,
                    }
                )
    return {
        "uses_consumption_slabs": uses_slabs,
        "customer_category": category,
        "connected_load_kw": config.connection_load_kw,
        "residential_connection_phase": config.residential_connection_phase,
        "industrial_time_of_use_meter": config.industrial_time_of_use_meter,
        "selection_method": (
            "Residential units are charged progressively through each applicable band"
            if uses_slabs and category == "Residential"
            else "Connected load selects the commercial category; peak share sets the time-of-use blend"
            if uses_slabs and category == "Commercial"
            else "Connected load and meter type select the industrial energy and fixed charges"
            if uses_slabs
            else "The configured tariff mode is applied to monthly grid imports"
        ),
        "schedule": schedule,
        "disclosure": tariff_disclosure(
            config.tariff_manual_override,
            config.customer_type,
        ),
    }


def _battery_analysis_payload(bundle: AnalysisBundle, primary) -> dict[str, Any] | None:
    evaluation = bundle.selected_evaluation or _diagnostic_evaluation(bundle)
    if evaluation is None:
        return None

    config = bundle.config
    backup = evaluation.backup
    capacity_lower, capacity_upper = practical_capacity_range(
        backup.required_battery_capacity_kwh
    )
    solar_only = bundle.solar_only
    with_battery = bundle.selected_with_battery
    incremental = None
    lcos = None
    if (
        solar_only is not None
        and with_battery is not None
        and with_battery.battery_size_kwh > 0
    ):
        incremental = calculate_incremental_battery_finance(
            solar_only,
            with_battery,
        )
        lcos = calculate_lcos(solar_only, with_battery)

    minimum_soc = max(
        config.battery_minimum_soc_percent,
        100.0 - config.battery_depth_of_discharge_percent,
    )
    outage_window = max(0.0, config.expected_outage_soc_percent - minimum_soc)
    everyday_window = max(
        0.0,
        config.battery_maximum_soc_percent
        - max(minimum_soc, config.battery_reserve_percent),
    )
    weak_month_surplus = None
    if (
        backup.estimated_recharge_days is not None
        and backup.estimated_recharge_days > 0
    ):
        recharge_input_kwh = backup.required_delivered_energy_kwh / max(
            config.battery_efficiency_percent / 100.0,
            0.001,
        )
        weak_month_surplus = recharge_input_kwh / backup.estimated_recharge_days
    battery_plan = (
        with_battery
        if with_battery is not None and with_battery.battery_size_kwh > 0
        else primary
    )
    return {
        "evaluation_role": (
            "primary recommendation"
            if bundle.selected_evaluation is not None
            else "closest non-compliant diagnostic"
        ),
        "formula": {
            "critical_load_kw": config.critical_load_kw,
            "target_hours": config.backup_hours_required,
            "required_delivered_energy_kwh": backup.required_delivered_energy_kwh,
            "efficiency_percent": config.battery_efficiency_percent,
            "temperature_derating_percent": config.battery_temperature_derating_percent,
            "minimum_soc_percent": minimum_soc,
            "maximum_soc_percent": config.battery_maximum_soc_percent,
            "expected_outage_soc_percent": config.expected_outage_soc_percent,
            "reserve_percent": config.battery_reserve_percent,
            "outage_soc_window_percent": outage_window,
            "everyday_soc_window_percent": everyday_window,
            "minimum_usable_battery_kwh": backup.minimum_usable_battery_kwh,
            "required_nominal_battery_kwh": backup.required_battery_capacity_kwh,
            "practical_capacity_lower_kwh": capacity_lower,
            "practical_capacity_upper_kwh": capacity_upper,
        },
        "backup": _serialise(asdict(backup)),
        "power_checks": {
            "critical_continuous_load_kw": config.critical_load_kw,
            "critical_surge_load_kw": config.critical_surge_load_kw,
            "minimum_inverter_continuous_kw": backup.minimum_inverter_kw,
            "minimum_inverter_surge_kw": backup.minimum_inverter_surge_kw,
            "selected_inverter_continuous_kw": (
                battery_plan.battery_inverter_continuous_kw
                if battery_plan is not None
                else 0.0
            ),
            "selected_inverter_surge_kw": (
                battery_plan.battery_inverter_surge_kw
                if battery_plan is not None
                else 0.0
            ),
            "battery_max_discharge_kw": config.battery_max_discharge_kw,
            "continuous_power_pass": backup.inverter_power_sufficient,
            "surge_power_pass": backup.inverter_surge_sufficient,
            "battery_discharge_pass": backup.battery_power_sufficient,
            "battery_energy_pass": backup.battery_energy_sufficient,
        },
        "recharge": {
            "estimated_solar_recharge_hours": backup.estimated_solar_recharge_hours,
            "estimated_recharge_days": backup.estimated_recharge_days,
            "maximum_recharge_days": config.maximum_recharge_days,
            "battery_charge_power_kw": config.battery_charge_power_kw,
            "weak_month_daily_solar_surplus_kwh": weak_month_surplus,
            "recharge_pass": backup.approximate_daily_recharge_met,
            "consecutive_outage_capability": backup.consecutive_outage_capability,
        },
        "solar_only_plan": (
            _primary_plan_payload(solar_only) if solar_only is not None else None
        ),
        "with_battery_plan": (
            _primary_plan_payload(with_battery) if with_battery is not None else None
        ),
        "incremental_finance": (
            _serialise(asdict(incremental)) if incremental is not None else None
        ),
        "lcos": _serialise(asdict(lcos)) if lcos is not None else None,
        "export_impact": (
            {
                "solar_only_export_share_percent": solar_only.export_share_percent,
                "with_battery_export_share_percent": with_battery.export_share_percent,
                "export_share_reduction_percentage_points": (
                    solar_only.export_share_percent - with_battery.export_share_percent
                ),
            }
            if solar_only is not None and with_battery is not None
            else None
        ),
        "cost_breakdown": (
            {
                "solar_cost_pkr": battery_plan.solar_cost_pkr,
                "battery_cost_pkr": battery_plan.battery_cost_pkr,
                "architecture_cost_pkr": battery_plan.architecture_cost_pkr,
                "total_upfront_cost_pkr": battery_plan.upfront_cost_pkr,
            }
            if battery_plan is not None
            else None
        ),
        "lifecycle_assumptions": {
            "analysis_years": config.analysis_years,
            "discount_rate_percent": config.discount_rate_percent,
            "battery_degradation_percent_per_year": config.battery_degradation_percent,
            "battery_technical_life_years": config.battery_technical_life_years,
            "battery_warranty_years": config.replacements.battery_warranty_years,
            "battery_replacement_year": config.replacements.battery_replacement_year,
            "battery_replacement_cost_pkr": config.replacements.battery_replacement_cost_pkr,
        },
    }


def _bill_target_rows(target) -> tuple[tuple[str, Any], ...]:
    return (
        ("bill_target_evaluation_role", target.evaluation_role),
        ("bill_target_configuration_hash", target.evaluation_configuration_hash),
        ("average_bill_target_pkr", target.target_average_bill_pkr or ""),
        ("average_bill_actual_pkr", target.actual_average_bill_pkr),
        ("average_bill_gap_pkr", target.average_gap_pkr),
        ("average_bill_target_met", target.average_target_met),
        ("peak_bill_target_pkr", target.target_peak_bill_pkr or ""),
        ("peak_bill_actual_pkr", target.actual_peak_bill_pkr),
        ("peak_bill_gap_pkr", target.peak_gap_pkr),
        ("peak_bill_target_met", target.peak_target_met),
        ("peak_bill_month", target.peak_month or ""),
    )


def _bill_target_markdown(target) -> list[str]:
    lines = [
        f"Evaluation role: {target.evaluation_role}.",
        f"Configuration hash: `{target.evaluation_configuration_hash}`.",
    ]
    if target.target_average_bill_pkr is not None:
        lines.extend(
            [
                f"Average target: PKR {target.target_average_bill_pkr:,.0f}.",
                f"Average actual: PKR {target.actual_average_bill_pkr:,.0f}.",
                f"Average gap: PKR {target.average_gap_pkr:,.0f}.",
                f"Average status: {'MET' if target.average_target_met else 'NOT MET'}.",
            ]
        )
    if target.target_peak_bill_pkr is not None:
        lines.extend(
            [
                f"Peak target: PKR {target.target_peak_bill_pkr:,.0f}.",
                f"Peak actual: PKR {target.actual_peak_bill_pkr:,.0f}.",
                f"Peak gap: PKR {target.peak_gap_pkr:,.0f}.",
                f"Peak month: {target.peak_month or 'Unavailable'}.",
                f"Peak status: {'MET' if target.peak_target_met else 'NOT MET'}.",
            ]
        )
    return lines


def configuration_json(bundle: AnalysisBundle) -> str:
    primary = _primary_plan(bundle)
    exact_config = (
        exact_configuration_for_plan(bundle.config, primary)
        if primary is not None
        else bundle.config
    )
    payload = {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "model_version": MODEL_VERSION,
        "solar_resource_data_version": SOLAR_RESOURCE_DATA_VERSION,
        "cost_data_version": COST_DATA_VERSION,
        "cost_estimation_version": COST_ESTIMATION_VERSION,
        "cost_catalogue": (
            _serialise(asdict(bundle.cost_catalogue_metadata))
            if bundle.cost_catalogue_metadata is not None
            else None
        ),
        "load_profile": (
            _serialise(asdict(bundle.load_profile_summary))
            if bundle.load_profile_summary is not None
            else None
        ),
        "authoritative_status": (
            bundle.plan_contract.status if bundle.plan_contract is not None else ""
        ),
        "configuration_hash": (
            primary.identifiers.configuration_hash if primary is not None else None
        ),
        "primary_plan": (
            _primary_plan_payload(primary) if primary is not None else None
        ),
        "bill_target": (
            _serialise(asdict(bundle.bill_target))
            if bundle.bill_target is not None
            else None
        ),
        "exact_quote_plan": (
            _primary_plan_payload(bundle.plan_contract.exact_quote_plan)
            if bundle.plan_contract is not None
            and bundle.plan_contract.exact_quote_plan is not None
            else None
        ),
        "quote_assessment": (
            _serialise(asdict(bundle.quote_assessment))
            if bundle.quote_assessment is not None
            else None
        ),
        "configuration": _serialise(asdict(exact_config)),
    }
    return json.dumps(_serialise(payload), indent=2, sort_keys=True, allow_nan=False)


def _primary_plan_payload(plan) -> dict[str, Any]:
    return {
        "configuration_hash": plan.identifiers.configuration_hash,
        "result_hash": plan_result_hash(plan),
        "system_size_kw": plan.system_size_kw,
        "battery_size_kwh": plan.battery_size_kwh,
        "inverter_rating_kw": plan.inverter_rating_kw,
        "inverter_surge_rating_kw": plan.inverter_surge_rating_kw,
        "pv_inverter_rating_kw": plan.pv_inverter_rating_kw,
        "battery_inverter_continuous_kw": plan.battery_inverter_continuous_kw,
        "battery_inverter_surge_kw": plan.battery_inverter_surge_kw,
        "system_architecture": plan.system_architecture.value,
        "inverter_sizing": inverter_sizing_evidence(plan),
        "solar_cost_pkr": plan.solar_cost_pkr,
        "battery_cost_pkr": plan.battery_cost_pkr,
        "architecture_cost_pkr": plan.architecture_cost_pkr,
        "upfront_cost_pkr": plan.upfront_cost_pkr,
        "cash_npv_pkr": plan.cash_npv_pkr,
        "irr_percent": plan.irr_percent,
        "irr_is_ambiguous": plan.irr_is_ambiguous,
        "simple_payback_years": plan.simple_payback_years,
        "first_year_bill_savings_pkr": plan.first_year_bill_savings_pkr,
        "first_year_bill_after_pkr": plan.first_year_bill_after_pkr,
        "bill_after_solar_pkr": plan.first_year_bill_after_pkr,
        "first_year_bill_before_pkr": plan.first_year_bill_before_pkr,
        "first_year_generation_kwh": plan.first_year_generation_kwh,
        "first_year_direct_self_use_kwh": plan.first_year_direct_self_use_kwh,
        "first_year_battery_to_load_kwh": plan.first_year_battery_to_load_kwh,
        "first_year_export_kwh": plan.first_year_export_kwh,
        "first_year_grid_import_kwh": plan.first_year_grid_import_kwh,
        "discounted_payback_years": plan.discounted_payback_years,
        "nominal_net_savings_pkr": plan.nominal_net_savings_pkr,
        "replacement_total_pkr": plan.replacement_total_pkr,
        "solar_fraction_percent": plan.solar_fraction_percent,
        "grid_dependence_percent": plan.grid_dependence_percent,
        "bill_offset_percent": plan.bill_offset_percent,
        "self_consumption_ratio_percent": plan.self_consumption_ratio_percent,
        "export_share_percent": plan.export_share_percent,
        "operational_carbon_self_use_tonnes": plan.operational_carbon_self_use_tonnes,
        "battery_usable_capacity_kwh": plan.battery_usable_capacity_kwh,
        "battery_everyday_usable_capacity_kwh": plan.battery_everyday_usable_capacity_kwh,
        "battery_reserved_backup_capacity_kwh": plan.battery_reserved_backup_capacity_kwh,
        "battery_outage_start_available_kwh": plan.battery_outage_start_available_kwh,
        "dc_ac_ratio": plan.dc_ac_ratio,
        "pv_clipping_loss_kwh": plan.pv_clipping_loss_kwh,
        "warnings": _serialise([asdict(warning) for warning in plan.warnings]),
    }


def report_json(bundle: AnalysisBundle, calculation_timestamp: str | None) -> str:
    return json.dumps(
        report_payload(bundle, calculation_timestamp),
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )


def report_payload(
    bundle: AnalysisBundle, calculation_timestamp: str | None
) -> dict[str, Any]:
    recommendations = bundle.recommendations
    primary = _primary_plan(bundle)
    exact_config = (
        exact_configuration_for_plan(bundle.config, primary)
        if primary is not None
        else bundle.config
    )

    def plan_payload(plan):
        if plan is None:
            return None
        return {
            "configuration_hash": plan.identifiers.configuration_hash,
            "result_hash": plan_result_hash(plan),
            "system_size_kw": plan.system_size_kw,
            "battery_size_kwh": plan.battery_size_kwh,
            "inverter_rating_kw": plan.inverter_rating_kw,
            "pv_inverter_rating_kw": plan.pv_inverter_rating_kw,
            "battery_inverter_continuous_kw": plan.battery_inverter_continuous_kw,
            "battery_inverter_surge_kw": plan.battery_inverter_surge_kw,
            "system_architecture": plan.system_architecture.value,
            "inverter_sizing": inverter_sizing_evidence(plan),
            "upfront_cost_pkr": plan.upfront_cost_pkr,
            "grid_import_kwh": plan.first_year_grid_import_kwh,
            "bill_after_solar_pkr": plan.first_year_bill_after_pkr,
            "cash_npv_pkr": plan.cash_npv_pkr,
            "simple_payback_years": plan.simple_payback_years,
            "solar_fraction_percent": plan.solar_fraction_percent,
            "grid_dependence_percent": plan.grid_dependence_percent,
            "export_share_percent": plan.export_share_percent,
        }

    evidence_evaluation = bundle.selected_evaluation or _diagnostic_evaluation(bundle)
    payload = {
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "model_version": MODEL_VERSION,
        "calculation_timestamp": calculation_timestamp,
        "authoritative_status": (
            bundle.plan_contract.status if bundle.plan_contract is not None else ""
        ),
        "configuration_hash": (
            primary.identifiers.configuration_hash if primary is not None else None
        ),
        "result_hash": plan_result_hash(primary) if primary is not None else None,
        "source_versions": {
            "solar_resource": SOLAR_RESOURCE_DATA_VERSION,
            "cost_data": COST_DATA_VERSION,
            "cost_estimation": COST_ESTIMATION_VERSION,
            "cost_catalogue_schema": getattr(
                bundle.cost_catalogue_metadata,
                "schema_version",
                "",
            ),
            "cost_catalogue_file_sha256": getattr(
                bundle.cost_catalogue_metadata,
                "file_sha256",
                "",
            ),
            "cost_catalogue_active_records_sha256": getattr(
                bundle.cost_catalogue_metadata,
                "active_records_sha256",
                "",
            ),
            "tariff": bundle.config.tariff_version,
        },
        "configuration": _serialise(asdict(exact_config)),
        "tariff_assumptions": _tariff_assumptions_payload(exact_config),
        "decision": _serialise(asdict(bundle.decision)),
        "decision_evidence": _serialise(
            [asdict(item) for item in bundle.decision_evidence]
        ),
        "risks": _serialise([asdict(item) for item in bundle.risks]),
        "validation": _serialise([asdict(item) for item in bundle.validation]),
        "selected_plan": plan_payload(primary),
        "primary_plan": (
            _primary_plan_payload(primary) if primary is not None else None
        ),
        "battery_analysis": _battery_analysis_payload(bundle, primary),
        "bill_target": (
            _serialise(asdict(bundle.bill_target))
            if bundle.bill_target is not None
            else None
        ),
        "exact_quote_plan": (
            plan_payload(bundle.plan_contract.exact_quote_plan)
            if bundle.plan_contract is not None
            else None
        ),
        "quote_assessment": (
            _serialise(asdict(bundle.quote_assessment))
            if bundle.quote_assessment is not None
            else None
        ),
        "closest_non_compliant_plan": plan_payload(
            recommendations.closest_non_compliant_plan if recommendations else None
        ),
        "financial_plan": plan_payload(
            recommendations.financial_plan if recommendations else None
        ),
        "backup_compliant_plan": plan_payload(
            recommendations.backup_compliant_plan if recommendations else None
        ),
        "combined_plan": plan_payload(
            recommendations.combined_plan if recommendations else None
        ),
        "failed_constraints": (
            list(evidence_evaluation.failed_mandatory_constraints)
            if evidence_evaluation
            else []
        ),
        "selected_price_evidence": (
            {
                "role": (
                    "primary recommendation"
                    if bundle.selected_evaluation is not None
                    else "closest non-compliant diagnostic"
                ),
                "source": evidence_evaluation.price_source.value,
                "version": evidence_evaluation.price_version,
                "confidence": evidence_evaluation.price_confidence,
                "basis": evidence_evaluation.cost_basis,
                "components": _serialise(
                    [
                        asdict(evidence)
                        for evidence in evidence_evaluation.price_evidence
                    ]
                ),
            }
            if evidence_evaluation
            else None
        ),
        "candidate_counts": _serialise(asdict(bundle.candidate_counts)),
        "sizing": {
            "objective": bundle.sizing.objective.value,
            "explanation": bundle.sizing.explanation,
            "load_matched_size_kw": bundle.sizing.load_matched_size_kw,
            "budget_matched_size_kw": bundle.sizing.budget_matched_size_kw,
            "fastest_payback_size_kw": bundle.sizing.fastest_payback_size_kw,
            "highest_npv_size_kw": bundle.sizing.highest_npv_size_kw,
            "lowest_export_size_kw": bundle.sizing.lowest_export_size_kw,
            "roof_constrained_size_kw": bundle.sizing.roof_constrained_size_kw,
            "budget_constrained_size_kw": bundle.sizing.budget_constrained_size_kw,
            "future_ready_size_kw": bundle.sizing.future_ready_size_kw,
            "primary_objective_label": bundle.sizing.primary_objective_label,
            "sizing_category": bundle.sizing.sizing_category,
            "primary_generation_ratio": bundle.sizing.primary_generation_ratio,
            "primary_export_share_percent": bundle.sizing.primary_export_share_percent,
            "primary_grid_dependence_percent": bundle.sizing.primary_grid_dependence_percent,
            "conservative_alternative_kw": bundle.sizing.conservative_alternative_kw,
            "balanced_alternative_kw": bundle.sizing.balanced_alternative_kw,
            "export_heavy_alternative_kw": bundle.sizing.export_heavy_alternative_kw,
            "candidate_limit_message": bundle.sizing.candidate_limit_message,
        },
        "recommendation_context": (
            {
                "conflict_messages": recommendations.conflict_messages,
                "no_solution_reason": recommendations.no_solution_reason,
                "mandatory_requirements_active": recommendations.mandatory_requirements_active,
                "additional_budget_required_pkr": recommendations.additional_budget_required_pkr,
                "preferences_active": recommendations.preferences_active,
                "preferences_met_by_primary": recommendations.preferences_met_by_primary,
                "preference_tradeoff_required": recommendations.preference_tradeoff_required,
                "unmet_primary_preferences": list(
                    recommendations.unmet_primary_preferences
                ),
                "lowest_bill_plan": plan_payload(recommendations.lowest_bill_plan),
                "lowest_peak_bill_plan": plan_payload(
                    recommendations.lowest_peak_bill_plan
                ),
                "cheapest_bill_target_plan": plan_payload(
                    recommendations.cheapest_bill_target_plan
                ),
            }
            if recommendations is not None
            else None
        ),
        "bill_reconciliation": (
            _serialise(asdict(bundle.bill_reconciliation))
            if bundle.bill_reconciliation is not None
            else None
        ),
        "backup_ladder": _serialise(
            [asdict(alternative) for alternative in bundle.backup_ladder]
        ),
        "future_strategies": [
            {
                "strategy_code": strategy.strategy_code,
                "label": strategy.label,
                "plan": plan_payload(strategy.plan),
                "start_year": strategy.start_year,
                "incremental_upfront_cost_pkr": strategy.incremental_upfront_cost_pkr,
                "foregone_value_before_start_pkr": strategy.foregone_value_before_start_pkr,
                "discounted_later_expansion_cost_pkr": strategy.discounted_later_expansion_cost_pkr,
                "npv_pkr": strategy.npv_pkr,
                "satisfies_future_power": strategy.satisfies_future_power,
                "explanation": strategy.explanation,
            }
            for strategy in bundle.future_strategies
        ],
        "load_profile": (
            _serialise(asdict(bundle.load_profile_summary))
            if bundle.load_profile_summary is not None
            else None
        ),
        "confidence": (
            _serialise(asdict(bundle.confidence)) if bundle.confidence else None
        ),
        "energy_ledger": (
            _serialise([asdict(row) for row in primary.monthly_energy])
            if primary is not None
            else []
        ),
        "bill_ledger": (
            _serialise([asdict(row) for row in primary.billing.monthly])
            if primary is not None and primary.billing
            else []
        ),
        "limitations": [
            "Monthly screening model; not an hourly dispatch or engineering design.",
            "Illustrative tariffs must be replaced with the applicable bill structure.",
            "Candidate costs require itemised quotations before purchase.",
            "Recommendations assume the selected architecture and do not compare architecture alternatives.",
        ],
    }
    clean: dict[str, Any] = _serialise(payload)
    return clean


def concise_report_markdown(
    bundle: AnalysisBundle,
    calculation_timestamp: str | None,
) -> str:
    selected = _primary_plan(bundle)
    recommendations = bundle.recommendations
    combined = recommendations.combined_plan if recommendations else None
    if selected is None:
        closest = (
            recommendations.closest_non_compliant_plan if recommendations else None
        )
        diagnostic = _diagnostic_evaluation(bundle)
        failed = diagnostic.failed_mandatory_constraints if diagnostic else ()
        lines = [
            "# GreenInvest Pakistan screening report",
            "",
            f"Calculated: {calculation_timestamp or 'Not recorded'}",
            f"Model: {MODEL_VERSION}",
            "",
            "## Decision",
            "",
            "**NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS**",
            "",
            "No primary recommendation was produced.",
        ]
        if closest is not None:
            lines.extend(
                [
                    "",
                    "## Closest non-compliant alternative",
                    "",
                    f"{closest.system_size_kw:g} kW solar + "
                    f"{closest.battery_size_kwh:g} kWh battery.",
                    f"Configuration hash: `{closest.identifiers.configuration_hash}`",
                    f"Result hash: `{plan_result_hash(closest)}`",
                    "Failed mandatory requirements: "
                    + (", ".join(failed) if failed else "See decision evidence."),
                ]
            )
        if bundle.bill_target is not None and bundle.bill_target.target_metric:
            target = bundle.bill_target
            lines.extend(
                [
                    "",
                    "## Closest-alternative bill-target diagnosis",
                    "",
                    *_bill_target_markdown(target),
                    "This is diagnostic only and is not a recommendation.",
                ]
            )
        return "\n".join(lines)
    lines = [
        "# GreenInvest Pakistan screening report",
        "",
        f"Calculated: {calculation_timestamp or 'Not recorded'}",
        f"Configuration hash: `{selected.identifiers.configuration_hash}`",
        f"Result hash: `{plan_result_hash(selected)}`",
        f"Model: {MODEL_VERSION}",
        "",
        "## Decision",
        "",
        f"**{bundle.decision.headline}**",
        "",
        f"Selected: {selected.system_size_kw:g} kW solar + {selected.battery_size_kwh:g} kWh battery.",
        f"Architecture: {selected.system_architecture.value}.",
        f"PV inverter: {selected.pv_inverter_rating_kw:g} kW; battery inverter: {selected.battery_inverter_continuous_kw:g} kW continuous / {selected.battery_inverter_surge_kw:g} kW surge.",
        inverter_sizing_evidence(selected)["explanation"],
        "Capacity screening is not datasheet approval: verify permitted PV power, cold string voltage, MPPT/current limits, temperature derating and battery/BMS compatibility.",
        (
            f"Combined: {combined.system_size_kw:g} kW solar + {combined.battery_size_kwh:g} kWh battery."
            if combined
            else "Combined: no evaluated plan meets every mandatory requirement."
        ),
        "",
        "## Selected-plan results",
        "",
        f"- Annual demand: {bundle.config.annual_consumption_kwh:,.0f} kWh",
        f"- Delivered solar: {selected.first_year_generation_kwh:,.0f} kWh",
        f"- Grid imports: {selected.first_year_grid_import_kwh:,.0f} kWh",
        f"- Bill before / after: PKR {selected.first_year_bill_before_pkr:,.0f} / PKR {selected.first_year_bill_after_pkr:,.0f}",
        f"- Upfront cost: PKR {selected.upfront_cost_pkr:,.0f}",
        f"- Cash NPV: PKR {selected.cash_npv_pkr:,.0f}",
        f"- Confidence: {bundle.decision.confidence_level}",
        (
            f"- Price evidence: {bundle.selected_evaluation.price_source.value} "
            f"({bundle.selected_evaluation.price_confidence})"
            if bundle.selected_evaluation
            else "- Price evidence: not recorded"
        ),
        "",
        "## Limitations",
        "",
        "- Monthly screening estimate; not an engineering design.",
        "- Confirm tariff, load shape, appliance surge, and itemised quotations.",
        "- Recommendations assume the selected architecture and do not compare architecture alternatives.",
    ]
    if bundle.bill_target is not None and bundle.bill_target.target_metric:
        target = bundle.bill_target
        limitations_index = lines.index("## Limitations")
        lines[limitations_index:limitations_index] = [
            "## Bill target",
            "",
            *_bill_target_markdown(target),
            "",
        ]
    return "\n".join(lines)


def summary_csv(bundle: AnalysisBundle) -> str:
    result = _primary_plan(bundle)
    if result is None:
        closest = (
            bundle.recommendations.closest_non_compliant_plan
            if bundle.recommendations is not None
            else None
        )
        diagnostic = _diagnostic_evaluation(bundle)
        rows: list[tuple[str, Any]] = [
            ("model_version", MODEL_VERSION),
            ("schema_version", OUTPUT_SCHEMA_VERSION),
            (
                "authoritative_status",
                "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS",
            ),
            ("primary_plan", ""),
            (
                "closest_non_compliant_configuration_hash",
                closest.identifiers.configuration_hash if closest is not None else "",
            ),
            (
                "closest_non_compliant_result_hash",
                plan_result_hash(closest) if closest is not None else "",
            ),
            (
                "failed_mandatory_requirements",
                "; ".join(
                    diagnostic.failed_mandatory_constraints
                    if diagnostic is not None
                    else ()
                ),
            ),
        ]
        if bundle.bill_target is not None:
            target = bundle.bill_target
            rows.extend(_bill_target_rows(target))
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["field", "value"])
        writer.writerows(rows)
        return output.getvalue()
    rows = [
        ("model_version", MODEL_VERSION),
        ("schema_version", OUTPUT_SCHEMA_VERSION),
        ("configuration_hash", result.identifiers.configuration_hash),
        ("result_hash", plan_result_hash(result)),
        ("run_id", result.identifiers.run_id),
        ("city", bundle.config.city),
        ("customer_type", bundle.config.customer_type.value),
        ("system_size_kw", result.system_size_kw),
        ("battery_size_kwh", result.battery_size_kwh),
        ("pv_inverter_rating_kw", result.pv_inverter_rating_kw),
        (
            "battery_inverter_continuous_kw",
            result.battery_inverter_continuous_kw,
        ),
        ("battery_inverter_surge_kw", result.battery_inverter_surge_kw),
        ("system_architecture", result.system_architecture.value),
        ("upfront_cost_pkr", result.upfront_cost_pkr),
        ("first_year_gross_bill_reduction_pkr", result.first_year_bill_savings_pkr),
        (
            "first_year_net_energy_benefit_pkr",
            result.first_year_net_energy_benefit_pkr,
        ),
        ("first_year_grid_import_kwh", result.first_year_grid_import_kwh),
        ("first_year_bill_before_pkr", result.first_year_bill_before_pkr),
        ("first_year_bill_after_pkr", result.first_year_bill_after_pkr),
        ("simple_payback_years", result.simple_payback_years),
        ("discounted_payback_years", result.discounted_payback_years),
        ("cash_npv_pkr", result.cash_npv_pkr),
        ("self_consumption_ratio_percent", result.self_consumption_ratio_percent),
        ("solar_fraction_percent", result.solar_fraction_percent),
        ("grid_dependence_percent", result.grid_dependence_percent),
        ("export_share_percent", result.export_share_percent),
        ("bill_offset_percent", result.bill_offset_percent),
        ("confidence_level", bundle.decision.confidence_level),
        ("calculation_mode", bundle.config.calculation_mode),
        ("load_input_mode", bundle.config.estimate_mode.value),
        ("load_profile_source", bundle.config.load_data_source),
        ("load_profile_version", bundle.config.load_profile_version),
        ("appliance_inventory_hash", bundle.config.appliance_inventory_hash),
        (
            "cost_catalogue_file_sha256",
            getattr(bundle.cost_catalogue_metadata, "file_sha256", ""),
        ),
        (
            "cost_catalogue_active_records_sha256",
            getattr(bundle.cost_catalogue_metadata, "active_records_sha256", ""),
        ),
        (
            "price_source",
            (
                bundle.selected_evaluation.price_source.value
                if bundle.selected_evaluation
                else ""
            ),
        ),
        (
            "price_confidence",
            (
                bundle.selected_evaluation.price_confidence
                if bundle.selected_evaluation
                else ""
            ),
        ),
        ("cost_estimation_version", COST_ESTIMATION_VERSION),
    ]
    if bundle.bill_target is not None:
        target = bundle.bill_target
        rows.extend(_bill_target_rows(target))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["field", "value"])
    writer.writerows(rows)
    return output.getvalue()
