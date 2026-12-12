from __future__ import annotations

from dataclasses import dataclass
from math import inf


@dataclass(frozen=True)
class ConsumptionSlab:
    """One progressive residential energy band.

    ``fixed_grid_charge_pkr`` is retained for compatibility with older public
    payloads. The live fixed charge is selected from the consumer's connection
    phase, not from the energy band.
    """

    upper_bound_kwh: float
    base_rate_pkr_kwh: float
    fixed_grid_charge_pkr: float = 75.0
    label: str = ""


@dataclass(frozen=True)
class LoadTariff:
    label: str
    upper_load_kw: float
    regular_rate_pkr_kwh: float | None
    peak_rate_pkr_kwh: float | None
    offpeak_rate_pkr_kwh: float | None
    fixed_charge_pkr_kw_month: float


@dataclass(frozen=True)
class TariffAssumption:
    import_tariff_pkr_kwh: float
    export_rate_pkr_kwh: float
    customer_category: str
    effective_date: str
    source_name: str
    source_url: str | None
    tax_treatment: str
    fixed_charge_treatment: str
    export_rule: str
    last_updated: str
    version: str
    official: bool
    utility_area: str = "LESCO service area"
    confidence_level: str = "Reference"
    settlement_treatment: str = "Energy charges only"
    monthly_credit_cap_pkr: float = 0.0
    carry_forward: bool = False


PAKISTAN_CONSUMPTION_SLAB_VERSION = "tariff-lesco-2026-reference-v3"
_LEGACY_SUPPLIED_VERSIONS = {
    "tariff-lesco-user-supplied-2026-v2",
    "tariff-pakistan-consumption-slabs-user-supplied-v1",
}

# The supplied table presents cumulative examples for each band. GreenInvest
# therefore treats these as progressive blocks: only the units inside a band
# use that band's rate.
PAKISTAN_CONSUMPTION_SLABS: tuple[ConsumptionSlab, ...] = (
    ConsumptionSlab(50.0, 3.95, label="0–50 units (Lifeline)"),
    ConsumptionSlab(100.0, 7.74, label="51–100 units (Lifeline)"),
    ConsumptionSlab(200.0, 9.82, label="101–200 units (Protected)"),
    ConsumptionSlab(300.0, 14.37, label="201–300 units (Unprotected)"),
    ConsumptionSlab(400.0, 16.29, label="301–400 units (Unprotected)"),
    ConsumptionSlab(500.0, 20.88, label="401–500 units (Unprotected)"),
    ConsumptionSlab(600.0, 25.43, label="501–600 units (Unprotected)"),
    ConsumptionSlab(700.0, 38.41, label="601–700 units (Unprotected)"),
    ConsumptionSlab(inf, 47.69, label="Above 700 units (Unprotected)"),
)

RESIDENTIAL_FIXED_CHARGES_PKR_MONTH = {
    "Single-phase": 75.0,
    "Three-phase": 150.0,
}

COMMERCIAL_TARIFFS: tuple[LoadTariff, ...] = (
    LoadTariff("Small commercial (≤2 kW)", 2.0, 27.50, None, None, 300.0),
    LoadTariff("Medium commercial (2–10 kW)", 10.0, None, 31.25, 25.75, 360.0),
    LoadTariff("Large commercial (>10 kW)", inf, None, 33.25, 24.50, 380.0),
)

INDUSTRIAL_TARIFFS: tuple[LoadTariff, ...] = (
    LoadTariff("Small industrial (≤50 kW)", 50.0, 34.33, 37.89, 32.33, 500.0),
    LoadTariff("Large industrial (>50 kW)", inf, 33.83, 37.83, 32.12, 600.0),
)


PAKISTAN_CONSUMPTION_SLAB_TARIFF = TariffAssumption(
    # A single scalar is needed only as the lifecycle escalation anchor. The
    # first-year engine always reads the category schedule below.
    import_tariff_pkr_kwh=47.69,
    export_rate_pkr_kwh=11.0,
    customer_category="Residential, commercial and industrial screening",
    effective_date="2026 reference schedule",
    source_name="GreenInvest 2026 LESCO reference schedule",
    source_url=None,
    tax_treatment=(
        "The displayed rates are base energy charges. Taxes, fuel and quarterly "
        "adjustments, duties, surcharges, meter or service charges, arrears, "
        "and other utility items are not embedded unless entered separately."
    ),
    fixed_charge_treatment=(
        "Residential fixed charge is PKR 75/month for single-phase or PKR "
        "150/month for three-phase. Commercial and industrial fixed charges "
        "are multiplied by the entered connected load in kW."
    ),
    export_rule="Illustrative export credit; confirm the applicable export agreement",
    last_updated="2026-08-25",
    version=PAKISTAN_CONSUMPTION_SLAB_VERSION,
    official=False,
)
ILLUSTRATIVE_TARIFF = PAKISTAN_CONSUMPTION_SLAB_TARIFF


