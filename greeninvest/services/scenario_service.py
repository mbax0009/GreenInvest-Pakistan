from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from typing import TypeVar

import pandas as pd

from greeninvest.core.bill_reconciliation import reconcile_actual_bill
from greeninvest.core.bill_targets import build_bill_target_result
from greeninvest.core.confidence import assess_confidence
from greeninvest.core.inverter_sizing import automatic_pv_inverter_kw
from greeninvest.core.models import (
    AnalysisBundle,
    BatteryPurpose,
    CandidateCounts,
    CandidateEvaluation,
    CandidateSummary,
    DecisionMode,
    PlanConfig,
    RequirementMode,
    SizingRecommendation,
    SystemArchitecture,
)
from greeninvest.core.recommendations import build_v3_decision, build_v3_risks
from greeninvest.core.sizing import annual_energy_load_match_kw
from greeninvest.core.validation import has_errors, validate_plan_config
from greeninvest.services.backup_ladder_service import build_backup_ladder
from greeninvest.services.candidate_service import (
    build_recommendation_bundle,
    build_sizing_summary,
    candidate_summary,
    evaluate_candidate_summary,
    evaluate_selected_plan,
    generate_compact_candidate_set,
    rebuild_sizing_for_primary,
    select_future_ready_summary,
)
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.data_service import city_details
from greeninvest.services.decision_trace_service import build_decision_trace
from greeninvest.services.future_strategy_service import build_future_load_strategies
from greeninvest.services.load_profile_service import apply_authoritative_load_profile
from greeninvest.services.logging_service import log_exception
from greeninvest.services.plan_contract_service import (
    build_authoritative_plan_contract,
    evaluation_for_plan,
)
from greeninvest.services.quote_service import assess_installer_quote

ProgressCallback = Callable[[str], None]
T = TypeVar("T")


class AnalysisStageError(RuntimeError):
    def __init__(self, stage: str, error: Exception) -> None:
        self.stage = stage
        super().__init__(f"{stage} failed: {error}")


def _stage(
    name: str,
    action: Callable[[], T],
    progress: ProgressCallback | None,
) -> T:
    if progress is not None:
        progress(name)
    try:
        return action()
    except (ValueError, KeyError, TypeError, ArithmeticError, OverflowError) as error:
        log_exception("analysis_stage_failed", stage=name, error=error)
        raise AnalysisStageError(name, error) from error


def recommend_size(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    selected,
) -> SizingRecommendation:
    """Compatibility facade backed by the V3 joint candidate engine."""
    selected_evaluation = evaluate_selected_plan(
        config,
        pvout,
        cost_data,
        solar_resource_confidence="B",
    )
    _, evaluations, _ = generate_compact_candidate_set(
        config,
        pvout,
        cost_data,
        solar_resource_confidence="B",
        selected=selected_evaluation,
    )
    recommendations = build_recommendation_bundle(
        config,
        evaluations,
        selected_evaluation,
    )
    sizing = build_sizing_summary(
        config,
        evaluations,
        selected_evaluation,
        recommendations,
        cost_data,
        pvout,
    )
    primary = next(
        (
            item
            for item in evaluations
            if recommendations.combined_plan is not None
            and item.plan.identifiers.configuration_hash
            == recommendations.combined_plan.identifiers.configuration_hash
        ),
        None,
    )
    return rebuild_sizing_for_primary(config, sizing, primary, evaluations)


