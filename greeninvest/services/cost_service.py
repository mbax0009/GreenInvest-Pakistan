from __future__ import annotations

import math
from dataclasses import dataclass, replace

from greeninvest.config.model_version import COST_ESTIMATION_VERSION
from greeninvest.core.inverter_catalogue import inverter_for_config
from greeninvest.core.models import PlanConfig, PriceSource, SystemArchitecture
from greeninvest.services.architecture_service import (
    InverterArchitecture,
    resolve_inverter_architecture,
)
from greeninvest.services.cost_catalogue_service import (
    CostCatalogue,
    PriceEvidence,
    find_price,
    quotation_evidence,
    unpriced_evidence,
)
from greeninvest.services.market_pricing_service import market_price


@dataclass(frozen=True)
class CostEstimate:
    total_cost_pkr: float | None
    source: PriceSource
    confidence: str
    version: str
    explanation: str
    components: tuple[tuple[str, float], ...] = ()
    price_evidence: tuple[PriceEvidence, ...] = ()

    @property
    def priced(self) -> bool:
        return self.total_cost_pkr is not None


def _source_for_evidence(evidence: tuple[PriceEvidence, ...]) -> PriceSource:
    methods = {item.pricing_method for item in evidence}
    if "UNPRICED" in methods:
        return PriceSource.UNPRICED
    if "COMMERCIAL_ESTIMATE" in methods:
        return PriceSource.RANGE_CATALOGUE
    if methods & {"INTERPOLATED_REFERENCE", "EXTRAPOLATED_REFERENCE", "MARKET_RATE"}:
        return PriceSource.INTERPOLATED_CATALOGUE
    if methods == {"USER_QUOTATION"}:
        return PriceSource.USER_QUOTATION
    return PriceSource.REFERENCE_CATALOGUE


def _confidence_for_evidence(evidence: tuple[PriceEvidence, ...]) -> str:
    order = {"High": 0, "Medium": 1, "Low": 2, "Unavailable": 3}
    return max((item.confidence for item in evidence), key=lambda item: order[item])


def _estimate_from_evidence(
    evidence: tuple[PriceEvidence, ...],
    *,
    labels: tuple[str, ...],
) -> CostEstimate:
    if any(not item.priced for item in evidence):
        return CostEstimate(
            total_cost_pkr=None,
            source=PriceSource.UNPRICED,
            confidence="Unavailable",
            version=COST_ESTIMATION_VERSION,
            explanation=" ".join(item.explanation for item in evidence),
            price_evidence=evidence,
        )
    total = sum(float(item.total_price_pkr or 0.0) for item in evidence)
    return CostEstimate(
        total_cost_pkr=total,
        source=_source_for_evidence(evidence),
        confidence=_confidence_for_evidence(evidence),
        version=COST_ESTIMATION_VERSION,
        explanation=" ".join(item.explanation for item in evidence),
        components=tuple(
            (label, float(item.total_price_pkr or 0.0))
            for label, item in zip(labels, evidence, strict=True)
        ),
        price_evidence=evidence,
    )


def panel_price_pkr_per_watt(cost_data: CostCatalogue) -> float:
    """Return the single active editable panel market rate."""
    records = [
        record
        for record in cost_data.active_records
        if record.equipment_type == "solar_panel"
        and record.technology.casefold() == "standard"
        and record.size_unit == "W"
    ]
    if len(records) != 1:
        raise ValueError(
            "Pricing catalogue must contain exactly one active standard "
            "solar-panel PKR/W rate."
        )
    rate = records[0].cost_per_unit_pkr
    if not math.isfinite(rate) or rate < 0:
        raise ValueError("Solar-panel PKR/W rate must be finite and non-negative.")
    return rate


def estimate_panel_cost(
    cost_data: CostCatalogue,
    solar_capacity_kw: float,
) -> CostEstimate:
    """Price theoretical panel capacity without commercial-panel rounding."""
    requested_watts = solar_capacity_kw * 1000
    panel_rate = panel_price_pkr_per_watt(cost_data)
    panel_cost_pkr = solar_capacity_kw * 1000 * panel_rate
    evidence = find_price(
        cost_data,
        equipment_type="solar_panel",
        requested_size=requested_watts,
        size_unit="W",
        technology="standard",
        region="Pakistan",
    )
    if not evidence.priced:
        return _estimate_from_evidence((evidence,), labels=("Solar panels",))
    evidence = replace(
        evidence,
        total_price_pkr=panel_cost_pkr,
        screening_low_pkr=panel_cost_pkr,
        screening_high_pkr=panel_cost_pkr,
        explanation=(
            f"{solar_capacity_kw:g} kW × 1,000 × PKR {panel_rate:,.2f}/W "
            f"= PKR {panel_cost_pkr:,.0f}. Capacity is not rounded to a "
            "commercial panel wattage."
        ),
    )
    return _estimate_from_evidence((evidence,), labels=("Solar panels",))