def tariff_customer_class(customer_type: object) -> str:
    value = str(getattr(customer_type, "value", customer_type)).strip().casefold()
    if value in {"commercial", "school", "office", "shop", "clinic"}:
        return "Commercial"
    if value in {"industrial", "small industry"}:
        return "Industrial"
    return "Residential"


def consumption_slab(kwh: float) -> ConsumptionSlab:
    """Return the residential band containing the final non-negative unit."""

    units = max(0.0, float(kwh))
    for slab in PAKISTAN_CONSUMPTION_SLABS:
        if units <= slab.upper_bound_kwh:
            return slab
    return PAKISTAN_CONSUMPTION_SLABS[-1]


def residential_energy_charge(kwh: float, *, multiplier: float = 1.0) -> float:
    """Calculate progressive residential energy charges from the supplied bands."""

    remaining = max(0.0, float(kwh))
    previous_limit = 0.0
    total = 0.0
    for slab in PAKISTAN_CONSUMPTION_SLABS:
        band_width = slab.upper_bound_kwh - previous_limit
        band_units = min(remaining, band_width)
        total += band_units * slab.base_rate_pkr_kwh * max(0.0, multiplier)
        remaining -= band_units
        previous_limit = slab.upper_bound_kwh
        if remaining <= 0:
            break
    return total


def _load_tariff(
    schedule: tuple[LoadTariff, ...], connected_load_kw: float
) -> LoadTariff:
    load = max(0.0, float(connected_load_kw))
    for row in schedule:
        if load <= row.upper_load_kw:
            return row
    return schedule[-1]


def commercial_tariff(connected_load_kw: float) -> LoadTariff:
    return _load_tariff(COMMERCIAL_TARIFFS, connected_load_kw)


def industrial_tariff(connected_load_kw: float) -> LoadTariff:
    return _load_tariff(INDUSTRIAL_TARIFFS, connected_load_kw)


def supplied_schedule_energy_charge(
    kwh: float,
    *,
    customer_type: object,
    connected_load_kw: float,
    peak_share: float,
    industrial_time_of_use: bool,
    multiplier: float = 1.0,
) -> float:
    category = tariff_customer_class(customer_type)
    energy = max(0.0, float(kwh))
    rate_multiplier = max(0.0, multiplier)
    share = min(1.0, max(0.0, float(peak_share)))
    if category == "Residential":
        return residential_energy_charge(energy, multiplier=rate_multiplier)
    row = (
        commercial_tariff(connected_load_kw)
        if category == "Commercial"
        else industrial_tariff(connected_load_kw)
    )
    use_tou = category == "Commercial" or industrial_time_of_use
    if (
        use_tou
        and row.peak_rate_pkr_kwh is not None
        and row.offpeak_rate_pkr_kwh is not None
    ):
        rate = share * row.peak_rate_pkr_kwh + (1 - share) * row.offpeak_rate_pkr_kwh
    elif row.regular_rate_pkr_kwh is not None:
        rate = row.regular_rate_pkr_kwh
    else:
        # Commercial medium/large rows supplied no non-TOU rate; their TOU
        # rates remain authoritative even if a malformed caller omits a share.
        rate = (row.peak_rate_pkr_kwh or 0.0) * share + (
            row.offpeak_rate_pkr_kwh or 0.0
        ) * (1 - share)
    return energy * rate * rate_multiplier


def supplied_schedule_fixed_charge(
    *,
    customer_type: object,
    connected_load_kw: float,
    residential_phase: str,
) -> float:
    category = tariff_customer_class(customer_type)
    if category == "Residential":
        return RESIDENTIAL_FIXED_CHARGES_PKR_MONTH.get(residential_phase, 75.0)
    row = (
        commercial_tariff(connected_load_kw)
        if category == "Commercial"
        else industrial_tariff(connected_load_kw)
    )
    return max(0.0, float(connected_load_kw)) * row.fixed_charge_pkr_kw_month


def uses_pakistan_consumption_slabs(
    tariff_version: str,
    *,
    manual_override: bool,
) -> bool:
    return (
        tariff_version
        in {PAKISTAN_CONSUMPTION_SLAB_VERSION, *_LEGACY_SUPPLIED_VERSIONS}
        and not manual_override
    )


def tariff_disclosure(
    manual_override: bool, customer_type: object = "Household"
) -> str:
    if manual_override:
        return (
            "This plan uses your manual flat import rate and fixed grid charge. "
            "Confirm them against the latest electricity bill and utility documents."
        )
    category = tariff_customer_class(customer_type).lower()
    return (
        f"This plan uses the GreenInvest 2026 LESCO {category} reference schedule. "
        "Residential energy is calculated progressively by band; commercial and "
        "industrial categories are selected from connected load and use the "
        "listed flat or time-of-use rates. Actual bills may also include taxes, "
        "fuel and quarterly adjustments, duties, surcharges, meter or service "
        "charges, arrears, and other utility items. These extras are excluded "
        "unless you enter them separately. Confirm the applicable category and "
        "rates against a recent electricity bill before purchase."
    )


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