def build_recommendation_config(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
) -> PlanConfig:
    del cost_data
    delivered_yield = pvout * (1 - config.losses.total_percent / 100)
    load_match = annual_energy_load_match_kw(
        config.annual_consumption_kwh,
        delivered_yield,
    )
    solar_size = max(0.5, round(load_match * 2) / 2)
    battery_needed = (
        config.backup_requirement_mode != RequirementMode.NOT_REQUIRED
        or config.battery_purpose != BatteryPurpose.NONE
    )
    if battery_needed:
        minimum_soc = max(
            config.battery_minimum_soc_percent,
            100.0 - config.battery_depth_of_discharge_percent,
        )
        usable_fraction = max(
            0.001,
            (config.expected_outage_soc_percent - minimum_soc) / 100,
        )
        required_battery = (
            config.critical_load_kw
            * config.backup_hours_required
            / max(0.001, config.battery_efficiency_percent / 100)
            / usable_fraction
        )
        battery_size = max(5.0, math.ceil(required_battery / 2.5) * 2.5)
    else:
        battery_size = 0.0
    inverter_size = max(
        3.0,
        automatic_pv_inverter_kw(solar_size, config=config),
        math.ceil(config.critical_load_kw * 1.25),
        math.ceil(config.critical_surge_load_kw * 1.1 / 1.5),
    )
    battery_c_rate = 1.0
    battery_discharge_power_kw = battery_size * battery_c_rate
    battery_charge_power_kw = battery_size * battery_c_rate
    return replace(
        config,
        decision_mode=DecisionMode.RECOMMEND_SYSTEM,
        selected_system_size_kw=solar_size,
        solar_quote_pkr=0.0,
        inverter_quote_pkr=0.0,
        battery_required=battery_size > 0,
        battery_size_kwh=battery_size,
        battery_total_cost_pkr=0.0,
        battery_max_discharge_kw=battery_discharge_power_kw,
        battery_charge_power_kw=battery_charge_power_kw,
        inverter_rating_kw=inverter_size,
        inverter_surge_rating_kw=inverter_size * 1.5,
        pv_inverter_rating_kw=0.0,
        battery_inverter_continuous_kw=0.0,
        battery_inverter_surge_kw=0.0,
        system_architecture=(
            SystemArchitecture.SEPARATE_PV_BATTERY
            if battery_size > 0
            else SystemArchitecture.SOLAR_ONLY
        ),
        quote_panel_wattage=0.0,
        quote_panel_quantity=0,
        quote_included_components=(),
        quote_panel_brand="",
        quote_inverter_brand="",
        quote_battery_brand="",
        quote_battery_chemistry="",
        quote_panel_warranty_years=0,
        quote_inverter_warranty_years=0,
        quote_workmanship_warranty_years=0,
        quote_after_sales_note="",
        quote_expected_generation_kwh=0.0,
    )


def build_exact_quote_config(config: PlanConfig) -> PlanConfig:
    """Preserve every quoted equipment and commercial input exactly."""
    return replace(config, decision_mode=DecisionMode.CHECK_INSTALLER_QUOTE)


def build_exact_saved_config(config: PlanConfig) -> PlanConfig:
    """Preserve exact saved equipment while refreshing current assumptions."""
    return replace(config, decision_mode=DecisionMode.REEVALUATE_SAVED_EXACT)


def build_solar_only_counterfactual_config(
    recommendation_config: PlanConfig,
    primary_evaluation: CandidateEvaluation,
) -> PlanConfig:
    """Build the exact same-solar, no-storage counterfactual for a primary plan."""
    plan = primary_evaluation.plan
    return replace(
        recommendation_config,
        decision_mode=DecisionMode.RECOMMEND_SYSTEM,
        selected_system_size_kw=plan.system_size_kw,
        solar_quote_pkr=0.0,
        inverter_quote_pkr=0.0,
        battery_required=False,
        battery_purpose=BatteryPurpose.NONE,
        battery_size_kwh=0.0,
        battery_total_cost_pkr=0.0,
        battery_max_discharge_kw=0.0,
        battery_charge_power_kw=0.0,
        storage_inverter_cost_pkr=0.0,
        pv_inverter_rating_kw=plan.pv_inverter_rating_kw,
        inverter_rating_kw=plan.pv_inverter_rating_kw,
        inverter_surge_rating_kw=max(
            plan.pv_inverter_rating_kw * 1.5,
            recommendation_config.inverter_surge_rating_kw,
        ),
        battery_inverter_continuous_kw=0.0,
        battery_inverter_surge_kw=0.0,
        architecture_cost_pkr=0.0,
        system_architecture=SystemArchitecture.SOLAR_ONLY,
        quote_included_components=(),
        quote_battery_brand="",
        quote_battery_chemistry="",
    )


# Compatibility for existing integrations; new code uses the explicit name.
_optimizer_seed_config = build_recommendation_config


