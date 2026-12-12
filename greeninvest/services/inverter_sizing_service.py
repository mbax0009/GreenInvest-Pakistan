from __future__ import annotations

from dataclasses import asdict
from typing import Any

from greeninvest.core.inverter_catalogue import inverter_for_config
from greeninvest.core.inverter_sizing import (
    MAX_AUTOMATIC_DC_AC_RATIO,
    TARGET_DC_AC_RATIO,
    dc_ac_ratio,
)
from greeninvest.core.models import DecisionMode, PlanResult, SystemArchitecture


def inverter_sizing_evidence(plan: PlanResult) -> dict[str, Any]:
    """Explain the exact evaluated hardware duties without claiming certification."""
    config = plan.configuration
    ratio = dc_ac_ratio(plan.system_size_kw, plan.pv_inverter_rating_kw)
    continuous_required = config.critical_load_kw * 1.25
    surge_required = max(config.critical_load_kw, config.critical_surge_load_kw) * 1.1
    has_battery = plan.battery_size_kwh > 0
    if plan.system_size_kw <= 0:
        status = "No solar array"
    elif ratio is None:
        status = "PV inverter rating missing"
    elif ratio > MAX_AUTOMATIC_DC_AC_RATIO + 1e-9:
        status = "Review DC loading"
    else:
        status = "Within capacity-screening policy"
    shared = plan.system_architecture == SystemArchitecture.SINGLE_HYBRID
    if ratio is None:
        explanation = (
            "A DC/AC ratio needs both a solar array and a positive PV inverter rating."
        )
    else:
        explanation = (
            f"{plan.system_size_kw:g} kW DC panels / "
            f"{plan.pv_inverter_rating_kw:g} kW AC PV output = {ratio:.2f} DC/AC. "
            + (
                "The inverter covers the full panel nameplate capacity. "
                if ratio <= MAX_AUTOMATIC_DC_AC_RATIO + 1e-9
                else "The inverter is below the panel nameplate capacity and does not meet the automatic sizing policy. "
            )
            + "Automatic recommendations use compatible catalogue capacities covering solar DC kWp; unmatched duties are explicitly estimated. "
            "A smaller quoted inverter needs model-specific PV input and clipping checks; "
            "the AC rating caps instantaneous output."
        )
    if has_battery:
        explanation += (
            " One hybrid inverter serves PV and battery duties; its output is shared, not added."
            if shared
            else " Battery-inverter power is a separate duty from PV conversion. Battery kWh describes stored energy, not inverter kW."
        )
        explanation += (
            f" Backup power is checked against {continuous_required:g} kW continuous "
            f"and {surge_required:g} kW startup demand from the protected loads, "
            "including screening margins. More battery kWh adds duration; it does not "
            "by itself call for a larger inverter."
        )
    if plan.system_architecture == SystemArchitecture.UNKNOWN:
        explanation += " The wiring architecture is unspecified; do not assume that PV and battery outputs can be combined or support islanded operation."
    equipment = []
    if config.decision_mode == DecisionMode.RECOMMEND_SYSTEM:
        duties = (
            [
                (
                    "Shared hybrid inverter",
                    "hybrid",
                    max(
                        plan.pv_inverter_rating_kw, plan.battery_inverter_continuous_kw
                    ),
                )
            ]
            if shared and has_battery
            else [("PV inverter", "pv_inverter", plan.pv_inverter_rating_kw)]
            + (
                [("Battery inverter", "hybrid", plan.battery_inverter_continuous_kw)]
                if has_battery
                else []
            )
        )
        for role, kind, required in duties:
            if required <= 0:
                continue
            selection = inverter_for_config(config, kind, required)
            manual = getattr(config, f"manual_{kind}_rate")
            basis = (
                "Your entered rate overrides the listing price."
                if config.equipment_pricing_mode == "components" and manual > 0
                else "Hardware capacity uses this listing; cost uses your editable reference catalogue."
                if config.equipment_pricing_mode == "catalogue"
                else "Whole listed units are priced; a market-average or price-band target chooses the reference model."
            )
            equipment.append(
                {"role": role, **asdict(selection), "pricing_basis": basis}
            )
    return {
        "equipment": equipment,
        "solar_dc_kw": plan.system_size_kw,
        "pv_inverter_ac_kw": plan.pv_inverter_rating_kw,
        "dc_ac_ratio": ratio,
        "target_dc_ac_ratio": TARGET_DC_AC_RATIO,
        "automatic_max_dc_ac_ratio": MAX_AUTOMATIC_DC_AC_RATIO,
        "status": status,
        "explanation": explanation,
        "shared_hybrid_output": shared,
        "backup_required_continuous_kw": continuous_required if has_battery else None,
        "backup_required_surge_kw": surge_required if has_battery else None,
        "backup_continuous_met": (
            plan.battery_inverter_continuous_kw + 1e-9 >= continuous_required
            if has_battery
            else None
        ),
        "backup_surge_met": (
            plan.battery_inverter_surge_kw + 1e-9 >= surge_required
            if has_battery
            else None
        ),
        "compatibility_verified": False,
        "datasheet_checks": [
            "Permitted PV array/DC input power for the exact inverter model",
            "Cold-weather string open-circuit voltage below maximum DC voltage",
            "Hot-weather operating voltage inside the MPPT range",
            "Per-MPPT/string short-circuit and usable input-current limits",
            "Continuous and surge AC output at the site's temperature and required duration",
            "Battery voltage, BMS current/power limits and approved inverter communication",
            "Connection phases and AC-coupling/islanding controls, where applicable",
        ],
        "clipping_note": (
            "Clipping is a monthly screening approximation, not an hourly weather simulation. "
            "A zero modeled clipping loss does not certify zero real-world clipping."
        ),
    }
