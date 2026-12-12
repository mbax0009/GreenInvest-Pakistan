"""Offline, source-attributed equipment prices; no network calls in calculations."""

from __future__ import annotations

import math
import re
from datetime import date
from functools import lru_cache
from statistics import mean
from typing import Any
from urllib.parse import urlsplit

from greeninvest.core.equipment_catalogue import (
    KINDS,
    SNAPSHOT_PATH,
    TIERS,
    market_catalogue,
)
from greeninvest.core.inverter_catalogue import inverter_for_config
from greeninvest.core.models import PlanConfig
from greeninvest.services.cost_catalogue_service import PriceEvidence

__all__ = [
    "SNAPSHOT_PATH",
    "market_catalogue",
    "market_price",
    "validate_market_selection",
]


def validate_market_selection(config: PlanConfig) -> None:
    if config.equipment_pricing_mode not in {
        "catalogue",
        "average",
        "tier",
        "components",
    }:
        raise ValueError("Choose a valid equipment pricing mode.")
    if config.equipment_pricing_mode == "catalogue":
        return
    data = market_catalogue()
    if config.market_snapshot_id and config.market_snapshot_id != data["snapshot_id"]:
        raise ValueError(
            "This plan uses an older market snapshot. Refresh the equipment prices before recalculating; your saved result is unchanged."
        )
    if (
        not 1 <= config.equipment_price_tier <= 5
        or int(config.equipment_price_tier) != config.equipment_price_tier
    ):
        raise ValueError("Equipment price tier must be a whole number from 1 to 5.")
    for kind in KINDS:
        manual = getattr(config, f"manual_{kind}_rate")
        if not math.isfinite(manual) or manual < 0:
            raise ValueError("Equipment prices must be finite, non-negative numbers.")
        selected = getattr(config, f"market_{kind}_id")
        if config.equipment_pricing_mode == "components" and selected:
            product = next((p for p in data["products"] if p["id"] == selected), None)
            if not product or product["kind"] != kind or not product["eligible"]:
                raise ValueError(
                    f"Choose a compatible {kind.replace('_', ' ')} from the price catalogue."
                )
            if kind in {"pv_inverter", "hybrid"} and manual <= 0:
                inverter_for_config(config, kind, float(product["capacity"]))


@lru_cache(maxsize=64)
def _pool(snapshot: str, kind: str, capacity_band: float) -> tuple[dict[str, Any], ...]:
    rows = [
        p for p in market_catalogue()["products"] if p["kind"] == kind and p["eligible"]
    ]
    # Average comparable ratings, not a 1 kW household inverter with a 136 kW unit.
    if kind != "panel":
        nearest = min(rows, key=lambda p: abs(math.log(p["capacity"] / capacity_band)))[
            "capacity"
        ]
        rows = [p for p in rows if nearest * 0.75 <= p["capacity"] <= nearest * 1.5]
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        model = re.sub(r"[^a-z0-9]", "", row["name"].lower())
        grouped.setdefault(
            (urlsplit(row["source_url"]).hostname or "", model), []
        ).append(row)
    # Repeated listings of the same model do not get extra weight.
    return tuple(
        {
            **items[0],
            "rate": mean(p["rate"] for p in items),
            "listing_ids": tuple(p["id"] for p in items),
        }
        for items in grouped.values()
    )


@lru_cache(maxsize=128)
def _reference_rate(
    snapshot: str, kind: str, band: float, tier: int
) -> tuple[float, tuple[str, ...], str, str]:
    """Reuse only public catalogue aggregates, never a consumer's config or quote."""
    rows = _pool(snapshot, kind, band)
    if tier:
        ordered = sorted(rows, key=lambda p: p["rate"])
        index = round((tier - 1) / 4 * (len(ordered) - 1))
        row = ordered[index]
        rate, ids = row["rate"], row["listing_ids"]
        label = TIERS[tier - 1] + " price band"
    else:
        by_source: dict[str, list[float]] = {}
        for row in rows:
            by_source.setdefault(urlsplit(row["source_url"]).hostname or "", []).append(
                row["rate"]
            )
        rate = mean(mean(values) for values in by_source.values())
        ids = tuple(listing_id for p in rows for listing_id in p["listing_ids"])
        label = "Source-balanced average of comparable listed equipment"
    source = " ; ".join(
        sorted({f"https://{urlsplit(p['source_url']).hostname}/" for p in rows})
    )
    return rate, ids, source, label