def build_analysis_bundle(
    config: PlanConfig,
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
    *,
    progress: ProgressCallback | None = None,
) -> AnalysisBundle:
    if config.equipment_pricing_mode != "catalogue" and not config.market_snapshot_id:
        from greeninvest.services.market_pricing_service import market_catalogue

        config = replace(config, market_snapshot_id=market_catalogue()["snapshot_id"])
    config, load_profile_summary = _stage(
        "Building electricity-use profile",
        lambda: apply_authoritative_load_profile(config),
        progress,
    )
    details = _stage(
        "Loading current default costs",
        lambda: city_details(city_data, config.city),
        progress,
    )
    config = replace(
        config,
        province=str(details["province"]),
        monthly_pv_shares=details["monthly_pv_shares"],
        city_pvout_kwh_per_kw_year=details["pvout_kwh_per_kw_year"],
        city_data_file_sha256=details["city_data_file_sha256"],
        city_profile_source=details["monthly_profile_source"],
        city_profile_effective_date=details["monthly_profile_effective_date"],
        city_monthly_profile_confidence=details["monthly_profile_confidence"],
    )
    validation = _stage(
        "Validating your information",
        lambda: validate_plan_config(config),
        progress,
    )
    if has_errors(validation):
        error_text = "; ".join(
            message.message for message in validation if message.level == "error"
        )
        raise ValueError(error_text)

    pvout = float(details["pvout_kwh_per_kw_year"])
    exact_saved_reevaluation = (
        config.decision_mode == DecisionMode.REEVALUATE_SAVED_EXACT
    )
    quote_mode = config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
    optimizer_config = build_recommendation_config(config, pvout, cost_data)
    if exact_saved_reevaluation:
        selected_config = build_exact_saved_config(config)
    elif quote_mode:
        selected_config = build_exact_quote_config(config)
    else:
        selected_config = optimizer_config
    selected_evaluation = _stage(
        "Calculating your current plan",
        lambda: evaluate_selected_plan(
            selected_config,
            pvout,
            cost_data,
            solar_resource_confidence=str(details["confidence"]),
        ),
        progress,
    )
    optimizer_seed = (
        selected_evaluation
        if exact_saved_reevaluation
        else _stage(
            "Checking solar sizes",
            lambda: evaluate_selected_plan(
                optimizer_config,
                pvout,
                cost_data,
                solar_resource_confidence=str(details["confidence"]),
            ),
            progress,
        )
    )
    candidate_evaluations: tuple[CandidateEvaluation, ...]
    candidate_summaries: tuple[CandidateSummary, ...]
    if exact_saved_reevaluation:
        candidate_evaluations = (selected_evaluation,)
        candidate_summaries = (
            candidate_summary(
                selected_evaluation,
                config,
                search_inverter_kw=selected_evaluation.plan.inverter_rating_kw,
            ),
        )
        candidate_counts = CandidateCounts(
            solar_sizes_generated=1,
            battery_sizes_generated=1,
            inverter_sizes_generated=1,
            naive_combinations=1,
            physically_eligible=1,
            priced_candidates=int(selected_evaluation.priced),
            budget_eligible=int(selected_evaluation.constraints.budget_limit_met),
            fully_evaluated=1,
            fully_compliant=int(
                selected_evaluation.priced
                and selected_evaluation.all_mandatory_constraints_met
            ),
            compact_summaries_retained=1,
            full_evaluations_retained=1,
        )
    else:
        candidate_summaries, candidate_evaluations, candidate_counts = _stage(
            "Checking battery and inverter options",
            lambda: generate_compact_candidate_set(
                optimizer_config,
                pvout,
                cost_data,
                solar_resource_confidence=str(details["confidence"]),
                selected=optimizer_seed,
            ),
            progress,
        )
    future_ready_plan = None
    future_ready_evaluation = None
    intermediate_evaluation = None
    delivered_yield = pvout * (1 - config.losses.total_percent / 100)
    future_increment = sum(config.future_monthly_consumption_kwh)
    raw_future_ready_size = (
        annual_energy_load_match_kw(
            config.annual_consumption_kwh + future_increment,
            delivered_yield,
        )
        if future_increment > 0 and delivered_yield > 0
        else None
    )
    recommendation_mode = config.decision_mode == DecisionMode.RECOMMEND_SYSTEM
    # Mandatory selection happens only after the exact future-ready candidate
    # has joined the universal evaluated pool.
    recommendation_seed = (
        selected_evaluation if exact_saved_reevaluation else optimizer_seed
    )
    recommendations = _stage(
        "Testing bill, budget and backup requirements",
        lambda: build_recommendation_bundle(
            config,
            candidate_evaluations,
            recommendation_seed,
        ),
        progress,
    )
    if progress is not None:
        progress(
            f"Checked {candidate_counts.fully_evaluated:,} viable equipment combinations"
        )
    sizing = _stage(
        "Ranking viable choices",
        lambda: build_sizing_summary(
            config,
            candidate_evaluations,
            recommendation_seed,
            recommendations,
            cost_data,
            pvout,
        ),
        progress,
    )
    sizing = replace(sizing, candidate_count=len(candidate_summaries))
    preliminary_primary = (
        evaluation_for_plan(recommendations.combined_plan, candidate_evaluations)
        if recommendations.combined_plan is not None
        else None
    )
    future_requested = recommendation_mode and (
        future_increment > 0
        or config.future_maximum_simultaneous_kw > 0
        or config.future_maximum_surge_kw > 0
        or config.future_critical_load_kw > 0
        or config.future_critical_surge_load_kw > 0
    )
    future_summary = (
        select_future_ready_summary(
            config,
            candidate_summaries,
            primary_hash=(
                preliminary_primary.plan.identifiers.configuration_hash
                if preliminary_primary is not None
                else None
            ),
        )
        if future_requested and preliminary_primary is not None
        else None
    )
    if future_summary is not None:
        future_ready_evaluation = next(
            (
                item
                for item in candidate_evaluations
                if item.plan.identifiers.configuration_hash
                == future_summary.configuration_hash
            ),
            None,
        )
        if future_ready_evaluation is None:
            future_ready_evaluation = _stage(
                "Re-evaluating the exact future-ready configuration",
                lambda: evaluate_candidate_summary(
                    optimizer_config,
                    pvout,
                    cost_data,
                    future_summary,
                    solar_resource_confidence=str(details["confidence"]),
                ),
                progress,
            )
            candidate_evaluations = (
                *candidate_evaluations,
                future_ready_evaluation,
            )
        future_ready_plan = future_ready_evaluation.plan

    sizing = replace(
        sizing,
        future_ready_size_kw=(
            future_ready_plan.system_size_kw if future_ready_plan is not None else None
        ),
        raw_future_ready_size_kw=(
            raw_future_ready_size if recommendation_mode else None
        ),
    )

    if preliminary_primary is not None and future_ready_plan is not None:
        current_size = preliminary_primary.plan.system_size_kw
        future_size = future_ready_plan.system_size_kw
        engineering_midpoint = (current_size + future_size) / 2
        intermediate_summary = min(
            (
                item
                for item in candidate_summaries
                if item.priced
                and item.solar_kw > current_size + 1e-9
                and item.solar_kw < future_size - 1e-9
            ),
            key=lambda item: (
                abs(item.solar_kw - engineering_midpoint),
                item.upfront_cost_pkr,
                -item.npv_pkr,
                item.configuration_hash,
            ),
            default=None,
        )
        if intermediate_summary is not None:
            intermediate_evaluation = _stage(
                "Re-evaluating an exact expandable intermediate option",
                lambda: evaluate_candidate_summary(
                    optimizer_config,
                    pvout,
                    cost_data,
                    intermediate_summary,
                    solar_resource_confidence=str(details["confidence"]),
                ),
                progress,
            )
    all_evaluations = candidate_evaluations
    if (
        intermediate_evaluation is not None
        and evaluation_for_plan(
            intermediate_evaluation.plan,
            all_evaluations,
        )
        is None
    ):
        all_evaluations = (*all_evaluations, intermediate_evaluation)
    quote_solar_only_evaluation = None
    if config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE:
        quote_solar_only_config = replace(
            config,
            battery_required=False,
            battery_purpose=BatteryPurpose.NONE,
            battery_size_kwh=0.0,
            battery_total_cost_pkr=0.0,
            battery_inverter_continuous_kw=0.0,
            battery_inverter_surge_kw=0.0,
            storage_inverter_cost_pkr=0.0,
            system_architecture=SystemArchitecture.SOLAR_ONLY,
        )
        quote_solar_only_evaluation = _stage(
            "Separating the quotation's battery value",
            lambda: evaluate_selected_plan(
                quote_solar_only_config,
                pvout,
                cost_data,
                solar_resource_confidence=str(details["confidence"]),
            ),
            progress,
        )
        for quote_evaluation in (selected_evaluation, quote_solar_only_evaluation):
            if evaluation_for_plan(quote_evaluation.plan, all_evaluations) is None:
                all_evaluations = (*all_evaluations, quote_evaluation)

    # Mandatory backup filtering legitimately removes solar-only candidates from
    # the recommendation pool.  Decision separation still requires an exact
    # same-solar counterfactual, so construct it on demand after primary
    # selection rather than pretending it is unavailable.
    if (
        preliminary_primary is not None
        and preliminary_primary.plan.battery_size_kwh > 0
        and config.decision_mode != DecisionMode.CHECK_INSTALLER_QUOTE
    ):
        same_solar_only = next(
            (
                item
                for item in all_evaluations
                if item.priced
                and item.plan.battery_size_kwh <= 0
                and abs(
                    item.plan.system_size_kw - preliminary_primary.plan.system_size_kw
                )
                <= 1e-9
            ),
            None,
        )
        if same_solar_only is None:
            counterfactual_config = build_solar_only_counterfactual_config(
                optimizer_config,
                preliminary_primary,
            )
            same_solar_only = _stage(
                "Evaluating the exact same-solar no-battery counterfactual",
                lambda: evaluate_selected_plan(
                    counterfactual_config,
                    pvout,
                    cost_data,
                    solar_resource_confidence=str(details["confidence"]),
                ),
                progress,
            )
            all_evaluations = (*all_evaluations, same_solar_only)
    sizing = rebuild_sizing_for_primary(
        config,
        sizing,
        preliminary_primary,
        all_evaluations,
    )
    if future_ready_plan is not None:
        sizing = replace(
            sizing,
            future_ready_size_kw=future_ready_plan.system_size_kw,
        )
    plan_contract, solar_only, with_battery = _stage(
        "Building your recommendation",
        lambda: build_authoritative_plan_contract(
            config,
            optimizer_seed_plan=optimizer_seed.plan,
            selected_quote_plan=(
                selected_evaluation.plan
                if config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
                else None
            ),
            sizing=sizing,
            recommendations=recommendations,
            evaluations=all_evaluations,
            future_ready_plan=future_ready_plan,
        ),
        progress,
    )
    primary_evaluation = plan_contract.primary_evaluation
    closest_evaluation = plan_contract.closest_non_compliant_evaluation
    diagnostic_evaluation = closest_evaluation or selected_evaluation
    decision_evaluation = primary_evaluation or diagnostic_evaluation
    confidence = assess_confidence(
        decision_evaluation.plan.configuration,
        solar_resource_confidence=str(details["confidence"]),
        catalogue_supported=decision_evaluation.catalogue_supported,
        price_source=decision_evaluation.price_source,
        price_confidence=decision_evaluation.price_confidence,
    )
    bill_target = build_bill_target_result(
        config,
        recommendations,
        decision_evaluation,
        all_evaluations,
        primary_plan=(
            primary_evaluation.plan if primary_evaluation is not None else None
        ),
    )
    quote_assessment = assess_installer_quote(
        config,
        recommendations,
        selected_evaluation,
        recommended_plan=(
            primary_evaluation.plan if primary_evaluation is not None else None
        ),
    )
    bill_reconciliation = (
        reconcile_actual_bill(config, primary_evaluation.plan)
        if primary_evaluation is not None
        and config.current_average_monthly_bill_pkr > 0
        else None
    )
    backup_ladder = (
        build_backup_ladder(config, solar_only, cost_data)
        if primary_evaluation is not None and solar_only is not None
        else ()
    )
    decision = build_v3_decision(
        config,
        recommendations,
        decision_evaluation,
        confidence,
        all_evaluations,
        bill_target,
        quote_assessment,
        sizing,
        solar_only,
        with_battery,
        bill_reconciliation,
    )
    risks = (
        build_v3_risks(
            config,
            primary_evaluation,
            recommendations,
            confidence,
        )
        if primary_evaluation is not None
        else ()
    )
    decision_evidence = (
        build_decision_trace(config, decision, primary_evaluation)
        if primary_evaluation is not None
        else ()
    )
    future_strategies = (
        build_future_load_strategies(
            config,
            current_plan=primary_evaluation.plan,
            future_ready_plan=future_ready_plan,
            intermediate_plan=(
                intermediate_evaluation.plan
                if intermediate_evaluation is not None
                else None
            ),
        )
        if primary_evaluation is not None
        else ()
    )
    bundle = AnalysisBundle(
        config=config,
        selected=(primary_evaluation.plan if primary_evaluation is not None else None),
        solar_only=solar_only,
        selected_with_battery=with_battery,
        sizing=sizing,
        decision=decision,
        risks=risks,
        validation=validation,
        recommendations=recommendations,
        selected_evaluation=primary_evaluation,
        candidate_summaries=candidate_summaries,
        retained_evaluations=all_evaluations,
        confidence=confidence if primary_evaluation is not None else None,
        candidate_counts=replace(
            candidate_counts,
            full_evaluations_retained=len(all_evaluations),
        ),
        bill_target=bill_target,
        quote_assessment=quote_assessment,
        bill_reconciliation=bill_reconciliation,
        backup_ladder=backup_ladder,
        cost_catalogue_metadata=cost_data.metadata,
        load_profile_summary=load_profile_summary,
        decision_evidence=decision_evidence,
        future_ready_plan=future_ready_plan,
        plan_contract=plan_contract,
        future_strategies=future_strategies,
        city_data_file_sha256=config.city_data_file_sha256,
    )
    return bundle
