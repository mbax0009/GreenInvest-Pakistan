from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, replace
from functools import lru_cache

from greeninvest.config.defaults import DAYS_IN_MONTH
from greeninvest.config.model_version import COST_ESTIMATION_VERSION
from greeninvest.config.system_limits import (
    LARGE_SYSTEM_CUSTOMER_TYPES,
    MAX_LARGE_BATTERY_KWH,
    MAX_LARGE_INVERTER_KW,
    MAX_LARGE_SOLAR_KW,
    MAX_STANDARD_RECOMMENDATION_SOLAR_KW,
)
from greeninvest.core.battery_model import calculate_backup
from greeninvest.core.confidence import assess_confidence
from greeninvest.core.constraints import (
    all_mandatory_constraints_pass,
    evaluate_constraints,
    failed_mandatory_constraints,
    failed_preference_constraints,
    has_active_mandatory_requirements,
    has_active_preferences,
    mandatory_violation_details,
)
from greeninvest.core.inverter_catalogue import (
    connection_phase,
    inverter_for_config,
    listed_inverter_ratings,
)
from greeninvest.core.models import (
    BackupInputs,
    BackupResult,
    BillingResult,
    BillTargetRequirementMode,
    CandidateCounts,
    CandidateEvaluation,
    CandidateSummary,
    DecisionMode,
    MonthlyEnergy,
    PlanConfig,
    PlanResult,
    PriceSource,
    PrimaryGoal,
    RecommendationBundle,
    RequirementMode,
    SizingRecommendation,
)
from greeninvest.core.sizing import annual_energy_load_match_kw, roof_capacity_limit_kw
from greeninvest.core.solar_model import calculate_screening_plan
from greeninvest.services.architecture_service import (
    configure_inverter_architecture,
    resolve_inverter_architecture,
)
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.cost_service import (
    CostEstimate,
    estimate_equipment_cost,
)
from greeninvest.services.load_profile_service import future_monthly_energy_for_year

STANDARD_BATTERY_SIZES_KWH = (
    0.0,
    2.5,
    5.0,
    7.5,
    10.0,
    12.5,
    15.0,
    20.0,
    25.0,
    30.0,
    35.0,
    40.0,
    45.0,
    50.0,
    55.0,
    60.0,
    65.0,
    70.0,
    75.0,
    80.0,
    85.0,
    90.0,
    95.0,
    100.0,
)
STANDARD_INVERTER_SIZES_KW = listed_inverter_ratings("hybrid")


LARGE_SOLAR_ANCHORS_KW = (
    125.0,
    150.0,
    200.0,
    250.0,
    300.0,
    400.0,
    500.0,
    750.0,
    1_000.0,
    1_500.0,
    2_000.0,
    3_000.0,
    4_000.0,
)
LARGE_BATTERY_ANCHORS_KWH = (
    125.0,
    250.0,
    500.0,
    1_000.0,
    2_000.0,
    5_000.0,
    10_000.0,
    20_000.0,
    40_000.0,
    60_000.0,
    100_000.0,
)
LARGE_INVERTER_ANCHORS_KW = (
    125.0,
    250.0,
    500.0,
    750.0,
    1_000.0,
    1_500.0,
    2_000.0,
    3_000.0,
    4_000.0,
    5_000.0,
    6_000.0,
)


def _is_large_system_customer(config: PlanConfig) -> bool:
    return config.customer_type.value in LARGE_SYSTEM_CUSTOMER_TYPES


def _adaptive_step(target: float | None, *, small_step: float) -> float:
    """Keep local candidate coverage useful without a dense MW-scale grid."""

    if target is None or target <= 100:
        return small_step
    if target <= 250:
        return 10.0
    if target <= 500:
        return 25.0
    if target <= 1_000:
        return 50.0
    if target <= 5_000:
        return 100.0
    if target <= 20_000:
        return 250.0
    return 500.0


def _required_nominal_battery(config: PlanConfig) -> float:
    maximum_soc = min(100.0, max(0.0, config.battery_maximum_soc_percent))
    minimum_soc = min(
        maximum_soc,
        max(
            config.battery_minimum_soc_percent,
            100.0 - config.battery_depth_of_discharge_percent,
        ),
    )
    outage_fraction = max(
        0.001,
        (min(maximum_soc, config.expected_outage_soc_percent) - minimum_soc) / 100,
    )
    temperature_factor = max(
        0.001,
        1 - max(0.0, config.battery_temperature_derating_percent) / 100,
    )
    return (
        config.critical_load_kw
        * config.backup_hours_required
        / max(0.001, config.battery_efficiency_percent / 100)
        / temperature_factor
        / outage_fraction
    )


def _backup_inverter_minimum(config: PlanConfig) -> float:
    continuous = config.critical_load_kw * 1.25
    surge = config.critical_surge_load_kw * 1.1 / 1.5
    future_continuous = (
        (config.critical_load_kw + config.future_critical_load_kw) * 1.25
        if config.future_load_priority in {"Preferred", "Mandatory"}
        and config.future_critical_load_kw > 0
        else 0.0
    )
    future_surge = (
        (config.critical_surge_load_kw + config.future_critical_surge_load_kw)
        * 1.1
        / 1.5
        if config.future_load_priority in {"Preferred", "Mandatory"}
        and config.future_critical_surge_load_kw > 0
        else 0.0
    )
    return max(continuous, surge, future_continuous, future_surge)


def _bill_target_solar_size(
    config: PlanConfig,
    load_match_kw: float,
) -> float | None:
    average_target = config.effective_average_bill_target_pkr
    peak_target = config.effective_peak_bill_target_pkr
    current_average = config.current_average_monthly_bill_pkr
    if current_average <= 0:
        return None
    reduction_fraction: float | None = None
    if average_target is not None:
        reduction_fraction = (current_average - average_target) / current_average
    if peak_target is not None:
        average_consumption = max(0.001, config.average_monthly_consumption_kwh)
        peak_factor = max(config.monthly_consumption_kwh) / average_consumption
        estimated_current_peak = current_average * peak_factor
        if estimated_current_peak > 0:
            peak_reduction = (
                estimated_current_peak - peak_target
            ) / estimated_current_peak
            reduction_fraction = max(reduction_fraction or 0.0, peak_reduction)
    if reduction_fraction is None:
        return None
    return max(0.5, load_match_kw * min(1.5, max(0.0, reduction_fraction)))


def _add_size_neighborhood(
    sizes: set[float],
    target: float | None,
    *,
    step: float,
) -> None:
    if target is None or target <= 0:
        return
    floor_value = max(0.5, math.floor(target / step) * step)
    ceiling_value = max(0.5, math.ceil(target / step) * step)
    sizes.update(
        {
            float(round(target, 1)),
            float(floor_value),
            float(ceiling_value),
            float(max(0.5, floor_value - step)),
            float(ceiling_value + step),
        }
    )


def _add_compact_neighborhood(
    sizes: set[float],
    target: float | None,
    *,
    step: float,
) -> None:
    """Add the target and its two procurement-scale rounding boundaries."""

    if target is None or target <= 0:
        return
    sizes.update(
        {
            float(round(target, 1)),
            float(max(step, math.floor(target / step) * step)),
            float(max(step, math.ceil(target / step) * step)),
        }
    )


def solar_candidate_sizes(
    config: PlanConfig,
    cost_data: CostCatalogue,
    load_match_kw: float,
) -> tuple[float, ...]:
    large_customer = _is_large_system_customer(config)
    maximum_size = (
        MAX_LARGE_SOLAR_KW if large_customer else MAX_STANDARD_RECOMMENDATION_SOLAR_KW
    )
    large_load = large_customer and load_match_kw > 150
    sizes = (
        set()
        if large_load
        else {
            float(record.size_exact)
            for record in cost_data.active_records
            if record.equipment_type == "solar_system" and record.size_exact is not None
        }
    )
    if large_customer:
        if large_load:
            sizes.update({100.0, 250.0, 500.0, 1_000.0, 2_000.0, 3_000.0, 4_000.0})
            for fraction in (0.25, 0.5, 0.75, 1.0, 1.1):
                target = load_match_kw * fraction
                _add_compact_neighborhood(
                    sizes,
                    target,
                    step=_adaptive_step(target, small_step=2.0),
                )
        else:
            sizes.update({20.0, 25.0, 30.0, 40.0, 50.0, 60.0, 75.0, 100.0})
            sizes.update(LARGE_SOLAR_ANCHORS_KW)
    else:
        sizes.update(float(value) for value in range(20, 101, 2))
    sizes.add(float(config.selected_system_size_kw))
    neighborhood = _add_compact_neighborhood if large_load else _add_size_neighborhood
    neighborhood(
        sizes,
        load_match_kw,
        step=_adaptive_step(load_match_kw, small_step=2.0),
    )
    future_annual = sum(config.future_monthly_consumption_kwh)
    if future_annual > 0:
        delivered_yield = config.city_pvout_kwh_per_kw_year * (
            1 - config.losses.total_percent / 100
        )
        if delivered_yield > 0:
            future_load_match = annual_energy_load_match_kw(
                config.annual_consumption_kwh + future_annual,
                delivered_yield,
            )
            neighborhood(
                sizes,
                future_load_match,
                step=_adaptive_step(future_load_match, small_step=2.0),
            )
    bill_target_size = _bill_target_solar_size(config, load_match_kw)
    neighborhood(
        sizes,
        bill_target_size,
        step=_adaptive_step(bill_target_size, small_step=2.0),
    )
    neighborhood(
        sizes,
        (
            roof_capacity_limit_kw(config.roof_area_m2, config.usable_roof_percent)
            if config.roof_requirement_mode != RequirementMode.NOT_REQUIRED
            else None
        ),
        step=0.5,
    )
    return tuple(
        sorted(
            value
            for value in sizes
            if math.isfinite(value) and 0 < value <= maximum_size
        )
    )


def _solar_catalogue_maximum(cost_data: CostCatalogue) -> float:
    bounds: list[float] = []
    for record in cost_data.active_records:
        if record.equipment_type != "solar_system":
            continue
        size = record.size_exact if record.size_exact is not None else record.size_max
        if size is not None:
            bounds.append(float(size))
    return max(bounds, default=0.0)


def _split_equipment_cost(estimate: CostEstimate) -> tuple[float, float]:
    if estimate.total_cost_pkr is None:
        return 0.0, 0.0
    battery_labels = {
        "Battery equipment",
        "Battery inverter",
        "AC-coupled battery system premium",
        "Multiple modular hybrid inverters premium",
    }
    battery_cost = sum(
        value for label, value in estimate.components if label in battery_labels
    )
    return float(estimate.total_cost_pkr - battery_cost), float(battery_cost)


def _architecture_component_cost(estimate: CostEstimate) -> float:
    return sum(
        value for label, value in estimate.components if label.endswith(" premium")
    )


