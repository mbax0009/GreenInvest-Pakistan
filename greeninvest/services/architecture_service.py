from __future__ import annotations

from dataclasses import dataclass, replace

from greeninvest.core.inverter_catalogue import inverter_for_config
from greeninvest.core.models import PlanConfig, SystemArchitecture


@dataclass(frozen=True, slots=True)
class InverterArchitecture:
    system_architecture: SystemArchitecture
    inverter_rating_kw: float
    inverter_surge_rating_kw: float
    pv_inverter_rating_kw: float
    battery_inverter_continuous_kw: float
    battery_inverter_surge_kw: float
    backup_circuit_continuous_kw: float
    backup_circuit_surge_kw: float


def resolve_inverter_architecture(
    config: PlanConfig,
    *,
    solar_size_kw: float,
    battery_size_kwh: float,
    battery_inverter_kw: float,
    selected: bool = False,
) -> InverterArchitecture:
    architecture = config.system_architecture
    if selected:
        pv_inverter = (
            config.pv_inverter_rating_kw
            if config.pv_inverter_rating_kw > 0
            else max(0.0, config.inverter_rating_kw)
        )
        battery_inverter = (
            config.battery_inverter_continuous_kw
            if config.battery_inverter_continuous_kw > 0
            else (
                config.inverter_rating_kw
                if architecture == SystemArchitecture.SINGLE_HYBRID
                else 0.0
            )
        )
        battery_surge = (
            config.battery_inverter_surge_kw
            if config.battery_inverter_surge_kw > 0
            else config.inverter_surge_rating_kw
        )
    else:
        pv_required = (
            max(config.pv_inverter_rating_kw, solar_size_kw)
            if solar_size_kw > 0
            else 0.0
        )
        if battery_size_kwh <= 0:
            architecture = SystemArchitecture.SOLAR_ONLY
        if architecture == SystemArchitecture.SINGLE_HYBRID:
            shared = inverter_for_config(
                config,
                "hybrid",
                max(pv_required, battery_inverter_kw if battery_size_kwh > 0 else 0.0),
            ).capacity_kw
            pv_inverter = shared if solar_size_kw > 0 else 0.0
            battery_inverter = shared if battery_size_kwh > 0 else 0.0
        else:
            pv_inverter = inverter_for_config(
                config, "pv_inverter", pv_required
            ).capacity_kw
            battery_inverter = (
                inverter_for_config(config, "hybrid", battery_inverter_kw).capacity_kw
                if battery_size_kwh > 0
                else 0.0
            )
        battery_surge = battery_inverter * 1.5

    if architecture == SystemArchitecture.SOLAR_ONLY:
        battery_inverter = 0.0
        battery_surge = 0.0
        legacy_continuous = pv_inverter
        legacy_surge = config.inverter_surge_rating_kw or pv_inverter * 1.5
    elif architecture == SystemArchitecture.UNKNOWN:
        # Preserve the stated ratings without asserting how equipment is wired.
        legacy_continuous = max(pv_inverter, battery_inverter)
        legacy_surge = max(config.inverter_surge_rating_kw, battery_surge)
    elif architecture == SystemArchitecture.SINGLE_HYBRID:
        legacy_continuous = max(pv_inverter, battery_inverter)
        legacy_surge = max(config.inverter_surge_rating_kw, battery_surge)
    else:
        legacy_continuous = battery_inverter
        legacy_surge = battery_surge
    return InverterArchitecture(
        system_architecture=architecture,
        inverter_rating_kw=legacy_continuous,
        inverter_surge_rating_kw=legacy_surge,
        pv_inverter_rating_kw=pv_inverter,
        battery_inverter_continuous_kw=battery_inverter,
        battery_inverter_surge_kw=battery_surge,
        backup_circuit_continuous_kw=(
            config.backup_circuit_continuous_kw
            if config.backup_circuit_continuous_kw > 0
            else config.critical_load_kw
        ),
        backup_circuit_surge_kw=(
            config.backup_circuit_surge_kw
            if config.backup_circuit_surge_kw > 0
            else config.critical_surge_load_kw
        ),
    )


def configure_inverter_architecture(
    config: PlanConfig,
    *,
    solar_size_kw: float,
    battery_size_kwh: float,
    battery_inverter_kw: float,
    selected: bool = False,
) -> PlanConfig:
    resolved = resolve_inverter_architecture(
        config,
        solar_size_kw=solar_size_kw,
        battery_size_kwh=battery_size_kwh,
        battery_inverter_kw=battery_inverter_kw,
        selected=selected,
    )
    return replace(
        config,
        inverter_rating_kw=resolved.inverter_rating_kw,
        inverter_surge_rating_kw=resolved.inverter_surge_rating_kw,
        pv_inverter_rating_kw=resolved.pv_inverter_rating_kw,
        battery_inverter_continuous_kw=resolved.battery_inverter_continuous_kw,
        battery_inverter_surge_kw=resolved.battery_inverter_surge_kw,
        backup_circuit_continuous_kw=resolved.backup_circuit_continuous_kw,
        backup_circuit_surge_kw=resolved.backup_circuit_surge_kw,
        architecture_cost_pkr=0.0,
        system_architecture=resolved.system_architecture,
    )


__all__ = ["configure_inverter_architecture"]
