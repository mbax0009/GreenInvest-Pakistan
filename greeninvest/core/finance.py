from __future__ import annotations

from dataclasses import replace

from greeninvest.config.tariffs import uses_pakistan_consumption_slabs
from greeninvest.core import finance_engine as _engine
from greeninvest.core.billing import SLAB_LIFECYCLE_MARKER, calculate_billing
from greeninvest.core.models import PlanConfig, TariffMode


def _mark_lifecycle_config(config: PlanConfig) -> PlanConfig:
    """Mark slab escalation so direct custom-rate callers remain flat."""

    if config.tariff_mode == TariffMode.FLAT and uses_pakistan_consumption_slabs(
        config.tariff_version,
        manual_override=config.tariff_manual_override,
    ):
        source = config.tariff_source_reference
        if SLAB_LIFECYCLE_MARKER not in source:
            config = replace(
                config,
                tariff_source_reference=f"{source} | {SLAB_LIFECYCLE_MARKER}",
            )
    return config


def _calculate_lifecycle_billing(config: PlanConfig, *args, **kwargs):
    return calculate_billing(_mark_lifecycle_config(config), *args, **kwargs)


_engine.calculate_billing = _calculate_lifecycle_billing

FinancialCalculation = _engine.FinancialCalculation
_calculate_financials = _engine.calculate_financials


def calculate_financials(config: PlanConfig, *args, **kwargs):
    """Run lifecycle finance with the slab marker copied only once per plan."""

    return _calculate_financials(_mark_lifecycle_config(config), *args, **kwargs)


calculate_irr = _engine.calculate_irr
calculate_payback = _engine.calculate_payback

__all__ = [
    "FinancialCalculation",
    "calculate_financials",
    "calculate_irr",
    "calculate_payback",
]
