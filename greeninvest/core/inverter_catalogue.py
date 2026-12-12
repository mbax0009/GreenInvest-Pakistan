"""Select real listed inverter hardware before estimating an unlisted capacity."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from statistics import mean
from typing import Any
from urllib.parse import urlsplit

from greeninvest.core.equipment_catalogue import market_catalogue
from greeninvest.core.models import CustomerType, PlanConfig

# A 5 kW converter is not a close match for a 1 kW array. Small absolute gaps
# are allowed; otherwise a single-unit listing may exceed the duty by at most 25%.
MAX_AUTOMATIC_EXCESS_FRACTION = 0.25


@dataclass(frozen=True, slots=True)
class InverterSelection:
    kind: str
    required_kw: float
    capacity_kw: float
    unit_capacity_kw: float | None
    units: int | None
    product_id: str | None
    product_name: str
    source_url: str | None
    unit_price_pkr: float | None
    total_price_pkr: float | None
    method: str
    extrapolated: bool
    reference_product_id: str | None
    reference_product_name: str | None
    reference_capacity_kw: float | None
    phase: str
    explanation: str
    snapshot_id: str


def listing_phase(name: str) -> str:
    if re.search(r"(?:three|3)[ -]*(?:phase|ph\b)", name, re.I):
        return "Three-phase"
    if re.search(r"(?:single|1)[ -]*(?:phase|ph\b)", name, re.I):
        return "Single-phase"
    return "Unspecified"


def _usable(row: dict[str, Any], kind: str) -> bool:
    return bool(
        row["kind"] == kind
        and row["eligible"]
        and row.get("unit") == "kW"
        and row.get("capacity")
        and row["capacity"] > 0
        and row.get("price_pkr")
        and row["price_pkr"] > 0
        and not re.search(
            r"off[ -]?grid|simulated sine|modified sine|square wave", row["name"], re.I
        )
    )


@lru_cache(maxsize=12)
def inverter_listings(kind: str, phase: str = "") -> tuple[dict[str, Any], ...]:
    if kind not in {"pv_inverter", "hybrid"}:
        raise ValueError("Choose PV or hybrid/storage inverter equipment.")
    unique: dict[tuple[str, str, float], dict[str, Any]] = {}
    for row in market_catalogue()["products"]:
        if not _usable(row, kind):
            continue
        stated_phase = listing_phase(row["name"])
        if phase and stated_phase not in {phase, "Unspecified"}:
            continue
        key = (
            urlsplit(row["source_url"]).hostname or "",
            re.sub(r"[^a-z0-9]", "", row["name"].lower()),
            float(row["capacity"]),
        )
        current = unique.get(key)
        if current is None or (row["price_pkr"], row["id"]) < (
            current["price_pkr"],
            current["id"],
        ):
            unique[key] = row
    return tuple(
        sorted(unique.values(), key=lambda r: (r["capacity"], r["price_pkr"], r["id"]))
    )


def listed_inverter_ratings(kind: str, phase: str = "") -> tuple[float, ...]:
    return tuple(sorted({float(r["capacity"]) for r in inverter_listings(kind, phase)}))


def connection_phase(config: PlanConfig) -> str:
    return (
        config.residential_connection_phase
        if config.customer_type == CustomerType.HOUSEHOLD
        else ""
    )


def _representative(
    rows: tuple[dict[str, Any], ...], mode: str, tier: int
) -> dict[str, Any]:
    ordered = sorted(rows, key=lambda r: (r["price_pkr"], r["id"]))
    if mode == "tier":
        return ordered[round((tier - 1) / 4 * (len(ordered) - 1))]
    by_source: dict[str, list[float]] = {}
    for row in rows:
        by_source.setdefault(urlsplit(row["source_url"]).hostname or "", []).append(
            row["price_pkr"]
        )
    target = mean(mean(values) for values in by_source.values())
    return min(
        ordered, key=lambda r: (abs(r["price_pkr"] - target), r["price_pkr"], r["id"])
    )


@lru_cache(maxsize=4096)
def select_inverter(
    required_kw: float,
    kind: str = "pv_inverter",
    phase: str = "",
    mode: str = "average",
    tier: int = 3,
    selected_id: str = "",
) -> InverterSelection:
    if not math.isfinite(required_kw) or required_kw < 0:
        raise ValueError("Inverter duty must be finite and non-negative.")
    snapshot = market_catalogue()["snapshot_id"]
    if required_kw == 0:
        return InverterSelection(
            kind,
            0,
            0,
            None,
            0,
            None,
            "No inverter required",
            None,
            None,
            0,
            "NOT_APPLICABLE",
            False,
            None,
            None,
            None,
            "Unspecified",
            "No converter is required for this duty.",
            snapshot,
        )
    rows = inverter_listings(kind, phase)
    chosen = None
    units = 1
    if selected_id:
        chosen = next((r for r in rows if r["id"] == selected_id), None)
        # Deduplication can hide another eligible URL for the same listed model.
        if chosen is None:
            raw = next(
                (r for r in market_catalogue()["products"] if r["id"] == selected_id),
                None,
            )
            if (
                raw
                and _usable(raw, kind)
                and (not phase or listing_phase(raw["name"]) in {phase, "Unspecified"})
            ):
                chosen = raw
        if chosen is None:
            raise ValueError(
                "The selected inverter is unavailable or incompatible with the equipment class/connection phase."
            )
        units = max(1, math.ceil(required_kw / chosen["capacity"] - 1e-9))
    elif rows:
        largest = max(r["capacity"] for r in rows)
        if required_kw > largest + 1e-9:
            # Whole listed units, using the smallest number of units that can
            # cover the duty. Parallel operation remains an engineering check.
            units = math.ceil(required_kw / largest - 1e-9)
            eligible = tuple(
                r for r in rows if r["capacity"] * units + 1e-9 >= required_kw
            )
        else:
            eligible = tuple(r for r in rows if r["capacity"] + 1e-9 >= required_kw)
        if eligible:
            capacity = min(r["capacity"] for r in eligible)
            if (
                capacity * units
                <= required_kw
                + max(0.5, required_kw * MAX_AUTOMATIC_EXCESS_FRACTION)
                + 1e-9
            ):
                chosen = _representative(
                    tuple(r for r in eligible if r["capacity"] == capacity), mode, tier
                )
    if chosen is not None:
        capacity = float(chosen["capacity"])
        total = units * float(chosen["price_pkr"])
        explanation = (
            f"{units} × {chosen['name']} ({capacity:g} kW each) = {capacity * units:g} kW AC; "
            f"PKR {chosen['price_pkr']:,.0f} per listed unit, PKR {total:,.0f} total. "
            "Selected from the dated price catalogue, not a synthetic capacity/rate."
        )
        if units > 1:
            explanation += " Multiple-unit capacity is a screening allowance; confirm phase balance, parallel/islanding controls and manufacturer support."
        return InverterSelection(
            kind,
            required_kw,
            capacity * units,
            capacity,
            units,
            chosen["id"],
            chosen["name"],
            chosen["source_url"],
            float(chosen["price_pkr"]),
            total,
            "LISTED_BANK" if units > 1 else "LISTED_MODEL",
            False,
            chosen["id"],
            chosen["name"],
            capacity,
            listing_phase(chosen["name"]),
            explanation,
            snapshot,
        )
    # Estimate only after exhausting reasonably close compatible listings. A
    # different-phase listing can inform a price estimate, never a hardware claim.
    reference_rows = rows or inverter_listings(kind)
    if reference_rows:
        nearest = min(
            reference_rows, key=lambda r: abs(math.log(r["capacity"] / required_kw))
        )["capacity"]
        reference = _representative(
            tuple(r for r in reference_rows if r["capacity"] == nearest), mode, tier
        )
        price = float(reference["price_pkr"]) * required_kw / float(nearest)
        reason = (
            f"No reasonably close compatible listed {kind.replace('_', ' ')} covers {required_kw:g} kW. "
            f"Extrapolated {required_kw:g} kW / {nearest:g} kW × PKR {reference['price_pkr']:,.0f} "
            f"from {reference['name']} = PKR {price:,.0f}. This is an unlisted capacity estimate, not that model's rating or a purchasable SKU."
        )
        return InverterSelection(
            kind,
            required_kw,
            required_kw,
            None,
            None,
            None,
            f"Estimated {required_kw:g} kW inverter",
            reference["source_url"],
            None,
            price,
            "EXTRAPOLATED_REFERENCE",
            True,
            reference["id"],
            reference["name"],
            float(nearest),
            phase or "Unspecified",
            reason,
            snapshot,
        )
    return InverterSelection(
        kind,
        required_kw,
        required_kw,
        None,
        None,
        None,
        f"Unpriced {required_kw:g} kW inverter",
        None,
        None,
        None,
        "UNPRICED",
        True,
        None,
        None,
        None,
        phase or "Unspecified",
        "No compatible price reference exists; obtain an engineered supplier quotation.",
        snapshot,
    )


def inverter_for_config(
    config: PlanConfig, kind: str, required_kw: float
) -> InverterSelection:
    manual = getattr(config, f"manual_{kind}_rate")
    pinned = (
        getattr(config, f"market_{kind}_id")
        if config.equipment_pricing_mode == "components" and manual <= 0
        else ""
    )
    return select_inverter(
        float(required_kw),
        kind,
        connection_phase(config),
        config.equipment_pricing_mode,
        int(config.equipment_price_tier),
        pinned,
    )