def battery_candidate_sizes(config: PlanConfig) -> tuple[float, ...]:
    # Recommendation mode must compare solar-only with storage alternatives;
    # battery_required describes a user requirement/quote, not optimizer scope.
    large_customer = _is_large_system_customer(config)
    large_load = large_customer and config.connection_load_kw > 100
    sizes = (
        {0.0, 100.0, 1_000.0, 5_000.0, 20_000.0, 100_000.0}
        if large_load
        else (
            {0.0, 2.5, 5.0, 7.5, 10.0, 12.5, 15.0, 20.0, 25.0, 50.0, 75.0, 100.0}
            if large_customer
            else {0.0, *STANDARD_BATTERY_SIZES_KWH}
        )
    )
    if large_customer:
        if not large_load:
            sizes.update(LARGE_BATTERY_ANCHORS_KWH)
        # Add duration-shaped storage options around the actual connection,
        # instead of assuming that every business needs a fixed battery size.
        for duration_hours in (0.5, 1.0, 2.0, 4.0):
            target = config.connection_load_kw * duration_hours
            (_add_compact_neighborhood if large_load else _add_size_neighborhood)(
                sizes,
                target,
                step=_adaptive_step(target, small_step=5.0),
            )
    sizes.add(float(config.battery_size_kwh))
    required = _required_nominal_battery(config)
    required_step = _adaptive_step(required, small_step=5.0) if large_customer else 5.0
    floor_value = max(0.0, math.floor(required / required_step) * required_step)
    ceiling_value = max(0.0, math.ceil(required / required_step) * required_step)
    sizes.update({float(floor_value), float(ceiling_value)})
    if not large_load:
        sizes.add(float(ceiling_value + required_step))
    if required > 100 and config.allow_custom_commercial_storage:
        custom_floor = math.floor(required / required_step) * required_step
        sizes.update({float(custom_floor), float(custom_floor + required_step)})
        if not large_load:
            sizes.add(float(custom_floor + 2 * required_step))
    return tuple(
        sorted(
            value
            for value in sizes
            if math.isfinite(value) and 0 <= value <= MAX_LARGE_BATTERY_KWH
        )
    )


def inverter_candidate_sizes(config: PlanConfig) -> tuple[float, ...]:
    minimum = _backup_inverter_minimum(config)
    large_load = _is_large_system_customer(config) and config.connection_load_kw > 100
    targets = {
        minimum,
        float(config.inverter_rating_kw),
        config.critical_surge_load_kw * 1.1 / 1.5,
    }
    if large_load:
        targets.update(LARGE_INVERTER_ANCHORS_KW)
        targets.update(
            config.connection_load_kw * f for f in (0.25, 0.5, 0.8, 1.0, 1.25)
        )
    else:
        # The snapshot is the hardware selector, not a Cartesian search axis.
        # Near-identical ratings (6, 6.2, 6.5, 6.6...) otherwise multiply full
        # lifecycle simulations. Sample the catalogue geometrically, retaining
        # exact site/entered power boundaries; every duty still selects from ALL
        # compatible listings, including ratings between these search anchors.
        ratings = listed_inverter_ratings("hybrid", connection_phase(config))
        anchors: list[float] = []
        for rating in ratings:
            if not anchors or rating >= anchors[-1] * 1.5 - 1e-9:
                anchors.append(rating)
        targets.update(anchors)
        if ratings:
            targets.add(ratings[-1])
        targets.update(
            {
                config.future_maximum_simultaneous_kw,
                config.future_maximum_surge_kw / 1.5,
                (config.critical_load_kw + config.future_critical_load_kw) * 1.25,
                (config.critical_surge_load_kw + config.future_critical_surge_load_kw)
                * 1.1
                / 1.5,
            }
        )
        if _is_large_system_customer(config):
            targets.update(LARGE_INVERTER_ANCHORS_KW)
    sizes = {
        inverter_for_config(config, "hybrid", value).capacity_kw
        for value in targets
        if value > 0
    }
    return tuple(
        sorted(
            value
            for value in sizes
            if math.isfinite(value) and 0 < value <= MAX_LARGE_INVERTER_KW
        )
    )


def _candidate_power_config(
    config: PlanConfig,
    *,
    solar_size_kw: float,
    battery_size_kwh: float,
    inverter_size_kw: float,
    discharge_c_rate: float,
    charge_c_rate: float,
) -> PlanConfig:
    base = replace(
        config,
        selected_system_size_kw=solar_size_kw,
        battery_required=battery_size_kwh > 0,
        battery_size_kwh=battery_size_kwh,
        battery_max_discharge_kw=battery_size_kwh * discharge_c_rate,
        battery_charge_power_kw=battery_size_kwh * charge_c_rate,
    )
    return configure_inverter_architecture(
        base,
        solar_size_kw=solar_size_kw,
        battery_size_kwh=battery_size_kwh,
        battery_inverter_kw=inverter_size_kw,
    )


def _backup_for_monthly(
    monthly: tuple[MonthlyEnergy, ...],
    *,
    system_size_kw: float,
    battery_size_kwh: float,
    inverter_rating_kw: float,
    inverter_surge_rating_kw: float,
    battery_max_discharge_kw: float,
    battery_charge_power_kw: float,
    config: PlanConfig,
) -> BackupResult:
    worst_surplus = min(
        (
            (row.battery_charge_input_kwh + row.export_kwh + row.curtailed_solar_kwh)
            / days
            for row, days in zip(monthly, DAYS_IN_MONTH, strict=True)
        ),
        default=0.0,
    )
    return calculate_backup(
        BackupInputs(
            essential_load_watts=config.critical_load_kw * 1000,
            surge_load_watts=config.critical_surge_load_kw * 1000,
            required_hours=config.backup_hours_required,
            inverter_rating_kw=inverter_rating_kw,
            inverter_surge_rating_kw=inverter_surge_rating_kw,
            battery_size_kwh=battery_size_kwh,
            usable_depth_percent=config.battery_depth_of_discharge_percent,
            reserve_percent=config.battery_reserve_percent,
            efficiency_percent=config.battery_efficiency_percent,
            maximum_discharge_kw=min(
                battery_max_discharge_kw,
                inverter_rating_kw,
            ),
            available_solar_recharge_kw=min(
                system_size_kw,
                battery_charge_power_kw,
            ),
            expected_soc_percent=config.expected_outage_soc_percent,
            battery_degradation_percent=(
                config.battery_degradation_percent * config.battery_expected_age_years
            ),
            temperature_derating_percent=config.battery_temperature_derating_percent,
            battery_charge_power_kw=min(
                battery_charge_power_kw,
                inverter_rating_kw,
            ),
            worst_month_daily_solar_surplus_kwh=worst_surplus,
            maximum_recharge_days=config.maximum_recharge_days,
            maximum_soc_percent=config.battery_maximum_soc_percent,
            minimum_soc_percent=config.battery_minimum_soc_percent,
        )
    )


def _backup_for_plan(plan: PlanResult, config: PlanConfig) -> BackupResult:
    backup_inverter_kw = (
        plan.battery_inverter_continuous_kw if plan.battery_size_kwh > 0 else 0.0
    )
    backup_surge_kw = (
        plan.battery_inverter_surge_kw if plan.battery_size_kwh > 0 else 0.0
    )
    return _backup_for_monthly(
        plan.monthly_energy,
        system_size_kw=plan.system_size_kw,
        battery_size_kwh=plan.battery_size_kwh,
        inverter_rating_kw=backup_inverter_kw,
        inverter_surge_rating_kw=backup_surge_kw,
        battery_max_discharge_kw=plan.configuration.battery_max_discharge_kw,
        battery_charge_power_kw=plan.configuration.battery_charge_power_kw,
        config=config,
    )


def _evaluate(
    plan: PlanResult,
    requirements: PlanConfig,
    *,
    solar_resource_confidence: str,
    catalogue_supported: bool,
    cost_basis: str,
    price_source: PriceSource,
    price_confidence: str,
    priced: bool,
    price_evidence: tuple[object, ...] = (),
) -> CandidateEvaluation:
    backup = _backup_for_plan(plan, requirements)
    constraints = evaluate_constraints(plan, backup, requirements)
    failed = failed_mandatory_constraints(constraints, requirements)
    confidence = assess_confidence(
        plan.configuration,
        solar_resource_confidence=solar_resource_confidence,
        catalogue_supported=catalogue_supported,
        price_source=price_source,
        price_confidence=price_confidence,
    )
    return CandidateEvaluation(
        plan=replace(plan, confidence_level=confidence.overall.level),
        backup=backup,
        constraints=constraints,
        failed_mandatory_constraints=failed,
        all_mandatory_constraints_met=all_mandatory_constraints_pass(
            constraints,
            requirements,
        ),
        confidence_level=confidence.overall.level,
        cost_basis=cost_basis,
        catalogue_supported=catalogue_supported,
        price_source=price_source,
        price_version=COST_ESTIMATION_VERSION,
        price_confidence=price_confidence,
        priced=priced,
        price_evidence=price_evidence,
    )


def evaluate_selected_plan(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    *,
    solar_resource_confidence: str,
) -> CandidateEvaluation:
    checking_quote = config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
    architecture_config = configure_inverter_architecture(
        config,
        solar_size_kw=config.selected_system_size_kw,
        battery_size_kwh=(config.battery_size_kwh if config.battery_required else 0.0),
        battery_inverter_kw=config.inverter_rating_kw,
        selected=checking_quote,
    )
    estimate = estimate_equipment_cost(
        architecture_config,
        cost_data,
        solar_size_kw=config.selected_system_size_kw,
        battery_size_kwh=(config.battery_size_kwh if config.battery_required else 0),
        inverter_size_kw=architecture_config.inverter_rating_kw,
        selected=checking_quote,
    )
    architecture_config = replace(
        architecture_config,
        architecture_cost_pkr=_architecture_component_cost(estimate),
    )
    solar_cost, battery_cost = _split_equipment_cost(estimate)
    selected = calculate_screening_plan(
        architecture_config,
        pvout,
        system_size_kw=config.selected_system_size_kw,
        solar_cost_pkr=solar_cost,
        battery_size_kwh=config.battery_size_kwh if config.battery_required else 0,
        battery_cost_pkr=battery_cost,
    )
    return _evaluate(
        selected,
        config,
        solar_resource_confidence=solar_resource_confidence,
        catalogue_supported=estimate.priced,
        cost_basis=estimate.explanation,
        price_source=estimate.source,
        price_confidence=estimate.confidence,
        priced=estimate.priced,
        price_evidence=estimate.price_evidence,
    )


def _physically_eligible_solar_sizes(
    config: PlanConfig,
    generated: tuple[float, ...],
) -> list[float]:
    del config
    return sorted(value for value in generated if math.isfinite(value) and value > 0)


def _physically_eligible_battery_sizes(
    config: PlanConfig,
    generated: tuple[float, ...],
) -> list[float]:
    del config
    return sorted(value for value in generated if math.isfinite(value) and value >= 0)


def _physically_eligible_inverter_sizes(
    config: PlanConfig,
    generated: tuple[float, ...],
) -> list[float]:
    del config
    return sorted(value for value in generated if math.isfinite(value) and value > 0)


@dataclass(frozen=True, slots=True)
class _StageOneBoundary:
    candidate_config: PlanConfig
    estimate: CostEstimate
    solar_size_kw: float
    battery_size_kwh: float
    search_inverter_kw: float
    category: str
    reasons: tuple[str, ...]
    normalized_distance: float