def estimate_balance_of_system_cost(
    cost_data: CostCatalogue,
    solar_capacity_kw: float,
) -> PriceEvidence:
    """Price the non-panel installation scope from its own fixed curve.

    Balance-of-system values are deliberately independent of the editable panel
    and inverter prices.  This prevents a panel or inverter edit from being
    cancelled by an equal and opposite change in a derived residual.
    """
    if solar_capacity_kw <= 0:
        return PriceEvidence(
            equipment_type="balance_of_system",
            requested_size=0.0,
            size_unit="kW",
            total_price_pkr=0.0,
            pricing_method="not_applicable",
            record_ids=(),
            source="No solar capacity selected",
            effective_date=None,
            confidence="High",
            is_user_quotation=False,
            screening_low_pkr=0.0,
            screening_high_pkr=0.0,
            explanation="No balance-of-system or installation scope is required.",
            included_components=("installation", "mounting", "balance_of_system"),
        )

    evidence = find_price(
        cost_data,
        equipment_type="balance_of_system",
        requested_size=solar_capacity_kw,
        size_unit="kW",
        technology="standard",
        region="Pakistan",
    )
    if not evidence.priced:
        return unpriced_evidence(
            equipment_type="balance_of_system",
            requested_size=solar_capacity_kw,
            size_unit="kW",
            explanation=(
                "No independent balance-of-system curve is available for "
                "mounting, wiring, protection, earthing, labour, transport, "
                "design, and commissioning."
            ),
        )
    return replace(
        evidence,
        equipment_type="balance_of_system",
        explanation=(
            f"{evidence.explanation} This independent allowance covers mounting, "
            "structure, DC/AC wiring, protection, earthing, installation labour, "
            "transport, design, and commissioning; it does not change when panel "
            "or inverter prices are edited."
        ),
        included_components=("installation", "mounting", "balance_of_system"),
    )


def estimate_solar_cost(
    config: PlanConfig,
    cost_data: CostCatalogue,
    size_kw: float,
    *,
    selected: bool = False,
) -> CostEstimate:
    if selected and config.solar_quote_pkr > 0:
        evidence = quotation_evidence(
            equipment_type="solar_system",
            requested_size=size_kw,
            size_unit="kW",
            total_price_pkr=config.solar_quote_pkr,
            explanation=(
                "Uses the user-provided solar-component quotation only for this "
                "exact selected configuration."
            ),
        )
    else:
        evidence = find_price(
            cost_data,
            equipment_type="solar_system",
            requested_size=size_kw,
            size_unit="kW",
            technology="standard" if size_kw <= 20 else "commercial",
            region="Pakistan",
        )
    return _estimate_from_evidence((evidence,), labels=("Solar system",))


def estimate_battery_cost(
    config: PlanConfig,
    cost_data: CostCatalogue,
    size_kwh: float,
    *,
    selected: bool = False,
) -> CostEstimate:
    if size_kwh <= 0:
        evidence = PriceEvidence(
            equipment_type="battery",
            requested_size=0.0,
            size_unit="kWh",
            total_price_pkr=0.0,
            pricing_method="not_applicable",
            record_ids=(),
            source="No battery selected",
            effective_date=None,
            confidence="High",
            is_user_quotation=False,
            screening_low_pkr=0.0,
            screening_high_pkr=0.0,
            explanation="No battery capacity is included.",
        )
    elif selected and config.battery_total_cost_pkr > 0:
        evidence = quotation_evidence(
            equipment_type="battery",
            requested_size=size_kwh,
            size_unit="kWh",
            total_price_pkr=config.battery_total_cost_pkr,
            explanation=(
                "Uses the user-provided battery-component quotation only for this "
                "exact selected configuration."
            ),
        )
    else:
        technology = config.quote_battery_chemistry.strip() or "LiFePO4"
        evidence = market_price(config, "battery", size_kwh) or find_price(
            cost_data,
            equipment_type="battery",
            requested_size=size_kwh,
            size_unit="kWh",
            technology=technology,
            region="Pakistan",
        )
    return _estimate_from_evidence((evidence,), labels=("Battery equipment",))


