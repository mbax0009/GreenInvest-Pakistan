"""Capacity screening, not manufacturer/string-design compatibility approval."""

from __future__ import annotations

from greeninvest.core.inverter_catalogue import (
    inverter_for_config,
    listed_inverter_ratings,
    select_inverter,
)
from greeninvest.core.models import PlanConfig

# Generated recommendations cover the full panel nameplate capacity using
# compatible price listings. Deliberate DC oversizing can be valid with a
# verified model/string design, but we do not have that evidence for auto sizing.
# This is a product policy, not a universal electrical or manufacturer limit.
TARGET_DC_AC_RATIO = 1.0
MAX_AUTOMATIC_DC_AC_RATIO = 1.0
PV_INVERTER_RATINGS_KW = listed_inverter_ratings("pv_inverter")


def automatic_pv_inverter_kw(
    solar_dc_kw: float, *, config: PlanConfig | None = None
) -> float:
    """Use a listed PV converter, or label a genuinely unmatched duty as estimated."""
    if config is not None:
        return inverter_for_config(config, "pv_inverter", solar_dc_kw).capacity_kw
    return select_inverter(solar_dc_kw).capacity_kw


def dc_ac_ratio(solar_dc_kw: float, inverter_ac_kw: float) -> float | None:
    """None is JSON-safe and means the ratio is not defined, never 'infinity'."""
    if solar_dc_kw <= 0 or inverter_ac_kw <= 0:
        return None
    return solar_dc_kw / inverter_ac_kw