def _stage_one_screen(
    requirements: PlanConfig,
    candidate: PlanConfig,
    estimate: CostEstimate,
    *,
    pvout: float,
    solar_size_kw: float,
    battery_size_kwh: float,
) -> tuple[str | None, tuple[str, ...], float]:
    """Reject only failures provable without dispatch or financial simulation."""
    if not estimate.priced:
        return "unpriced", ("unpriced equipment",), math.inf

    physical_values = (
        solar_size_kw,
        battery_size_kwh,
        candidate.pv_inverter_rating_kw,
        candidate.battery_inverter_continuous_kw,
        candidate.battery_inverter_surge_kw,
        candidate.battery_max_discharge_kw,
        candidate.battery_charge_power_kw,
    )
    if (
        any(not math.isfinite(value) or value < 0 for value in physical_values)
        or solar_size_kw <= 0
        or candidate.pv_inverter_rating_kw <= 0
    ):
        return "physical", ("invalid or physically impossible rating",), math.inf

    failures: list[tuple[str, float]] = []

    def shortfall(label: str, actual: float, target: float) -> None:
        if actual + 1e-9 < target:
            failures.append((label, (target - actual) / max(abs(target), 1.0)))

    def excess(label: str, actual: float, target: float) -> None:
        if actual > target + 1e-9:
            failures.append((label, (actual - target) / max(abs(target), 1.0)))

    roof_limit_kw = roof_capacity_limit_kw(
        requirements.roof_area_m2,
        requirements.usable_roof_percent,
    )
    if (
        requirements.roof_requirement_mode == RequirementMode.MANDATORY
        and roof_limit_kw is not None
    ):
        excess("roof-space limit", solar_size_kw, roof_limit_kw)

    if requirements.backup_requirement_mode == RequirementMode.MANDATORY:
        shortfall(
            "mandatory usable battery energy",
            battery_size_kwh,
            _required_nominal_battery(requirements),
        )
        shortfall(
            "mandatory backup continuous power",
            candidate.battery_inverter_continuous_kw,
            requirements.critical_load_kw * 1.25,
        )
        shortfall(
            "mandatory backup starting surge",
            candidate.battery_inverter_surge_kw,
            max(
                requirements.critical_load_kw,
                requirements.critical_surge_load_kw,
            )
            * 1.1,
        )
        shortfall(
            "mandatory battery discharge power",
            candidate.battery_max_discharge_kw,
            requirements.critical_load_kw,
        )

    if requirements.future_load_priority == "Mandatory":
        shortfall(
            "future continuous power",
            max(
                candidate.pv_inverter_rating_kw,
                candidate.battery_inverter_continuous_kw,
            ),
            requirements.future_maximum_simultaneous_kw,
        )
        shortfall(
            "future starting surge",
            max(
                candidate.inverter_surge_rating_kw,
                candidate.battery_inverter_surge_kw,
            ),
            requirements.future_maximum_surge_kw,
        )
        if requirements.future_critical_load_kw > 0:
            shortfall(
                "future backup continuous power",
                candidate.battery_inverter_continuous_kw,
                (requirements.critical_load_kw + requirements.future_critical_load_kw)
                * 1.25,
            )
        if requirements.future_critical_surge_load_kw > 0:
            shortfall(
                "future backup starting surge",
                candidate.battery_inverter_surge_kw,
                (
                    requirements.critical_surge_load_kw
                    + requirements.future_critical_surge_load_kw
                )
                * 1.1,
            )
        future_consumption = requirements.annual_consumption_kwh + sum(
            requirements.future_monthly_consumption_kwh
        )
        first_year_generation_upper_bound = (
            solar_size_kw * pvout * (1 - requirements.losses.total_percent / 100)
        )
        shortfall(
            "future annual energy",
            first_year_generation_upper_bound,
            future_consumption,
        )

    if failures:
        return (
            "physical",
            tuple(label for label, _ in failures),
            sum(distance for _, distance in failures),
        )

    if (
        requirements.budget_requirement_mode == RequirementMode.MANDATORY
        and estimate.total_cost_pkr is not None
        and estimate.total_cost_pkr > requirements.budget_pkr + 1e-9
    ):
        gap = estimate.total_cost_pkr - requirements.budget_pkr
        return (
            "mandatory_budget",
            ("mandatory budget",),
            gap / max(requirements.budget_pkr, 1.0),
        )
    return None, (), 0.0


def _mathematically_nondominated_inverter_sizes(
    config: PlanConfig,
    cost_data: CostCatalogue,
    generated: tuple[float, ...],
    *,
    solar_size_kw: float,
    battery_size_kwh: float,
    discharge_c_rate: float,
    charge_c_rate: float,
    use_safe_pruning: bool,
) -> list[float]:
    eligible = _physically_eligible_inverter_sizes(config, generated)
    if not use_safe_pruning or battery_size_kwh <= 0:
        return eligible

    maximum_daily_load = _maximum_daily_load_kwh(config)
    charge_hours = max(0.0, config.battery_charge_hours_per_day)
    discharge_hours = max(0.0, config.battery_discharge_hours_per_day)
    efficiency = max(0.001, config.battery_efficiency_percent / 100)
    # The monthly dispatch model resets its daily screening ledger and cannot
    # charge more energy than can later be delivered to that day's remaining
    # load. Ratings above these conservative whole-load bounds therefore have
    # exactly the same dispatch. Raw inverter power and surge checks remain
    # separate in the signature below, so backup and future-load constraints
    # are never weakened by this cap.
    dispatch_charge_power_cap = (
        maximum_daily_load / efficiency / charge_hours if charge_hours > 0 else 0.0
    )
    dispatch_discharge_power_cap = (
        maximum_daily_load / discharge_hours if discharge_hours > 0 else 0.0
    )

    # Exact full-horizon dominance proof. For a fixed solar/battery pair, the
    # signature contains every inverter-dependent dispatch limit and every
    # inverter-dependent hard/preference/backup power verdict. If signatures
    # match, annual energy, degradation, replacement, backup hours, surge,
    # requirements, and preferences are identical. The lower acquisition-cost
    # rating then has no worse NPV, payback, budget, or selected objective.
    best_by_signature: dict[tuple[float | bool | str, ...], tuple[float, float]] = {}
    for inverter_size in eligible:
        architecture = resolve_inverter_architecture(
            config,
            solar_size_kw=solar_size_kw,
            battery_size_kwh=battery_size_kwh,
            battery_inverter_kw=inverter_size,
        )
        battery_inverter = architecture.battery_inverter_continuous_kw
        battery_surge = architecture.battery_inverter_surge_kw
        battery_charge_power = battery_size_kwh * charge_c_rate
        battery_discharge_power = battery_size_kwh * discharge_c_rate
        effective_charge = min(
            battery_inverter,
            battery_charge_power,
            dispatch_charge_power_cap,
        )
        effective_discharge = min(
            battery_inverter,
            battery_discharge_power,
            dispatch_discharge_power_cap,
        )
        raw_discharge = min(
            battery_inverter,
            battery_discharge_power,
        )
        signature: tuple[float | bool | str, ...] = (
            architecture.system_architecture.value,
            architecture.pv_inverter_rating_kw,
            effective_charge,
            effective_discharge,
            battery_inverter + 1e-9 >= config.critical_load_kw * 1.25,
            battery_surge + 1e-9 >= config.critical_surge_load_kw * 1.1,
            raw_discharge + 1e-9 >= config.critical_load_kw,
            max(architecture.pv_inverter_rating_kw, battery_inverter) + 1e-9
            >= config.future_maximum_simultaneous_kw,
            max(architecture.inverter_surge_rating_kw, battery_surge) + 1e-9
            >= config.future_maximum_surge_kw,
            config.future_critical_load_kw <= 0
            or battery_inverter + 1e-9
            >= (config.critical_load_kw + config.future_critical_load_kw) * 1.25,
            config.future_critical_surge_load_kw <= 0
            or battery_surge + 1e-9
            >= (config.critical_surge_load_kw + config.future_critical_surge_load_kw)
            * 1.1,
        )
        estimate = estimate_equipment_cost(
            config,
            cost_data,
            solar_size_kw=solar_size_kw,
            battery_size_kwh=battery_size_kwh,
            inverter_size_kw=architecture.inverter_rating_kw,
            resolved_architecture=architecture,
        )
        acquisition_cost = (
            float(estimate.total_cost_pkr)
            if estimate.total_cost_pkr is not None
            else math.inf
        )
        candidate_key = (acquisition_cost, inverter_size)
        current = best_by_signature.get(signature)
        if current is None or candidate_key < current:
            best_by_signature[signature] = candidate_key
    return sorted(item[1] for item in best_by_signature.values())


@lru_cache(maxsize=32)
def _maximum_daily_load_kwh(config: PlanConfig) -> float:
    """Return a conservative lifecycle upper bound for daily consumption."""

    maximum = 0.0
    for year in range(1, config.analysis_years + 1):
        demand_factor = (1 + config.consumption_growth_percent / 100) ** (year - 1)
        future = future_monthly_energy_for_year(config, year)
        for current, added, days in zip(
            config.monthly_consumption_kwh,
            future,
            DAYS_IN_MONTH,
            strict=True,
        ):
            maximum = max(maximum, (current * demand_factor + added) / days)
    return maximum


def _unpruned_battery_sizes(
    config: PlanConfig,
    cost_data: CostCatalogue,
    pvout: float,
    *,
    solar_size_kw: float,
    generated: tuple[float, ...],
    discharge_c_rate: float,
    charge_c_rate: float,
    use_safe_pruning: bool,
) -> list[float]:
    del (
        cost_data,
        pvout,
        solar_size_kw,
        discharge_c_rate,
        charge_c_rate,
        use_safe_pruning,
    )
    # First-year dispatch equivalence is not lifetime dominance: capacity can
    # change later dispatch, degradation, replacement cash flows, backup, and
    # NPV. Until full-horizon dominance is proven, retain every physical size.
    return _physically_eligible_battery_sizes(config, generated)


