from __future__ import annotations

from collections.abc import Iterable

from greeninvest.config.defaults import PANEL_AREA_M2_PER_KW
from greeninvest.core.models import CandidateEvaluation


def annual_energy_load_match_kw(
    annual_load_kwh: float,
    delivered_yield_kwh_per_kw_year: float,
) -> float:
    return max(0.0, annual_load_kwh) / max(
        1e-9,
        delivered_yield_kwh_per_kw_year,
    )


def roof_capacity_limit_kw(
    roof_area_m2: float,
    usable_roof_percent: float,
) -> float | None:
    """Return a screening PV limit from declared usable roof area.

    This is deliberately an area allowance, not a panel-layout or structural
    design. Unknown or zero inputs leave roof space outside candidate ranking.
    """
    if roof_area_m2 <= 0 or usable_roof_percent <= 0:
        return None
    usable_area_m2 = roof_area_m2 * min(100.0, usable_roof_percent) / 100
    return usable_area_m2 / PANEL_AREA_M2_PER_KW


def roof_area_required_m2(
    solar_size_kw: float,
    usable_roof_percent: float = 100.0,
) -> float | None:
    """Return total roof area needed under the same screening allowance."""
    if solar_size_kw <= 0 or usable_roof_percent <= 0:
        return None
    return (
        solar_size_kw * PANEL_AREA_M2_PER_KW / (min(100.0, usable_roof_percent) / 100)
    )


def minimum_solar_size_for_load_coverage(
    evaluations: Iterable[CandidateEvaluation],
    target_percent: float,
) -> float | None:
    eligible = [
        item.plan.system_size_kw
        for item in evaluations
        if item.plan.solar_fraction_percent >= target_percent - 1e-9
    ]
    return min(eligible) if eligible else None


def marginal_npv_per_added_kw(
    lower: CandidateEvaluation,
    upper: CandidateEvaluation,
) -> float | None:
    added_kw = upper.plan.system_size_kw - lower.plan.system_size_kw
    if added_kw <= 0:
        return None
    return (upper.plan.cash_npv_pkr - lower.plan.cash_npv_pkr) / added_kw