def _quoted_or_catalogue_inverter(
    config: PlanConfig,
    catalogue: CostCatalogue,
    *,
    equipment_type: str,
    catalogue_equipment_type: str | None = None,
    requested_size: float,
    selected: bool,
    quote_pkr: float = 0.0,
    included: bool = False,
) -> PriceEvidence:
    if requested_size <= 0 or included:
        return PriceEvidence(
            equipment_type=equipment_type,
            requested_size=max(0.0, requested_size),
            size_unit="kW",
            total_price_pkr=0.0,
            pricing_method="included_or_not_applicable",
            record_ids=(),
            source=(
                "Included in another quoted component"
                if included and selected
                else "Included in solar-system catalogue price"
                if included
                else "Not applicable"
            ),
            effective_date=None,
            confidence="High",
            is_user_quotation=bool(included and selected),
            screening_low_pkr=0.0,
            screening_high_pkr=0.0,
            explanation=(
                f"{equipment_type.replace('_', ' ').title()} is already included "
                + (
                    "in the selected quotation and is not counted twice."
                    if selected
                    else "in the solar-system catalogue price and is not counted twice."
                )
                if included
                else f"No {equipment_type.replace('_', ' ')} is required."
            ),
        )
    if selected and quote_pkr > 0:
        return quotation_evidence(
            equipment_type=equipment_type,
            requested_size=requested_size,
            size_unit="kW",
            total_price_pkr=quote_pkr,
            explanation=(
                f"Uses the user-provided {equipment_type.replace('_', ' ')} "
                "quotation for this exact configuration."
            ),
        )
    evidence = market_price(
        config,
        "hybrid"
        if (catalogue_equipment_type or equipment_type) == "single_hybrid"
        else "pv_inverter",
        requested_size,
    ) or find_price(
        catalogue,
        equipment_type=catalogue_equipment_type or equipment_type,
        requested_size=requested_size,
        size_unit="kW",
        technology="standard",
        region="Pakistan",
    )
    return (
        replace(evidence, equipment_type=equipment_type)
        if catalogue_equipment_type is not None
        else evidence
    )


def _normalised_included_components(config: PlanConfig) -> set[str]:
    return {
        component.strip().casefold().replace("-", " ").replace("_", " ")
        for component in config.quote_included_components
    }