def evaluate_candidate_grid(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    *,
    solar_resource_confidence: str,
    selected: CandidateEvaluation,
    solar_sizes: tuple[float, ...],
    battery_sizes: tuple[float, ...],
    inverter_sizes: tuple[float, ...],
    use_safe_pruning: bool = True,
) -> tuple[tuple[CandidateEvaluation, ...], CandidateCounts]:
    naive = len(solar_sizes) * len(battery_sizes) * len(inverter_sizes)
    physical_solar = _physically_eligible_solar_sizes(config, solar_sizes)
    physical_battery = _physically_eligible_battery_sizes(config, battery_sizes)
    physical_inverter = _physically_eligible_inverter_sizes(config, inverter_sizes)
    physical_count = (
        len(physical_solar) * len(physical_battery) * len(physical_inverter)
    )

    evaluations: list[CandidateEvaluation] = [selected]
    selected_key = (
        selected.plan.system_size_kw,
        selected.plan.battery_size_kwh,
        selected.plan.inverter_rating_kw,
    )
    seen = {selected_key}
    seen_equipment: set[tuple[float, float, float, float, str]] = {
        (
            selected.plan.system_size_kw,
            selected.plan.battery_size_kwh,
            selected.plan.pv_inverter_rating_kw,
            selected.plan.battery_inverter_continuous_kw,
            selected.plan.system_architecture.value,
        )
    }
    exact_duplicates_removed = 0
    selected_is_generated = (
        selected_key[0] in solar_sizes
        and selected_key[1] in battery_sizes
        and selected_key[2] in inverter_sizes
    )
    evaluated_grid_keys: set[tuple[float, float, float]] = (
        {selected_key} if selected_is_generated else set()
    )
    discharge_c_rate = (
        config.battery_max_discharge_kw / config.battery_size_kwh
        if config.battery_size_kwh > 0
        else 1.0
    )
    charge_c_rate = (
        config.battery_charge_power_kw / config.battery_size_kwh
        if config.battery_size_kwh > 0
        else 1.0
    )
    dispatch_caches: dict[
        tuple[float, ...],
        tuple[
            dict[int, tuple[MonthlyEnergy, ...]],
            dict[int, BillingResult],
        ],
    ] = {}

    for solar_size in physical_solar:
        reduced_batteries = _unpruned_battery_sizes(
            config,
            cost_data,
            pvout,
            solar_size_kw=solar_size,
            generated=tuple(physical_battery),
            discharge_c_rate=discharge_c_rate,
            charge_c_rate=charge_c_rate,
            use_safe_pruning=use_safe_pruning,
        )
        for battery_size in reduced_batteries:
            reduced_inverters = _mathematically_nondominated_inverter_sizes(
                config,
                cost_data,
                tuple(physical_inverter),
                solar_size_kw=solar_size,
                battery_size_kwh=battery_size,
                discharge_c_rate=discharge_c_rate,
                charge_c_rate=charge_c_rate,
                use_safe_pruning=use_safe_pruning,
            )
            for inverter_size in reduced_inverters:
                key = (solar_size, battery_size, inverter_size)
                evaluated_grid_keys.add(key)
                if key in seen:
                    continue
                seen.add(key)

                candidate_config = _candidate_power_config(
                    config,
                    solar_size_kw=solar_size,
                    battery_size_kwh=battery_size,
                    inverter_size_kw=inverter_size,
                    discharge_c_rate=discharge_c_rate,
                    charge_c_rate=charge_c_rate,
                )
                equipment_key = (
                    solar_size,
                    battery_size,
                    candidate_config.pv_inverter_rating_kw,
                    candidate_config.battery_inverter_continuous_kw,
                    candidate_config.system_architecture.value,
                )
                if equipment_key in seen_equipment:
                    exact_duplicates_removed += 1
                    continue
                seen_equipment.add(equipment_key)
                estimate = estimate_equipment_cost(
                    candidate_config,
                    cost_data,
                    solar_size_kw=solar_size,
                    battery_size_kwh=battery_size,
                    inverter_size_kw=candidate_config.inverter_rating_kw,
                )
                candidate_config = replace(
                    candidate_config,
                    architecture_cost_pkr=_architecture_component_cost(estimate),
                )
                solar_cost, battery_cost = _split_equipment_cost(estimate)
                candidate_config = replace(
                    candidate_config,
                    solar_quote_pkr=solar_cost,
                    battery_total_cost_pkr=battery_cost,
                )
                dispatch_key = (
                    solar_size,
                    battery_size,
                    candidate_config.pv_inverter_rating_kw,
                    min(
                        candidate_config.battery_inverter_continuous_kw,
                        candidate_config.battery_charge_power_kw,
                    ),
                    min(
                        candidate_config.battery_inverter_continuous_kw,
                        candidate_config.battery_max_discharge_kw,
                    ),
                )
                energy_cache, billing_cache = dispatch_caches.setdefault(
                    dispatch_key,
                    ({}, {}),
                )
                plan = calculate_screening_plan(
                    candidate_config,
                    pvout,
                    system_size_kw=solar_size,
                    solar_cost_pkr=solar_cost,
                    battery_size_kwh=battery_size,
                    battery_cost_pkr=battery_cost,
                    year_energy_cache=energy_cache,
                    year_billing_cache=billing_cache,
                )
                evaluations.append(
                    _evaluate(
                        plan,
                        config,
                        solar_resource_confidence=solar_resource_confidence,
                        catalogue_supported=estimate.priced,
                        cost_basis=estimate.explanation,
                        price_source=estimate.source,
                        price_confidence=estimate.confidence,
                        priced=estimate.priced,
                        price_evidence=estimate.price_evidence,
                    )
                )

    counts = CandidateCounts(
        solar_sizes_generated=len(solar_sizes),
        battery_sizes_generated=len(battery_sizes),
        inverter_sizes_generated=len(inverter_sizes),
        naive_combinations=naive,
        safely_pruned=0,
        physically_eligible=physical_count,
        priced_candidates=sum(item.priced for item in evaluations),
        budget_eligible=sum(
            item.priced and item.constraints.budget_limit_met for item in evaluations
        ),
        fully_evaluated=len(evaluations),
        fully_compliant=sum(
            item.all_mandatory_constraints_met and item.priced for item in evaluations
        ),
        exact_duplicates_removed=exact_duplicates_removed,
        mathematically_dominated=max(0, naive - len(evaluated_grid_keys)),
    )
    return tuple(evaluations), counts


def generate_candidate_set(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    *,
    solar_resource_confidence: str,
    selected: CandidateEvaluation,
) -> tuple[tuple[CandidateEvaluation, ...], CandidateCounts]:
    delivered_yield = pvout * (1 - config.losses.total_percent / 100)
    load_match = annual_energy_load_match_kw(
        config.annual_consumption_kwh,
        delivered_yield,
    )
    solar_generated = solar_candidate_sizes(config, cost_data, load_match)
    battery_generated = battery_candidate_sizes(config)
    inverter_generated = inverter_candidate_sizes(config)
    return evaluate_candidate_grid(
        config,
        pvout,
        cost_data,
        solar_resource_confidence=solar_resource_confidence,
        selected=selected,
        solar_sizes=solar_generated,
        battery_sizes=battery_generated,
        inverter_sizes=inverter_generated,
        use_safe_pruning=True,
    )


def generate_candidates(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    *,
    solar_resource_confidence: str,
    selected: CandidateEvaluation,
) -> tuple[CandidateEvaluation, ...]:
    evaluations, _ = generate_candidate_set(
        config,
        pvout,
        cost_data,
        solar_resource_confidence=solar_resource_confidence,
        selected=selected,
    )
    return evaluations


def _financial_key(
    evaluation: CandidateEvaluation,
    objective: PrimaryGoal,
) -> tuple[float, ...]:
    plan = evaluation.plan
    if objective == PrimaryGoal.FASTEST_PAYBACK:
        key = (-plan.simple_payback_years, plan.cash_npv_pkr, -plan.upfront_cost_pkr)
    elif objective == PrimaryGoal.REDUCE_EXPORT:
        key = (-plan.export_share_percent, plan.cash_npv_pkr, -plan.upfront_cost_pkr)
    elif objective == PrimaryGoal.FIXED_BUDGET:
        key = (
            float(plan.upfront_cost_pkr <= plan.configuration.budget_pkr),
            plan.cash_npv_pkr,
            plan.first_year_bill_savings_pkr,
        )
    elif objective == PrimaryGoal.MAXIMISE_SAVINGS:
        key = (
            plan.cash_npv_pkr,
            plan.first_year_bill_savings_pkr,
            -plan.export_share_percent,
        )
    elif objective == PrimaryGoal.BACKUP:
        key = (
            evaluation.backup.estimated_backup_hours,
            plan.cash_npv_pkr,
            -plan.upfront_cost_pkr,
        )
    else:
        key = (
            plan.first_year_bill_savings_pkr,
            plan.cash_npv_pkr,
            -plan.upfront_cost_pkr,
        )
    return key


def _preference_score(
    evaluation: CandidateEvaluation,
    requirements: PlanConfig,
) -> float:
    result = evaluation.constraints
    checks = (
        (requirements.roof_requirement_mode, result.roof_limit_met),
        (requirements.budget_requirement_mode, result.budget_limit_met),
        (requirements.export_requirement_mode, result.export_limit_met),
        (requirements.grid_import_requirement_mode, result.grid_import_limit_met),
        (requirements.payback_requirement_mode, result.payback_limit_met),
        (
            requirements.bill_coverage_requirement_mode,
            result.minimum_bill_coverage_met,
        ),
        (requirements.minimum_npv_requirement_mode, result.minimum_npv_met),
    )
    score = sum(
        1.0 for mode, passed in checks if mode == RequirementMode.PREFERENCE and passed
    )
    if requirements.backup_requirement_mode == RequirementMode.PREFERENCE:
        backup_checks = (
            result.backup_hours_met,
            result.battery_energy_met,
            result.inverter_continuous_power_met,
            result.inverter_surge_power_met,
            result.battery_discharge_power_met,
            result.approximate_daily_recharge_met,
        )
        score += sum(backup_checks) / len(backup_checks)
    if (
        requirements.bill_target_requirement_mode == BillTargetRequirementMode.PREFERRED
        and result.bill_target_met
    ):
        score += 1.0
    if requirements.future_load_priority == "Preferred":
        future_checks = (
            result.future_annual_energy_met,
            result.future_inverter_continuous_met,
            result.future_inverter_surge_met,
            result.future_battery_inverter_continuous_met,
            result.future_battery_inverter_surge_met,
        )
        score += sum(future_checks) / len(future_checks)
    return score


def _objective_then_preference_key(
    evaluation: CandidateEvaluation,
    requirements: PlanConfig,
) -> tuple[float, ...]:
    objective_key = _financial_key(evaluation, requirements.primary_goal)
    failures = failed_preference_constraints(evaluation.constraints, requirements)
    return (
        float(not failures),
        -float(len(failures)),
        _preference_score(evaluation, requirements),
        *objective_key,
        -evaluation.plan.upfront_cost_pkr,
        evaluation.plan.cash_npv_pkr,
    )


def _closest_non_compliant_key(
    evaluation: CandidateEvaluation,
    requirements: PlanConfig,
) -> tuple[float, ...]:
    violations = mandatory_violation_details(evaluation, requirements)
    normalized = [item[3] for item in violations]
    # ``min`` uses physical closeness before the financial objective. Negating
    # the normal objective tuple preserves its descending preference as a
    # deterministic tie-breaker only after violation distances are equal.
    objective = tuple(
        -value for value in _financial_key(evaluation, requirements.primary_goal)
    )
    plan = evaluation.plan
    return (
        float(len(violations)),
        sum(normalized),
        max(normalized, default=0.0),
        *objective,
        plan.upfront_cost_pkr,
        plan.system_size_kw,
        plan.battery_size_kwh,
        plan.pv_inverter_rating_kw,
        plan.battery_inverter_continuous_kw,
    )


def _peak_bill_observation(plan: PlanResult) -> tuple[float, str | None]:
    if plan.billing is None or not plan.billing.monthly:
        return plan.first_year_bill_after_pkr / 12, None
    row = max(plan.billing.monthly, key=lambda item: item.bill_after_solar_pkr)
    return row.bill_after_solar_pkr, row.month


