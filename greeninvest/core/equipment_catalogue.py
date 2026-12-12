"""Shared offline equipment snapshot; no calculation-time network access."""

from __future__ import annotations

import hashlib
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SNAPSHOT_PATH = Path(__file__).resolve().parents[2] / "data" / "market_prices.json"
KINDS = ("panel", "pv_inverter", "hybrid", "battery")
TIERS = ("Economy", "Value", "Balanced", "Higher spend", "Premium spend")


def inverter_output_kw(name: str) -> float | None:
    """Read explicit real-power output; kVA and PV-input/model numbers are not kW."""
    matches = list(
        re.finditer(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kw|w(?:att)?s?)\b", name, re.I)
    )
    for match in sorted(matches, key=lambda m: m[2].lower() != "kw"):
        prefix = name[max(0, match.start() - 24) : match.start()]
        suffix = name[match.end() : match.end() + 12]
        if re.search(
            r"(?:pv|pv input|solar input)\s*[:=-]?\s*$", prefix, re.I
        ) or re.match(r"\s*(?:pv input|pv capacity)", suffix, re.I):
            continue
        value = float(match[1])
        if value > 0:
            return value if match[2].lower() == "kw" else value / 1000
    return None


def normalise_inverter_listing(product: dict[str, Any]) -> None:
    if product["kind"] not in {"pv_inverter", "hybrid"} or not product["eligible"]:
        return
    name = product["name"]
    reason = ""
    if re.search(
        r"off[ -]?grid|simulated sine|modified sine|square wave|charge controller",
        name,
        re.I,
    ):
        reason = "Not a supported grid-connected inverter/output type."
    elif (
        product["kind"] == "hybrid"
        and re.search(r"on[ -]?grid", name, re.I)
        and not re.search(r"hybrid", name, re.I)
    ):
        reason = "Listing names an on-grid inverter; battery conversion capability is unconfirmed."
    elif product["kind"] == "pv_inverter" and re.search(r"hybrid", name, re.I):
        reason = "Inverter class conflicts with its product name."
    output = inverter_output_kw(name)
    if output is None:
        reason = (
            reason
            or "Real output power is unconfirmed; kVA, PV-input and model numbers cannot establish rated AC kW."
        )
    if reason:
        product["eligible"] = False
        product["exclusion_reason"] = reason
    elif output is not None:
        product["capacity"] = output
        product["rate"] = round(product["price_pkr"] / output, 6)
        product["capacity_basis"] = (
            "Explicit kW/W output in the product name; verify its datasheet."
        )


@lru_cache(maxsize=1)
def market_catalogue() -> dict[str, Any]:
    raw = SNAPSHOT_PATH.read_bytes()
    data = json.loads(raw)
    if data.get("schema") != 1 or not isinstance(data.get("products"), list):
        raise ValueError("Equipment price snapshot has an unsupported schema.")
    seen = set()
    for product in data["products"]:
        if product["id"] in seen or product["kind"] not in KINDS:
            raise ValueError(
                "Equipment price snapshot has duplicate or invalid listings."
            )
        seen.add(product["id"])
        normalise_inverter_listing(product)

        source = urlsplit(product["source_url"])
        if source.scheme != "https" or source.hostname not in {
            "solarpanelprices.pk",
            "www.solarprice.pk",
        }:
            raise ValueError("Equipment listing has an unexpected source URL.")
        if product["eligible"] and (
            not product["rate"]
            or not math.isfinite(product["rate"])
            or product["rate"] <= 0
            or not product["price_pkr"]
            or product["price_pkr"] <= 0
        ):
            raise ValueError("Eligible equipment must have a finite positive price.")
        if (
            product["eligible"]
            and product["kind"] != "panel"
            and (
                not product["capacity"]
                or not math.isfinite(product["capacity"])
                or product["capacity"] <= 0
            )
        ):
            raise ValueError("Eligible equipment must state its rated capacity.")
    for kind in KINDS:
        if not any(p["kind"] == kind and p["eligible"] for p in data["products"]):
            raise ValueError(
                "Equipment price snapshot is missing a component category."
            )
    data["snapshot_id"] = hashlib.sha256(raw).hexdigest()
    data["tiers"] = [{"value": n, "label": label} for n, label in enumerate(TIERS, 1)]
    return data