def estimate_equipment_cost(
    config: PlanConfig,
    cost_data: CostCatalogue,
    *,
    solar_size_kw: float,
    battery_size_kwh: float,
    inverter_size_kw: float,
    selected: bool = False,
    resolved_architecture: InverterArchitecture | None = None,
) -> CostEstimate:
    """Price each component once from the catalogue or exact selected quote."""
    included = _normalised_included_components(config) if selected else set()
    market_panel = market_price(config, "panel", solar_size_kw * 1000)
    solar_estimate = (
        estimate_solar_cost(
            config,
            cost_data,
            solar_size_kw,
            selected=True,
        )
        if selected and config.solar_quote_pkr > 0
        else _estimate_from_evidence((market_panel,), labels=("Solar panels",))
        if market_panel is not None
        else estimate_panel_cost(cost_data, solar_size_kw)
    )
    solar = solar_estimate.price_evidence[0]
    battery = estimate_battery_cost(
        config,
        cost_data,
        battery_size_kwh,
        selected=selected and battery_size_kwh > 0,
    ).price_evidence[0]
    if resolved_architecture is None:
        resolved_architecture = resolve_inverter_architecture(
            config,
            solar_size_kw=solar_size_kw,
            battery_size_kwh=battery_size_kwh,
            battery_inverter_kw=config.battery_inverter_continuous_kw
            or inverter_size_kw,
            selected=selected,
        )
    pv_size = resolved_architecture.pv_inverter_rating_kw
    battery_inverter_size = resolved_architecture.battery_inverter_continuous_kw
    system_architecture = resolved_architecture.system_architecture

    evidence: list[PriceEvidence] = [solar, battery]
    labels: list[str] = [
        "Quoted solar scope"
        if solar.equipment_type == "solar_system" and solar.is_user_quotation
        else "Solar panels",
        "Battery equipment",
    ]
    catalogue_pv_inverter_included = "pv_inverter" in solar.included_components
    if battery_size_kwh > 0 and system_architecture == SystemArchitecture.SINGLE_HYBRID:
        hybrid_size = max(pv_size, battery_inverter_size)
        hybrid_included = bool(
            included
            & {
                "inverter",
                "hybrid inverter",
                "pv inverter",
                "battery inverter",
            }
        )
        hybrid = _quoted_or_catalogue_inverter(
            config,
            cost_data,
            equipment_type="single_hybrid",
            requested_size=hybrid_size,
            selected=selected,
            quote_pkr=config.inverter_quote_pkr,
            included=hybrid_included,
        )
        evidence.append(hybrid)
        labels.append("Single hybrid inverter")
    else:
        pv_inverter = _quoted_or_catalogue_inverter(
            config,
            cost_data,
            equipment_type="pv_inverter",
            requested_size=pv_size,
            selected=selected,
            quote_pkr=config.inverter_quote_pkr,
            included=(
                catalogue_pv_inverter_included
                or bool(included & {"inverter", "pv inverter"})
            ),
        )
        evidence.append(pv_inverter)
        labels.append("PV inverter")
        if battery_size_kwh > 0:
            battery_inverter = _quoted_or_catalogue_inverter(
                config,
                cost_data,
                equipment_type="battery_inverter",
                catalogue_equipment_type="single_hybrid",
                requested_size=battery_inverter_size,
                selected=selected,
                included=bool(
                    included & {"inverter", "battery inverter", "storage inverter"}
                ),
            )
            evidence.append(battery_inverter)
            labels.append("Battery inverter")

    architecture_type = {
        SystemArchitecture.AC_COUPLED: "ac_coupled",
        SystemArchitecture.MODULAR_HYBRID: "modular_hybrid",
    }.get(system_architecture)
    if architecture_type is not None and battery_size_kwh > 0:
        architecture = find_price(
            cost_data,
            equipment_type=architecture_type,
            requested_size=max(pv_size, battery_inverter_size),
            size_unit="kW",
            technology="standard",
            region="Pakistan",
        )
        evidence.append(architecture)
        labels.append(config.system_architecture.value + " premium")

    if not solar.is_user_quotation or solar.equipment_type == "solar_panel":
        balance_of_system = estimate_balance_of_system_cost(
            cost_data,
            solar_size_kw,
        )
        evidence.append(balance_of_system)
        labels.append("Structure, balance of system and installation")

    quoted_scope_total = sum(
        (
            config.quote_structures_pkr,
            config.quote_installation_pkr,
            config.quote_protections_pkr,
            config.quote_monitoring_pkr,
            config.quote_taxes_pkr,
            config.quote_warranty_pkr,
            config.quote_other_charges_pkr,
        )
    )
    if selected and quoted_scope_total > 0:
        evidence.append(
            quotation_evidence(
                equipment_type="installation_and_other_quote_scope",
                requested_size=solar_size_kw,
                size_unit="kW",
                total_price_pkr=quoted_scope_total,
                explanation=(
                    "Adds the user-entered structures, installation, protections, "
                    "monitoring, taxes, warranty, and other quoted charges once."
                ),
            )
        )
        labels.append("Installation and other quoted scope")

    return _estimate_from_evidence(tuple(evidence), labels=tuple(labels))


def estimate_architecture_cost(
    config: PlanConfig,
    cost_data: CostCatalogue,
    *,
    solar_size_kw: float,
    battery_size_kwh: float,
    inverter_size_kw: float,
) -> PriceEvidence:
    if battery_size_kwh <= 0:
        return unpriced_evidence(
            equipment_type="architecture",
            requested_size=0.0,
            size_unit="kW",
            explanation="No storage architecture premium is required.",
        )
    equipment_type = {
        SystemArchitecture.AC_COUPLED: "ac_coupled",
        SystemArchitecture.MODULAR_HYBRID: "modular_hybrid",
        SystemArchitecture.SINGLE_HYBRID: "single_hybrid",
    }.get(config.system_architecture)
    if equipment_type is None:
        return PriceEvidence(
            equipment_type="architecture",
            requested_size=inverter_size_kw,
            size_unit="kW",
            total_price_pkr=0.0,
            pricing_method="not_applicable",
            record_ids=(),
            source="Separate inverter architecture",
            effective_date=None,
            confidence="High",
            is_user_quotation=False,
            screening_low_pkr=0.0,
            screening_high_pkr=0.0,
            explanation="No separate architecture premium is applied.",
        )
    return find_price(
        cost_data,
        equipment_type=equipment_type,
        requested_size=inverter_for_config(
            config, "hybrid", max(solar_size_kw, inverter_size_kw)
        ).capacity_kw,
        size_unit="kW",
        technology="standard",
        region="Pakistan",
    )


__all__ = [
    "CostEstimate",
    "estimate_architecture_cost",
    "estimate_balance_of_system_cost",
    "estimate_battery_cost",
    "estimate_equipment_cost",
    "estimate_panel_cost",
    "estimate_solar_cost",
    "panel_price_pkr_per_watt",
]