def candidate_summary(
    evaluation: CandidateEvaluation,
    requirements: PlanConfig,
    *,
    search_inverter_kw: float,
) -> CandidateSummary:
    plan = evaluation.plan
    peak_bill, peak_month = _peak_bill_observation(plan)
    preference_failures = failed_preference_constraints(
        evaluation.constraints,
        requirements,
    )
    objective_key = _financial_key(evaluation, requirements.primary_goal)
    violation_values = [
        item[3] for item in mandatory_violation_details(evaluation, requirements)
    ]
    constraints = evaluation.constraints
    chemistry_name = plan.configuration.quote_battery_chemistry.strip() or (
        "None" if plan.battery_size_kwh <= 0 else "LiFePO4"
    )
    backup_compliant = all(
        (
            constraints.backup_hours_met,
            constraints.battery_energy_met,
            constraints.inverter_continuous_power_met,
            constraints.inverter_surge_power_met,
            constraints.battery_discharge_power_met,
            constraints.approximate_daily_recharge_met,
        )
    )
    future_ready = all(
        (
            constraints.future_annual_energy_met,
            constraints.future_inverter_continuous_met,
            constraints.future_inverter_surge_met,
            constraints.future_battery_inverter_continuous_met,
            constraints.future_battery_inverter_surge_met,
        )
    )
    return CandidateSummary(
        configuration_hash=plan.identifiers.configuration_hash,
        solar_kw=plan.system_size_kw,
        battery_kwh=plan.battery_size_kwh,
        search_inverter_kw=search_inverter_kw,
        pv_inverter_kw=plan.pv_inverter_rating_kw,
        battery_inverter_kw=plan.battery_inverter_continuous_kw,
        battery_inverter_surge_kw=plan.battery_inverter_surge_kw,
        architecture=plan.system_architecture.value,
        chemistry=str(chemistry_name),
        upfront_cost_pkr=plan.upfront_cost_pkr,
        average_bill_pkr=plan.first_year_bill_after_pkr / 12,
        peak_bill_pkr=peak_bill,
        peak_month=peak_month,
        npv_pkr=plan.cash_npv_pkr,
        payback_years=plan.simple_payback_years,
        first_year_bill_savings_pkr=plan.first_year_bill_savings_pkr,
        first_year_generation_kwh=plan.first_year_generation_kwh,
        first_year_export_kwh=plan.first_year_export_kwh,
        export_percent=plan.export_share_percent,
        grid_import_percent=plan.grid_dependence_percent,
        backup_hours=evaluation.backup.estimated_backup_hours,
        mandatory_met=evaluation.all_mandatory_constraints_met,
        failed_mandatory_constraints=evaluation.failed_mandatory_constraints,
        failed_preference_constraints=preference_failures,
        preference_score=_preference_score(evaluation, requirements),
        objective_value=objective_key[0],
        objective_key=objective_key,
        primary_ranking_key=_objective_then_preference_key(
            evaluation,
            requirements,
        ),
        closest_ranking_key=_closest_non_compliant_key(
            evaluation,
            requirements,
        ),
        normalized_violation_total=sum(violation_values),
        normalized_violation_maximum=max(violation_values, default=0.0),
        priced=evaluation.priced,
        catalogue_supported=evaluation.catalogue_supported,
        price_confidence=evaluation.price_confidence,
        budget_limit_met=constraints.budget_limit_met,
        bill_target_met=constraints.bill_target_met,
        backup_compliant=backup_compliant,
        future_ready=future_ready,
    )


def evaluate_candidate_summary(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    summary: CandidateSummary,
    *,
    solar_resource_confidence: str,
) -> CandidateEvaluation:
    discharge_c_rate = (
        config.battery_max_discharge_kw / config.battery_size_kwh
        if config.battery_size_kwh > 0
        else 1.0
    )
    charge_c_rate = (
        config.battery_charge_power_kw / config.battery_size_kwh
        if config.battery_size_kwh > 0
        else 1.0
    )
    candidate_config = _candidate_power_config(
        config,
        solar_size_kw=summary.solar_kw,
        battery_size_kwh=summary.battery_kwh,
        inverter_size_kw=summary.search_inverter_kw,
        discharge_c_rate=discharge_c_rate,
        charge_c_rate=charge_c_rate,
    )
    estimate = estimate_equipment_cost(
        candidate_config,
        cost_data,
        solar_size_kw=summary.solar_kw,
        battery_size_kwh=summary.battery_kwh,
        inverter_size_kw=candidate_config.inverter_rating_kw,
    )
    candidate_config = replace(
        candidate_config,
        architecture_cost_pkr=_architecture_component_cost(estimate),
    )
    solar_cost, battery_cost = _split_equipment_cost(estimate)
    candidate_config = replace(
        candidate_config,
        solar_quote_pkr=solar_cost,
        battery_total_cost_pkr=battery_cost,
    )
    plan = calculate_screening_plan(
        candidate_config,
        pvout,
        system_size_kw=summary.solar_kw,
        solar_cost_pkr=solar_cost,
        battery_size_kwh=summary.battery_kwh,
        battery_cost_pkr=battery_cost,
    )
    evaluation = _evaluate(
        plan,
        config,
        solar_resource_confidence=solar_resource_confidence,
        catalogue_supported=estimate.priced,
        cost_basis=estimate.explanation,
        price_source=estimate.source,
        price_confidence=estimate.confidence,
        priced=estimate.priced,
        price_evidence=estimate.price_evidence,
    )
    if evaluation.plan.identifiers.configuration_hash != summary.configuration_hash:
        raise RuntimeError(
            "Compact candidate re-evaluation changed the configuration identity."
        )
    return evaluation


def select_future_ready_summary(
    config: PlanConfig,
    summaries: tuple[CandidateSummary, ...],
    *,
    primary_hash: str | None = None,
) -> CandidateSummary | None:
    """Select the global future-ready role from the complete summary universe."""
    mandatory_active = has_active_mandatory_requirements(config)
    primary = next(
        (item for item in summaries if item.configuration_hash == primary_hash),
        None,
    )
    minimum_solar_kw = primary.solar_kw if primary is not None else 0.0
    eligible = [
        item
        for item in summaries
        if item.priced
        and item.future_ready
        and item.solar_kw + 1e-9 >= minimum_solar_kw
        and (item.mandatory_met or not mandatory_active)
    ]
    return min(
        eligible,
        key=lambda item: (
            item.solar_kw,
            item.upfront_cost_pkr,
            -item.npv_pkr,
            item.configuration_hash,
        ),
        default=None,
    )


def _summary_role_hashes(
    config: PlanConfig,
    summaries: tuple[CandidateSummary, ...],
    selected_hash: str,
) -> set[str]:
    hashes = {selected_hash}
    priced = [item for item in summaries if item.priced]
    if not priced:
        return hashes
    mandatory_active = has_active_mandatory_requirements(config)
    mandatory_pool = [item for item in priced if item.mandatory_met]
    primary_pool = mandatory_pool if mandatory_active else priced
    fully_preferred = [
        item for item in primary_pool if not item.failed_preference_constraints
    ]
    ranked_primary = fully_preferred or primary_pool
    primary = max(
        ranked_primary, key=lambda item: item.primary_ranking_key, default=None
    )
    if primary is not None:
        hashes.add(primary.configuration_hash)
    if mandatory_active and primary is None:
        hashes.add(
            min(priced, key=lambda item: item.closest_ranking_key).configuration_hash
        )

    role_items = (
        max(priced, key=lambda item: (*item.objective_key, -item.upfront_cost_pkr)),
        min(priced, key=lambda item: (item.average_bill_pkr, item.upfront_cost_pkr)),
        min(priced, key=lambda item: (item.peak_bill_pkr, item.upfront_cost_pkr)),
        min(priced, key=lambda item: (item.payback_years, -item.npv_pkr)),
        max(priced, key=lambda item: item.npv_pkr),
        min(priced, key=lambda item: (item.export_percent, -item.npv_pkr)),
        min(priced, key=lambda item: (item.grid_import_percent, item.upfront_cost_pkr)),
        min(priced, key=lambda item: (item.upfront_cost_pkr, -item.npv_pkr)),
    )
    hashes.update(item.configuration_hash for item in role_items)
    backup = [item for item in priced if item.backup_compliant]
    if backup:
        hashes.add(
            min(
                backup, key=lambda item: (item.upfront_cost_pkr, -item.npv_pkr)
            ).configuration_hash
        )
    bill_target_active = (
        config.effective_average_bill_target_pkr is not None
        or config.effective_peak_bill_target_pkr is not None
    )
    target = [item for item in priced if item.bill_target_met]
    if bill_target_active and target:
        hashes.add(
            min(
                target, key=lambda item: (item.upfront_cost_pkr, -item.npv_pkr)
            ).configuration_hash
        )
    affordable = [item for item in priced if item.upfront_cost_pkr <= config.budget_pkr]
    if affordable:
        hashes.add(
            max(
                affordable,
                key=lambda item: (item.npv_pkr, item.first_year_bill_savings_pkr),
            ).configuration_hash
        )

    ranked = sorted(
        summaries,
        key=lambda item: (
            item.priced,
            item.mandatory_met or not mandatory_active,
            -len(item.failed_mandatory_constraints),
            *item.primary_ranking_key,
        ),
        reverse=True,
    )
    hashes.update(item.configuration_hash for item in ranked[:8])

    eligible = [
        item for item in priced if item.mandatory_met or not mandatory_active
    ] or priced
    annual_load = max(config.annual_consumption_kwh, 0.001)
    hashes.update(
        {
            min(
                eligible,
                key=lambda item: (
                    abs(item.first_year_generation_kwh / annual_load - 1.0),
                    item.upfront_cost_pkr,
                ),
            ).configuration_hash,
            min(
                eligible,
                key=lambda item: (item.upfront_cost_pkr, -item.npv_pkr),
            ).configuration_hash,
            max(
                eligible,
                key=lambda item: (
                    item.export_percent,
                    item.first_year_export_kwh,
                    item.npv_pkr,
                ),
            ).configuration_hash,
        }
    )

    future_ready = select_future_ready_summary(
        config,
        summaries,
        primary_hash=primary.configuration_hash if primary is not None else None,
    )
    if future_ready is not None:
        hashes.add(future_ready.configuration_hash)

    solar_only = [item for item in priced if item.battery_kwh <= 0]
    if primary is not None and primary.battery_kwh > 0:
        same_solar = [
            item for item in solar_only if abs(item.solar_kw - primary.solar_kw) <= 1e-9
        ]
        if same_solar:
            hashes.add(
                max(
                    same_solar, key=lambda item: item.primary_ranking_key
                ).configuration_hash
            )
    return hashes


