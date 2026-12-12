from __future__ import annotations

from dataclasses import replace

from greeninvest.config.tariff_schedule import (
    COMMERCIAL_TARIFFS,
    INDUSTRIAL_TARIFFS,
    PAKISTAN_CONSUMPTION_SLAB_VERSION,
    PAKISTAN_CONSUMPTION_SLABS,
    RESIDENTIAL_FIXED_CHARGES_PKR_MONTH,
    ConsumptionSlab,
    LoadTariff,
    TariffAssumption,
    commercial_tariff,
    consumption_slab,
    industrial_tariff,
    residential_energy_charge,
    supplied_schedule_energy_charge,
    supplied_schedule_fixed_charge,
    tariff_customer_class,
    tariff_disclosure,
    uses_pakistan_consumption_slabs,
)
from greeninvest.config.tariff_schedule import (
    PAKISTAN_CONSUMPTION_SLAB_TARIFF as _BASE_SLAB_TARIFF,
)

# Lifecycle escalation needs one scalar reference even though first-year bills
# use category-specific schedules. It does not replace any first-year rate.
PAKISTAN_CONSUMPTION_SLAB_TARIFF = replace(
    _BASE_SLAB_TARIFF,
    import_tariff_pkr_kwh=47.69,
    tax_treatment=(
        "The displayed PKR 47.69/kWh is the lifecycle escalation reference, "
        "not a universal rate. Monthly billing selects the applicable "
        "residential, commercial, or industrial schedule. "
        "Taxes, fuel and quarterly adjustments, duties, surcharges, meter or "
        "service charges, arrears, and other utility items are not embedded "
        "in these base rates."
    ),
)
ILLUSTRATIVE_TARIFF = PAKISTAN_CONSUMPTION_SLAB_TARIFF


__all__ = [
    "COMMERCIAL_TARIFFS",
    "ConsumptionSlab",
    "ILLUSTRATIVE_TARIFF",
    "INDUSTRIAL_TARIFFS",
    "LoadTariff",
    "PAKISTAN_CONSUMPTION_SLABS",
    "PAKISTAN_CONSUMPTION_SLAB_TARIFF",
    "PAKISTAN_CONSUMPTION_SLAB_VERSION",
    "RESIDENTIAL_FIXED_CHARGES_PKR_MONTH",
    "TariffAssumption",
    "commercial_tariff",
    "consumption_slab",
    "industrial_tariff",
    "residential_energy_charge",
    "supplied_schedule_energy_charge",
    "supplied_schedule_fixed_charge",
    "tariff_customer_class",
    "tariff_disclosure",
    "uses_pakistan_consumption_slabs",
]
