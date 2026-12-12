from __future__ import annotations

import math


def format_pkr(value: float, *, signed: bool = False) -> str:
    if not math.isfinite(value):
        return "Not recovered"
    sign = "+" if signed and value > 0 else ""
    absolute = abs(value)
    prefix = "-" if value < 0 else sign
    if absolute >= 10_000_000:
        return f"{prefix}PKR {absolute / 10_000_000:.2f} crore"
    if absolute >= 100_000:
        decimals = 1 if absolute < 10_000_000 else 2
        return f"{prefix}PKR {absolute / 100_000:.{decimals}f} lakh"
    return f"{prefix}PKR {absolute:,.0f}"


def format_estimated_price(value: float, confidence: str) -> str:
    if confidence.lower() != "low" or not math.isfinite(value):
        return format_pkr(value)
    absolute = abs(value)
    rounding = (
        100_000
        if absolute >= 5_000_000
        else 50_000
        if absolute >= 1_000_000
        else 10_000
    )
    low = round(value * 0.9 / rounding) * rounding
    high = round(value * 1.1 / rounding) * rounding
    return f"estimated {format_pkr(low)}–{format_pkr(high)}"


def format_years(value: float) -> str:
    return f"{value:.1f} years" if math.isfinite(value) else "No payback"


def format_percent(value: float, decimals: int = 1) -> str:
    return f"{value:.{decimals}f}%"


def format_energy(value: float) -> str:
    return f"{value:,.0f} kWh"