def evaluate_compact_candidate_grid(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    *,
    solar_resource_confidence: str,
    selected: CandidateEvaluation,
    solar_sizes: tuple[float, ...],
    battery_sizes: tuple[float, ...],
    inverter_sizes: tuple[float, ...],
    use_safe_pruning: bool = True,
) -> tuple[
    tuple[CandidateSummary, ...],
    tuple[CandidateEvaluation, ...],
    CandidateCounts,
]:
    naive = len(solar_sizes) * len(battery_sizes) * len(inverter_sizes)
    physical_solar = _physically_eligible_solar_sizes(config, solar_sizes)
    physical_battery = _physically_eligible_battery_sizes(config, battery_sizes)
    physical_inverter = _physically_eligible_inverter_sizes(config, inverter_sizes)
    physical_count = (
        len(physical_solar) * len(physical_battery) * len(physical_inverter)
    )
    selected_key = (
        selected.plan.system_size_kw,
        selected.plan.battery_size_kwh,
        selected.plan.inverter_rating_kw,
    )
    selected_is_generated = (
        selected_key[0] in solar_sizes
        and selected_key[1] in battery_sizes
        and selected_key[2] in inverter_sizes
    )
    evaluated_grid_keys: set[tuple[float, float, float]] = (
        {selected_key} if selected_is_generated else set()
    )
    seen = {selected_key}
    seen_equipment: set[tuple[float, float, float, float, str]] = {
        (
            selected.plan.system_size_kw,
            selected.plan.battery_size_kwh,
            selected.plan.pv_inverter_rating_kw,
            selected.plan.battery_inverter_continuous_kw,
            selected.plan.system_architecture.value,
        )
    }
    summaries: list[CandidateSummary] = [
        candidate_summary(
            selected,
            config,
            search_inverter_kw=selected.plan.inverter_rating_kw,
        )
    ]
    exact_duplicates_removed = 0
    unpriced_candidates = 0
    physically_impossible_candidates = 0
    mandatory_budget_impossible_candidates = 0
    boundary_by_reason: dict[str, _StageOneBoundary] = {}
    discharge_c_rate = (
        config.battery_max_discharge_kw / config.battery_size_kwh
        if config.battery_size_kwh > 0
        else 1.0
    )
    charge_c_rate = (
        config.battery_charge_power_kw / config.battery_size_kwh
        if config.battery_size_kwh > 0
        else 1.0
    )

    for solar_size in physical_solar:
        reduced_batteries = _unpruned_battery_sizes(
            config,
            cost_data,
            pvout,
            solar_size_kw=solar_size,
            generated=tuple(physical_battery),
            discharge_c_rate=discharge_c_rate,
            charge_c_rate=charge_c_rate,
            use_safe_pruning=use_safe_pruning,
        )
        for battery_size in reduced_batteries:
            dispatch_caches: OrderedDict[
                tuple[float, ...],
                tuple[dict[int, tuple[MonthlyEnergy, ...]], dict[int, BillingResult]],
            ] = OrderedDict()
            reduced_inverters = _mathematically_nondominated_inverter_sizes(
                config,
                cost_data,
                tuple(physical_inverter),
                solar_size_kw=solar_size,
                battery_size_kwh=battery_size,
                discharge_c_rate=discharge_c_rate,
                charge_c_rate=charge_c_rate,
                use_safe_pruning=use_safe_pruning,
            )
            for inverter_size in reduced_inverters:
                key = (solar_size, battery_size, inverter_size)
                evaluated_grid_keys.add(key)
                if key in seen:
                    continue
                seen.add(key)
                candidate_config = _candidate_power_config(
                    config,
                    solar_size_kw=solar_size,
                    battery_size_kwh=battery_size,
                    inverter_size_kw=inverter_size,
                    discharge_c_rate=discharge_c_rate,
                    charge_c_rate=charge_c_rate,
                )
                equipment_key = (
                    solar_size,
                    battery_size,
                    candidate_config.pv_inverter_rating_kw,
                    candidate_config.battery_inverter_continuous_kw,
                    candidate_config.system_architecture.value,
                )
                if equipment_key in seen_equipment:
                    exact_duplicates_removed += 1
                    continue
                seen_equipment.add(equipment_key)
                estimate = estimate_equipment_cost(
                    candidate_config,
                    cost_data,
                    solar_size_kw=solar_size,
                    battery_size_kwh=battery_size,
                    inverter_size_kw=candidate_config.inverter_rating_kw,
                )
                category, reasons, distance = _stage_one_screen(
                    config,
                    candidate_config,
                    estimate,
                    pvout=pvout,
                    solar_size_kw=solar_size,
                    battery_size_kwh=battery_size,
                )
                if category is not None:
                    if category == "unpriced":
                        unpriced_candidates += 1
                    elif category == "mandatory_budget":
                        mandatory_budget_impossible_candidates += 1
                    else:
                        physically_impossible_candidates += 1
                    if category in {"physical", "mandatory_budget"}:
                        boundary = _StageOneBoundary(
                            candidate_config=candidate_config,
                            estimate=estimate,
                            solar_size_kw=solar_size,
                            battery_size_kwh=battery_size,
                            search_inverter_kw=inverter_size,
                            category=category,
                            reasons=reasons,
                            normalized_distance=distance,
                        )
                        boundary_key = (
                            distance,
                            float(estimate.total_cost_pkr or math.inf),
                            solar_size,
                            battery_size,
                            inverter_size,
                        )
                        for reason in reasons:
                            current = boundary_by_reason.get(reason)
                            if current is None:
                                boundary_by_reason[reason] = boundary
                                continue
                            current_key = (
                                current.normalized_distance,
                                float(current.estimate.total_cost_pkr or math.inf),
                                current.solar_size_kw,
                                current.battery_size_kwh,
                                current.search_inverter_kw,
                            )
                            if boundary_key < current_key:
                                boundary_by_reason[reason] = boundary
                    continue
                candidate_config = replace(
                    candidate_config,
                    architecture_cost_pkr=_architecture_component_cost(estimate),
                )
                solar_cost, battery_cost = _split_equipment_cost(estimate)
                candidate_config = replace(
                    candidate_config,
                    solar_quote_pkr=solar_cost,
                    battery_total_cost_pkr=battery_cost,
                )
                dispatch_key = (
                    solar_size,
                    battery_size,
                    candidate_config.pv_inverter_rating_kw,
                    min(
                        candidate_config.battery_inverter_continuous_kw,
                        candidate_config.battery_charge_power_kw,
                    ),
                    min(
                        candidate_config.battery_inverter_continuous_kw,
                        candidate_config.battery_max_discharge_kw,
                    ),
                )
                caches = dispatch_caches.get(dispatch_key)
                if caches is None:
                    caches = ({}, {})
                    dispatch_caches[dispatch_key] = caches
                    if len(dispatch_caches) > 8:
                        dispatch_caches.popitem(last=False)
                else:
                    dispatch_caches.move_to_end(dispatch_key)
                energy_cache, billing_cache = caches
                plan = calculate_screening_plan(
                    candidate_config,
                    pvout,
                    system_size_kw=solar_size,
                    solar_cost_pkr=solar_cost,
                    battery_size_kwh=battery_size,
                    battery_cost_pkr=battery_cost,
                    year_energy_cache=energy_cache,
                    year_billing_cache=billing_cache,
                )
                evaluation = _evaluate(
                    plan,
                    config,
                    solar_resource_confidence=solar_resource_confidence,
                    catalogue_supported=True,
                    cost_basis=estimate.explanation,
                    price_source=estimate.source,
                    price_confidence=estimate.confidence,
                    priced=True,
                    price_evidence=estimate.price_evidence,
                )
                summaries.append(
                    candidate_summary(
                        evaluation,
                        config,
                        search_inverter_kw=inverter_size,
                    )
                )
                del evaluation, plan
            dispatch_caches.clear()

    boundary_candidates: dict[
        tuple[float, float, float, float, str],
        _StageOneBoundary,
    ] = {}
    for boundary in boundary_by_reason.values():
        key = (
            boundary.solar_size_kw,
            boundary.battery_size_kwh,
            boundary.candidate_config.pv_inverter_rating_kw,
            boundary.candidate_config.battery_inverter_continuous_kw,
            boundary.candidate_config.system_architecture.value,
        )
        boundary_candidates[key] = boundary
    for boundary in boundary_candidates.values():
        candidate_config = replace(
            boundary.candidate_config,
            architecture_cost_pkr=_architecture_component_cost(boundary.estimate),
        )
        solar_cost, battery_cost = _split_equipment_cost(boundary.estimate)
        candidate_config = replace(
            candidate_config,
            solar_quote_pkr=solar_cost,
            battery_total_cost_pkr=battery_cost,
        )
        plan = calculate_screening_plan(
            candidate_config,
            pvout,
            system_size_kw=boundary.solar_size_kw,
            solar_cost_pkr=solar_cost,
            battery_size_kwh=boundary.battery_size_kwh,
            battery_cost_pkr=battery_cost,
        )
        evaluation = _evaluate(
            plan,
            config,
            solar_resource_confidence=solar_resource_confidence,
            catalogue_supported=not any(
                getattr(item, "extrapolated", False)
                for item in boundary.estimate.price_evidence
            ),
            cost_basis=boundary.estimate.explanation,
            price_source=boundary.estimate.source,
            price_confidence=boundary.estimate.confidence,
            priced=True,
            price_evidence=boundary.estimate.price_evidence,
        )
        summaries.append(
            candidate_summary(
                evaluation,
                config,
                search_inverter_kw=boundary.search_inverter_kw,
            )
        )
        del evaluation, plan

    compact = tuple(summaries)
    selected_hash = selected.plan.identifiers.configuration_hash
    retained_hashes = _summary_role_hashes(config, compact, selected_hash)
    summary_by_hash = {item.configuration_hash: item for item in compact}
    retained: list[CandidateEvaluation] = []
    for configuration_hash in retained_hashes:
        if configuration_hash == selected_hash:
            retained.append(selected)
            continue
        retained.append(
            evaluate_candidate_summary(
                config,
                pvout,
                cost_data,
                summary_by_hash[configuration_hash],
                solar_resource_confidence=solar_resource_confidence,
            )
        )
    physical_axis_rejections = max(0, naive - physical_count)
    mathematically_dominated = max(
        0,
        physical_count - len(evaluated_grid_keys),
    )
    safely_screened_out = (
        physical_axis_rejections
        + mathematically_dominated
        + exact_duplicates_removed
        + unpriced_candidates
        + physically_impossible_candidates
        + mandatory_budget_impossible_candidates
    )
    counts = CandidateCounts(
        solar_sizes_generated=len(solar_sizes),
        battery_sizes_generated=len(battery_sizes),
        inverter_sizes_generated=len(inverter_sizes),
        naive_combinations=naive,
        generated_candidates=naive,
        duplicate_candidates=exact_duplicates_removed,
        unpriced_candidates=unpriced_candidates,
        physically_impossible_candidates=(
            physical_axis_rejections + physically_impossible_candidates
        ),
        mandatory_budget_impossible_candidates=(mandatory_budget_impossible_candidates),
        safely_screened_out=safely_screened_out,
        boundary_candidates_evaluated=len(boundary_candidates),
        safely_pruned=safely_screened_out,
        physically_eligible=max(
            0,
            physical_count - physically_impossible_candidates,
        ),
        priced_candidates=sum(item.priced for item in compact),
        budget_eligible=sum(item.priced and item.budget_limit_met for item in compact),
        fully_evaluated=len(compact),
        fully_compliant=sum(item.priced and item.mandatory_met for item in compact),
        exact_duplicates_removed=exact_duplicates_removed,
        mathematically_dominated=mathematically_dominated,
        stage_one_rejected=safely_screened_out,
        compact_summaries_retained=len(compact),
        full_evaluations_retained=len(retained),
    )
    return compact, tuple(retained), counts


def generate_compact_candidate_set(
    config: PlanConfig,
    pvout: float,
    cost_data: CostCatalogue,
    *,
    solar_resource_confidence: str,
    selected: CandidateEvaluation,
) -> tuple[
    tuple[CandidateSummary, ...],
    tuple[CandidateEvaluation, ...],
    CandidateCounts,
]:
    delivered_yield = pvout * (1 - config.losses.total_percent / 100)
    load_match = annual_energy_load_match_kw(
        config.annual_consumption_kwh,
        delivered_yield,
    )
    return evaluate_compact_candidate_grid(
        config,
        pvout,
        cost_data,
        solar_resource_confidence=solar_resource_confidence,
        selected=selected,
        solar_sizes=solar_candidate_sizes(config, cost_data, load_match),
        battery_sizes=battery_candidate_sizes(config),
        inverter_sizes=inverter_candidate_sizes(config),
        use_safe_pruning=True,
    )


