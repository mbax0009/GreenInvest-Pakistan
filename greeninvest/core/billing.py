from __future__ import annotations

from math import isclose

from greeninvest.config.tariffs import (
    ILLUSTRATIVE_TARIFF,
    supplied_schedule_fixed_charge,
)
from greeninvest.core import billing_engine as _engine
from greeninvest.core.models import PlanConfig, TariffMode

SLAB_LIFECYCLE_MARKER = "greeninvest:slab-lifecycle"


def _uses_consumption_slabs(config: PlanConfig) -> bool:
    """Use slabs for the default and marked lifecycle projections only."""

    reference_rate_is_unchanged = isclose(
        config.import_tariff_pkr_kwh,
        ILLUSTRATIVE_TARIFF.import_tariff_pkr_kwh,
        rel_tol=0.0,
        abs_tol=1e-9,
    )
    lifecycle_projection = SLAB_LIFECYCLE_MARKER in config.tariff_source_reference
    return (
        config.tariff_mode == TariffMode.FLAT
        and _engine.uses_pakistan_consumption_slabs(
            config.tariff_version,
            manual_override=config.tariff_manual_override,
        )
        and (reference_rate_is_unchanged or lifecycle_projection)
    )


def _fixed_grid_charge(kwh: float, config: PlanConfig) -> float:
    """Use category fixed charges unless the consumer selected manual rates."""

    if _uses_consumption_slabs(config):
        return supplied_schedule_fixed_charge(
            customer_type=config.customer_type,
            connected_load_kw=config.connection_load_kw,
            residential_phase=config.residential_connection_phase,
        )
    return max(0.0, config.fixed_monthly_charge_pkr)


# The engine resolves these globals at calculation time. Keeping compatibility
# rules here avoids duplicating its export-credit and reconciliation logic.
_engine._uses_consumption_slabs = _uses_consumption_slabs
_engine._fixed_grid_charge = _fixed_grid_charge

calculate_billing = _engine.calculate_billing
billing_balance_error = _engine.billing_balance_error

__all__ = [
    "SLAB_LIFECYCLE_MARKER",
    "billing_balance_error",
    "calculate_billing",
]