def _listed_inverter_price(config: PlanConfig, kind: str, size: float) -> PriceEvidence:
    selection = inverter_for_config(config, kind, size)
    manual = getattr(config, f"manual_{kind}_rate")
    manual_price = config.equipment_pricing_mode == "components" and manual > 0
    total = (
        selection.capacity_kw * manual if manual_price else selection.total_price_pkr
    )
    method = (
        "USER_QUOTATION"
        if manual_price
        else "UNPRICED"
        if total is None
        else "EXTRAPOLATED_REFERENCE"
        if selection.extrapolated
        else "MARKET_RATE"
    )
    explanation = (
        f"Your entered inverter rate: {selection.capacity_kw:g} kW × PKR {manual:,.2f}/kW = PKR {total:,.0f}. "
        f"Hardware capacity reference: {selection.product_name}; your rate overrides the listing price."
        if manual_price
        else selection.explanation
    )
    return PriceEvidence(
        equipment_type="single_hybrid" if kind == "hybrid" else "pv_inverter",
        requested_size=selection.capacity_kw,
        size_unit="kW",
        total_price_pkr=total,
        pricing_method=method,
        record_ids=(selection.reference_product_id,)
        if selection.reference_product_id
        else (),
        source="Consumer-entered component price"
        if manual_price
        else selection.source_url or "No compatible market reference",
        effective_date=date.fromisoformat(market_catalogue()["observed_at"][:10]),
        confidence="Low" if selection.extrapolated else "Medium",
        is_user_quotation=manual_price,
        screening_low_pkr=total,
        screening_high_pkr=total,
        explanation=explanation
        + " Listed prices exclude unlisted tax, delivery and installation. Product compatibility and stock must be confirmed.",
        source_description=f"Market snapshot {selection.snapshot_id}; {selection.method}",
        extrapolated=selection.extrapolated,
    )


def market_price(config: PlanConfig, kind: str, size: float) -> PriceEvidence | None:
    if config.equipment_pricing_mode == "catalogue" or size <= 0:
        return None
    if kind in {"pv_inverter", "hybrid"}:
        return _listed_inverter_price(config, kind, size)
    data = market_catalogue()
    selected_id = getattr(config, f"market_{kind}_id")
    manual = getattr(config, f"manual_{kind}_rate")
    method = "MARKET_RATE"
    ids: tuple[str, ...]
    if config.equipment_pricing_mode == "components" and manual > 0:
        rate, total = manual, size * manual
        ids = ()
        description = f"Your entered {kind.replace('_', ' ')} price: PKR {rate:,.2f} per unit of capacity."
        source = "Consumer-entered component price"
        method = "USER_QUOTATION"
    elif config.equipment_pricing_mode == "components" and selected_id:
        product = next(p for p in data["products"] if p["id"] == selected_id)
        if product["kind"] != kind or not product["eligible"]:
            raise ValueError(
                "Selected equipment is incompatible with this calculation."
            )
        rate = product["rate"]
        units = math.ceil(size / product["capacity"] - 1e-9) if kind != "panel" else 0
        total = units * product["price_pkr"] if kind != "panel" else size * rate
        ids = (selected_id,)
        source = product["source_url"]
        description = (
            f"{product['name']}: {units} whole unit(s) priced at PKR {product['price_pkr']:,.0f} each. "
            "Modular capacity is a cost allowance, not a verified parallel-wiring design."
            if kind != "panel"
            else f"{product['name']}: PKR {rate:,.2f}/W × {size:,.0f} W. Panel capacity is theoretical, before module rounding."
        )
    else:
        rate, ids, source, label = _reference_rate(
            data["snapshot_id"],
            kind,
            0.0 if kind == "panel" else max(0.1, round(size, 1)),
            config.equipment_price_tier
            if config.equipment_pricing_mode == "tier"
            else 0,
        )
        total = size * rate
        description = f"{label}: {size:,.2f} × PKR {rate:,.2f} per unit of capacity. Price bands are not quality or warranty ratings. No additional bulk discount is assumed."
    equipment_type = {
        "panel": "solar_panel",
        "hybrid": "single_hybrid",
        "battery": "battery",
        "pv_inverter": "pv_inverter",
    }[kind]
    return PriceEvidence(
        equipment_type=equipment_type,
        requested_size=size,
        size_unit="W" if kind == "panel" else "kWh" if kind == "battery" else "kW",
        total_price_pkr=total,
        pricing_method=method,
        record_ids=ids,
        source=source,
        effective_date=date.fromisoformat(data["observed_at"][:10]),
        confidence="Medium",
        is_user_quotation=method == "USER_QUOTATION",
        screening_low_pkr=total,
        screening_high_pkr=total,
        explanation=description
        + " Listed equipment prices exclude any unlisted tax, delivery, installation and compatibility work; installation is budgeted separately.",
        source_description=f"Market snapshot {data['snapshot_id']}; observed {data['observed_at']}",
    )