def build_recommendation_bundle(
    config: PlanConfig,
    evaluations: tuple[CandidateEvaluation, ...],
    selected: CandidateEvaluation,
) -> RecommendationBundle:
    priced_pool = [item for item in evaluations if item.priced]
    financial_pool = priced_pool
    financial = (
        max(
            financial_pool,
            key=lambda item: (
                item.plan.cash_npv_pkr,
                -(
                    item.plan.simple_payback_years
                    if math.isfinite(item.plan.simple_payback_years)
                    else math.inf
                ),
                -item.plan.upfront_cost_pkr,
            ),
        )
        if financial_pool
        else None
    )
    backup_pool = [
        item
        for item in evaluations
        if item.priced
        and item.constraints.backup_hours_met
        and item.constraints.battery_energy_met
        and item.constraints.inverter_continuous_power_met
        and item.constraints.inverter_surge_power_met
        and item.constraints.battery_discharge_power_met
        and item.constraints.approximate_daily_recharge_met
    ]
    backup = (
        min(
            backup_pool,
            key=lambda item: (item.plan.upfront_cost_pkr, -item.plan.cash_npv_pkr),
        )
        if backup_pool
        else None
    )
    mandatory_active = has_active_mandatory_requirements(config)
    preferences_active = has_active_preferences(config)
    mandatory_pool = [
        item for item in priced_pool if item.all_mandatory_constraints_met
    ]
    primary_pool = mandatory_pool if mandatory_active else priced_pool
    fully_preferred_pool = [
        item
        for item in primary_pool
        if not failed_preference_constraints(item.constraints, config)
    ]
    ranked_primary_pool = fully_preferred_pool or primary_pool
    combined = (
        max(
            ranked_primary_pool,
            key=lambda item: _objective_then_preference_key(item, config),
        )
        if ranked_primary_pool
        else None
    )
    closest = (
        min(priced_pool, key=lambda item: _closest_non_compliant_key(item, config))
        if mandatory_active and combined is None and priced_pool
        else None
    )
    lowest_bill = (
        min(
            priced_pool,
            key=lambda item: (
                item.plan.first_year_bill_after_pkr,
                item.plan.upfront_cost_pkr,
            ),
        )
        if priced_pool
        else None
    )
    lowest_peak_bill = (
        min(
            priced_pool,
            key=lambda item: (
                max(row.bill_after_solar_pkr for row in item.plan.billing.monthly)
                if item.plan.billing and item.plan.billing.monthly
                else item.plan.first_year_bill_after_pkr / 12,
                item.plan.upfront_cost_pkr,
            ),
        )
        if priced_pool
        else None
    )
    bill_target_active = (
        config.effective_average_bill_target_pkr is not None
        or config.effective_peak_bill_target_pkr is not None
    )
    bill_target_pool = (
        [item for item in priced_pool if item.constraints.bill_target_met]
        if bill_target_active
        else []
    )
    cheapest_bill_target = (
        min(
            bill_target_pool,
            key=lambda item: (item.plan.upfront_cost_pkr, -item.plan.cash_npv_pkr),
        )
        if bill_target_pool
        else None
    )
    additional_budget = (
        max(0.0, cheapest_bill_target.plan.upfront_cost_pkr - config.budget_pkr)
        if cheapest_bill_target is not None
        else None
    )

    ranked = sorted(
        evaluations,
        key=lambda item: (
            item.priced,
            item.all_mandatory_constraints_met or not mandatory_active,
            -len(item.failed_mandatory_constraints),
            *_objective_then_preference_key(item, config),
        ),
        reverse=True,
    )
    alternatives: list[PlanResult] = []
    seen: set[str] = set()
    for item in ranked:
        key = item.plan.identifiers.configuration_hash
        if key in seen:
            continue
        seen.add(key)
        alternatives.append(item.plan)
        if len(alternatives) == 8:
            break

    conflicts: list[str] = []
    diagnostic = combined or closest or selected
    if diagnostic.failed_mandatory_constraints:
        conflicts.append(
            (
                "The closest non-compliant alternative fails: "
                if combined is None
                else "The primary configuration fails: "
            )
            + ", ".join(diagnostic.failed_mandatory_constraints)
            + "."
        )
    no_solution = None
    if mandatory_active and combined is None:
        all_failures = sorted(
            {
                failure
                for item in evaluations
                for failure in item.failed_mandatory_constraints
            }
        )
        if all_failures:
            conflicts.append(
                "No evaluated candidate resolves every mandatory requirement; "
                "conflicting checks include " + ", ".join(all_failures) + "."
            )
        if (
            backup is not None
            and config.budget_requirement_mode == RequirementMode.MANDATORY
        ):
            additional = max(0.0, backup.plan.upfront_cost_pkr - config.budget_pkr)
            if additional > 0:
                conflicts.append(
                    "The least-cost backup-compliant candidate needs approximately "
                    f"PKR {additional:,.0f} more budget."
                )
        if config.backup_requirement_mode == RequirementMode.MANDATORY:
            conflicts.append(
                "Current backup assumptions require about "
                f"{diagnostic.backup.required_battery_capacity_kwh:.0f} kWh nominal "
                f"battery, {diagnostic.backup.minimum_inverter_kw:.1f} kW continuous "
                f"inverter output, and {diagnostic.backup.minimum_inverter_surge_kw:.1f} "
                "kW surge output."
            )
        no_solution = "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS"

    primary_preference_failures = (
        failed_preference_constraints(combined.constraints, config)
        if combined is not None
        else ()
    )

    return RecommendationBundle(
        selected_plan=combined.plan if combined is not None else None,
        financial_plan=financial.plan if financial else None,
        backup_compliant_plan=backup.plan if backup else None,
        combined_plan=combined.plan if combined else None,
        alternative_plans=alternatives,
        conflict_messages=conflicts,
        no_solution_reason=no_solution,
        mandatory_requirements_active=mandatory_active,
        mandatory_compliant_plan=(
            combined.plan if mandatory_active and combined is not None else None
        ),
        closest_non_compliant_plan=closest.plan if closest is not None else None,
        lowest_bill_plan=lowest_bill.plan if lowest_bill is not None else None,
        lowest_peak_bill_plan=(
            lowest_peak_bill.plan if lowest_peak_bill is not None else None
        ),
        cheapest_bill_target_plan=(
            cheapest_bill_target.plan if cheapest_bill_target is not None else None
        ),
        additional_budget_required_pkr=additional_budget,
        preferences_active=preferences_active,
        preferences_met_by_primary=not primary_preference_failures,
        preference_tradeoff_required=(
            preferences_active and bool(primary_pool) and not bool(fully_preferred_pool)
        ),
        unmet_primary_preferences=primary_preference_failures,
        closest_normalized_violation_total=(
            sum(item[3] for item in mandatory_violation_details(closest, config))
            if closest is not None
            else None
        ),
        closest_normalized_violation_maximum=(
            max(
                (item[3] for item in mandatory_violation_details(closest, config)),
                default=0.0,
            )
            if closest is not None
            else None
        ),
    )


def build_sizing_summary(
    config: PlanConfig,
    evaluations: tuple[CandidateEvaluation, ...],
    selected: CandidateEvaluation,
    recommendations: RecommendationBundle,
    cost_data: CostCatalogue,
    pvout: float,
) -> SizingRecommendation:
    delivered_yield = pvout * (1 - config.losses.total_percent / 100)
    raw_load_match = annual_energy_load_match_kw(
        config.annual_consumption_kwh,
        delivered_yield,
    )
    future_increment = sum(config.future_monthly_consumption_kwh)
    future_ready_size = (
        annual_energy_load_match_kw(
            config.annual_consumption_kwh + future_increment,
            delivered_yield,
        )
        if future_increment > 0
        else None
    )
    catalogue_max = _solar_catalogue_maximum(cost_data)
    roof_limit_kw = (
        roof_capacity_limit_kw(
            config.roof_area_m2,
            config.usable_roof_percent,
        )
        if config.roof_requirement_mode != RequirementMode.NOT_REQUIRED
        else None
    )
    catalogue_limited = raw_load_match > catalogue_max + 1e-9
    priced_plans = [item.plan for item in evaluations if item.priced]
    plans = priced_plans or [selected.plan]
    affordable = [plan for plan in plans if plan.upfront_cost_pkr <= config.budget_pkr]
    budget_plan = max(
        affordable or plans,
        key=lambda plan: (plan.cash_npv_pkr, plan.first_year_bill_savings_pkr),
    )
    fastest = min(
        plans,
        key=lambda plan: (plan.simple_payback_years, -plan.cash_npv_pkr),
    )
    highest_npv = max(plans, key=lambda plan: plan.cash_npv_pkr)
    lowest_export = min(
        plans,
        key=lambda plan: (plan.export_share_percent, -plan.cash_npv_pkr),
    )
    if roof_limit_kw is not None and raw_load_match > roof_limit_kw + 1e-9:
        message = (
            f"The load-matched screening estimate is {raw_load_match:.1f} kW, "
            f"while the entered usable roof supports about {roof_limit_kw:.1f} kW "
            "under the disclosed area allowance. A site survey must confirm the limit."
        )
    elif catalogue_limited:
        message = (
            f"The load-matched screening estimate is {raw_load_match:.1f} kW. "
            f"The active catalogue ends at {catalogue_max:g} kW; unsupported "
            "options remain unpriced and are excluded from financial ranking."
        )
    else:
        message = (
            f"The {raw_load_match:.1f} kW load match is within the reference "
            "catalogue's priced range."
        )
    solar_evaluations = [
        item for item in evaluations if item.priced and item.plan.battery_size_kwh <= 0
    ]
    if not solar_evaluations:
        solar_evaluations = [selected]

    bill_target_anchor = _bill_target_solar_size(config, raw_load_match)
    objective_anchor = bill_target_anchor or raw_load_match
    practical_reference = (
        objective_anchor
        if config.primary_goal in {PrimaryGoal.REDUCE_BILL, PrimaryGoal.BACKUP}
        else raw_load_match
    )

    # A primary sizing recommendation must serve one consumer objective. Keep
    # high-export NPV winners outside this practical pool so they cannot stretch
    # the primary range.
    practical_pool = [
        item
        for item in solar_evaluations
        if item.plan.system_size_kw >= practical_reference * 0.8
        and item.plan.system_size_kw <= practical_reference * 1.3
    ] or solar_evaluations

    if config.primary_goal == PrimaryGoal.FASTEST_PAYBACK:
        objective_evaluation = min(
            practical_pool,
            key=lambda item: (
                item.plan.simple_payback_years,
                -item.plan.cash_npv_pkr,
            ),
        )
        objective_label = "fastest payback within the practical demand band"
    elif config.primary_goal == PrimaryGoal.MAXIMISE_SAVINGS:
        objective_evaluation = max(
            practical_pool,
            key=lambda item: (
                item.plan.cash_npv_pkr,
                item.plan.first_year_bill_savings_pkr,
            ),
        )
        objective_label = "best lifecycle value without an export-heavy oversize"
    elif config.primary_goal == PrimaryGoal.REDUCE_EXPORT:
        objective_evaluation = min(
            practical_pool,
            key=lambda item: (
                item.plan.export_share_percent,
                -item.plan.cash_npv_pkr,
            ),
        )
        objective_label = "lowest export share within the practical demand band"
    elif config.primary_goal == PrimaryGoal.FIXED_BUDGET:
        affordable_practical = [
            item
            for item in practical_pool
            if item.plan.upfront_cost_pkr <= config.budget_pkr
        ]
        pool = affordable_practical or practical_pool
        objective_evaluation = max(
            pool,
            key=lambda item: (
                item.plan.cash_npv_pkr,
                item.plan.first_year_bill_savings_pkr,
                -item.plan.upfront_cost_pkr,
            ),
        )
        objective_label = "best practical value within the stated budget"
    else:
        objective_evaluation = min(
            practical_pool,
            key=lambda item: (
                abs(item.plan.system_size_kw - objective_anchor),
                -item.plan.cash_npv_pkr,
            ),
        )
        objective_label = (
            "bill-target demand match"
            if bill_target_anchor is not None
            else "annual-energy demand match"
        )

    objective_size = objective_evaluation.plan.system_size_kw
    if objective_size <= 5:
        quote_step = 0.5
    elif objective_size <= 10:
        quote_step = 1.0
    elif objective_size <= 25:
        quote_step = 2.0
    elif objective_size <= 60:
        quote_step = 4.0
    else:
        quote_step = 5.0

    available_sizes = {round(item.plan.system_size_kw, 6) for item in solar_evaluations}
    if config.primary_goal in {
        PrimaryGoal.REDUCE_BILL,
        PrimaryGoal.BACKUP,
    }:
        quote_start = math.ceil(objective_anchor / quote_step) * quote_step
        desired_quotes = (
            quote_start,
            quote_start + quote_step,
            quote_start + 2 * quote_step,
        )
    else:
        quote_centre = round(objective_size / quote_step) * quote_step
        desired_quotes = (
            max(0.5, quote_centre - quote_step),
            quote_centre,
            quote_centre + quote_step,
        )
    quotation_sizes = tuple(
        float(value)
        for value in dict.fromkeys(desired_quotes)
        if round(value, 6) in available_sizes and value <= raw_load_match * 1.3 + 1e-9
    )
    if not quotation_sizes:
        quotation_sizes = (objective_size,)
    if len(quotation_sizes) > 1 and (
        quotation_sizes[-1] / quotation_sizes[0] > 1.5
        or (quotation_sizes[-1] - quotation_sizes[0]) / quotation_sizes[0] > 0.3
    ):
        quotation_sizes = (objective_size,)
    quotation_sizes = quotation_sizes[:3]
    primary_target = (
        quotation_sizes[len(quotation_sizes) // 2]
        if len(quotation_sizes) > 1
        else quotation_sizes[0]
    )
    primary_evaluation = min(
        solar_evaluations,
        key=lambda item: (
            abs(item.plan.system_size_kw - primary_target),
            -item.plan.cash_npv_pkr,
        ),
    )
    primary_recommended = primary_evaluation.plan

    solar_only_highest = max(
        solar_evaluations,
        key=lambda item: item.plan.cash_npv_pkr,
    )
    highest_npv = solar_only_highest.plan
    generation_ratio = (
        highest_npv.first_year_generation_kwh / config.annual_consumption_kwh
        if config.annual_consumption_kwh > 0
        else 0.0
    )
    export_heavy = (
        generation_ratio > 1.3
        and highest_npv.system_size_kw > max(quotation_sizes) * 1.2
    )
    primary_generation_ratio = (
        primary_recommended.first_year_generation_kwh / config.annual_consumption_kwh
        if config.annual_consumption_kwh > 0
        else 0.0
    )
    if primary_generation_ratio <= 1.0:
        sizing_category = "consumption_matched"
    elif primary_generation_ratio <= 1.3:
        sizing_category = "moderately_oversized"
    else:
        sizing_category = "export_heavy"

    reduced_export_npv = None
    zero_export_npv = None
    if export_heavy:

        def export_case_npv(export_rate: float) -> float:
            case_config = replace(
                highest_npv.configuration,
                export_rate_pkr_kwh=export_rate,
            )
            case = calculate_screening_plan(
                case_config,
                pvout,
                solar_cost_pkr=highest_npv.solar_cost_pkr,
                battery_size_kwh=highest_npv.battery_size_kwh,
                battery_cost_pkr=highest_npv.battery_cost_pkr,
            )
            return case.cash_npv_pkr

        reduced_export_npv = export_case_npv(config.export_rate_pkr_kwh * 0.5)
        zero_export_npv = export_case_npv(0.0)
        export_evaluation = solar_only_highest
    else:
        export_evaluation = None

    return SizingRecommendation(
        selected=selected.plan,
        recommended=primary_recommended,
        objective=config.primary_goal,
        load_matched_size_kw=raw_load_match,
        budget_matched_size_kw=budget_plan.system_size_kw,
        fastest_payback_size_kw=fastest.system_size_kw,
        highest_npv_size_kw=highest_npv.system_size_kw,
        lowest_export_size_kw=lowest_export.system_size_kw,
        roof_constrained_size_kw=(
            max(
                (
                    plan.system_size_kw
                    for plan in plans
                    if roof_limit_kw is not None
                    and plan.system_size_kw <= roof_limit_kw + 1e-9
                ),
                default=None,
            )
            if roof_limit_kw is not None
            else None
        ),
        budget_constrained_size_kw=max(
            (plan.system_size_kw for plan in affordable),
            default=None,
        ),
        explanation=message,
        candidate_count=len(evaluations),
        raw_load_matched_size_kw=raw_load_match,
        catalogue_maximum_size_kw=catalogue_max,
        catalogue_limited=catalogue_limited,
        grid_constrained_size_kw=None,
        candidate_limit_message=message,
        future_ready_size_kw=future_ready_size,
        raw_future_ready_size_kw=future_ready_size,
        future_load_priority=config.future_load_priority,
        export_heavy_alternative_kw=(
            highest_npv.system_size_kw if export_heavy else None
        ),
        export_heavy_generation_ratio=(generation_ratio if export_heavy else None),
        export_heavy_export_share_percent=(
            highest_npv.export_share_percent if export_heavy else None
        ),
        export_heavy_export_kwh=(
            highest_npv.first_year_export_kwh if export_heavy else None
        ),
        export_heavy_export_credit_pkr=(
            highest_npv.billing.export_credit_pkr
            if export_heavy and highest_npv.billing is not None
            else None
        ),
        export_heavy_npv_pkr=(highest_npv.cash_npv_pkr if export_heavy else None),
        export_heavy_reduced_export_npv_pkr=reduced_export_npv,
        export_heavy_zero_export_npv_pkr=zero_export_npv,
        export_heavy_pricing_confidence=(
            export_evaluation.price_confidence
            if export_evaluation is not None
            else None
        ),
        quotation_sizes_kw=quotation_sizes,
        primary_objective_label=objective_label,
        sizing_category=sizing_category,
        primary_generation_ratio=primary_generation_ratio,
        primary_export_share_percent=primary_recommended.export_share_percent,
        primary_grid_dependence_percent=primary_recommended.grid_dependence_percent,
    )


def rebuild_sizing_for_primary(
    config: PlanConfig,
    sizing: SizingRecommendation,
    primary: CandidateEvaluation | None,
    evaluations: tuple[CandidateEvaluation, ...],
) -> SizingRecommendation:
    """Rebase every sizing label and alternative on the authoritative winner."""
    if primary is None:
        return replace(
            sizing,
            selected=None,
            recommended=None,
            quotation_sizes_kw=(),
            conservative_alternative_kw=None,
            balanced_alternative_kw=None,
            primary_is_export_heavy_alternative=False,
        )
    plan = primary.plan
    annual_load = max(config.annual_consumption_kwh, 0.001)
    generation_ratio = plan.first_year_generation_kwh / annual_load
    eligible = [
        item
        for item in evaluations
        if item.priced
        and (
            item.all_mandatory_constraints_met
            or not has_active_mandatory_requirements(config)
        )
    ] or [primary]
    balanced = min(
        eligible,
        key=lambda item: (
            abs(item.plan.first_year_generation_kwh / annual_load - 1.0),
            item.plan.upfront_cost_pkr,
        ),
    )
    conservative = min(
        eligible,
        key=lambda item: (
            item.plan.upfront_cost_pkr,
            -item.plan.cash_npv_pkr,
        ),
    )
    export_heavy = max(
        eligible,
        key=lambda item: (
            item.plan.export_share_percent,
            item.plan.first_year_export_kwh,
            item.plan.cash_npv_pkr,
        ),
    )
    primary_is_export_heavy = (
        export_heavy.plan.identifiers.configuration_hash
        == plan.identifiers.configuration_hash
    )
    retention = max(0.001, 1 - config.losses.total_percent / 100)
    raw_pvout = export_heavy.plan.delivered_yield_kwh_per_kw_year / retention

    def export_case_npv(export_rate: float) -> float:
        case_config = replace(
            export_heavy.plan.configuration,
            export_rate_pkr_kwh=export_rate,
        )
        case = calculate_screening_plan(
            case_config,
            raw_pvout,
            system_size_kw=export_heavy.plan.system_size_kw,
            solar_cost_pkr=export_heavy.plan.solar_cost_pkr,
            battery_size_kwh=export_heavy.plan.battery_size_kwh,
            battery_cost_pkr=export_heavy.plan.battery_cost_pkr,
        )
        return case.cash_npv_pkr

    reduced_export_npv = export_case_npv(config.export_rate_pkr_kwh * 0.5)
    zero_export_npv = export_case_npv(0.0)
    mandatory_target = (
        config.bill_target_requirement_mode == BillTargetRequirementMode.MANDATORY
        and (
            config.effective_average_bill_target_pkr is not None
            or config.effective_peak_bill_target_pkr is not None
        )
    )
    if mandatory_target:
        category = "mandatory_target_driven"
    elif (
        config.backup_requirement_mode == RequirementMode.MANDATORY
        and plan.battery_size_kwh > 0
    ):
        category = "backup_driven"
    elif config.future_load_priority == "Mandatory":
        category = "future_readiness_driven"
    elif plan.export_share_percent >= 50:
        category = "highly_export_dependent"
    elif generation_ratio > 1.5:
        category = "highly_oversized"
    elif generation_ratio > 1.05:
        category = "moderately_oversized"
    elif (
        config.budget_requirement_mode == RequirementMode.MANDATORY
        and plan.upfront_cost_pkr >= config.budget_pkr * 0.95
    ):
        category = "budget_constrained"
    else:
        category = "balanced"
    return replace(
        sizing,
        selected=plan,
        recommended=plan,
        quotation_sizes_kw=(plan.system_size_kw,),
        sizing_category=category,
        primary_generation_ratio=generation_ratio,
        primary_export_share_percent=plan.export_share_percent,
        primary_grid_dependence_percent=plan.grid_dependence_percent,
        conservative_alternative_kw=conservative.plan.system_size_kw,
        balanced_alternative_kw=balanced.plan.system_size_kw,
        export_heavy_alternative_kw=export_heavy.plan.system_size_kw,
        export_heavy_generation_ratio=(
            export_heavy.plan.first_year_generation_kwh / annual_load
        ),
        export_heavy_export_share_percent=export_heavy.plan.export_share_percent,
        export_heavy_export_kwh=export_heavy.plan.first_year_export_kwh,
        export_heavy_export_credit_pkr=(
            export_heavy.plan.billing.export_credit_pkr
            if export_heavy.plan.billing is not None
            else None
        ),
        export_heavy_npv_pkr=export_heavy.plan.cash_npv_pkr,
        export_heavy_reduced_export_npv_pkr=reduced_export_npv,
        export_heavy_zero_export_npv_pkr=zero_export_npv,
        export_heavy_pricing_confidence=export_heavy.price_confidence,
        primary_is_export_heavy_alternative=primary_is_export_heavy,
    )


__all__ = [
    "STANDARD_BATTERY_SIZES_KWH",
    "STANDARD_INVERTER_SIZES_KW",
    "battery_candidate_sizes",
    "build_recommendation_bundle",
    "build_sizing_summary",
    "candidate_summary",
    "evaluate_candidate_grid",
    "evaluate_candidate_summary",
    "evaluate_compact_candidate_grid",
    "evaluate_selected_plan",
    "generate_compact_candidate_set",
    "generate_candidate_set",
    "generate_candidates",
    "inverter_candidate_sizes",
    "rebuild_sizing_for_primary",
    "select_future_ready_summary",
    "solar_candidate_sizes",
]
