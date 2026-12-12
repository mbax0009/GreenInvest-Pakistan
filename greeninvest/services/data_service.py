from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import TypedDict

import pandas as pd

from greeninvest.config.model_version import SOLAR_RESOURCE_DATA_VERSION
from greeninvest.services.cost_catalogue_service import (
    CostCatalogue,
    find_price,
    load_cost_catalogue,
)

MONTHLY_PV_COLUMNS = tuple(
    f"pvout_{month}_kwh_per_kw"
    for month in (
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
    )
)
REQUIRED_CITY_COLUMNS = {
    "city",
    "province",
    "pvout_kwh_per_kw_year",
    "source",
    "confidence",
    "method_note",
    "monthly_profile_source",
    "monthly_profile_effective_date",
    "monthly_profile_confidence",
    *MONTHLY_PV_COLUMNS,
}


class CityDetails(TypedDict):
    city: str
    province: str
    pvout_kwh_per_kw_year: float
    source: str
    confidence: str
    method_note: str
    solar_resource_data_version: str
    monthly_pv_values_kwh_per_kw: tuple[float, ...]
    monthly_pv_shares: tuple[float, ...]
    monthly_profile_source: str
    monthly_profile_effective_date: str
    monthly_profile_confidence: str
    city_data_file_sha256: str


def load_city_data(path: Path) -> pd.DataFrame:
    file_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    frame = pd.read_csv(path)
    missing = REQUIRED_CITY_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError(f"City data schema error; missing: {sorted(missing)}")
    frame["pvout_kwh_per_kw_year"] = pd.to_numeric(
        frame["pvout_kwh_per_kw_year"], errors="raise"
    )
    for column in MONTHLY_PV_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        if any(not math.isfinite(float(value)) for value in frame[column]):
            raise ValueError(f"City data schema error; {column} must be finite.")
        if (frame[column] < 0).any():
            raise ValueError(
                f"City data schema error; {column} cannot contain negative values."
            )
    if frame["city"].duplicated().any():
        raise ValueError("City data schema error; city names must be unique.")
    if frame["city"].astype(str).str.strip().eq("").any():
        raise ValueError("City data schema error; city identity cannot be blank.")
    monthly_totals = frame.loc[:, list(MONTHLY_PV_COLUMNS)].sum(axis=1)
    annual_error = (monthly_totals - frame["pvout_kwh_per_kw_year"]).abs()
    if (annual_error > 0.01).any():
        cities = frame.loc[annual_error > 0.01, "city"].astype(str).tolist()
        raise ValueError(
            "City data schema error; monthly PV values do not reconcile to annual "
            f"PVOUT for: {', '.join(cities[:5])}."
        )
    for column in ("monthly_profile_source", "monthly_profile_effective_date"):
        if frame[column].astype(str).str.strip().eq("").any():
            raise ValueError(f"City data schema error; {column} cannot be blank.")
    frame["solar_resource_data_version"] = SOLAR_RESOURCE_DATA_VERSION
    frame.attrs["file_sha256"] = file_sha256
    return frame


def load_cost_data(path: Path) -> CostCatalogue:
    """Compatibility name for the one authoritative cost-catalogue parser."""
    return load_cost_catalogue(path)


def city_details(city_data: pd.DataFrame, city: str) -> CityDetails:
    match = city_data[city_data["city"].astype(str) == city]
    if match.empty:
        raise ValueError(f"Unknown city: {city}")
    row = match.iloc[0]
    monthly_values = tuple(float(row[column]) for column in MONTHLY_PV_COLUMNS)
    monthly_total = sum(monthly_values)
    return {
        "city": str(row["city"]),
        "province": str(row["province"]),
        "pvout_kwh_per_kw_year": float(row["pvout_kwh_per_kw_year"]),
        "source": str(row["source"]),
        "confidence": str(row["confidence"]),
        "method_note": str(row["method_note"]),
        "solar_resource_data_version": str(row["solar_resource_data_version"]),
        "monthly_pv_values_kwh_per_kw": monthly_values,
        "monthly_pv_shares": tuple(value / monthly_total for value in monthly_values),
        "monthly_profile_source": str(row["monthly_profile_source"]),
        "monthly_profile_effective_date": str(row["monthly_profile_effective_date"]),
        "monthly_profile_confidence": str(row["monthly_profile_confidence"]),
        "city_data_file_sha256": str(city_data.attrs.get("file_sha256", "")),
    }


def default_cost_for_size(cost_data: CostCatalogue, size_kw: float) -> float:
    evidence = find_price(
        cost_data,
        equipment_type="solar_system",
        requested_size=float(size_kw),
        size_unit="kW",
        technology="standard" if size_kw <= 20 else "commercial",
    )
    if evidence.total_price_pkr is None:
        raise ValueError(
            "No active default price covers this solar size; nearest-size pricing "
            "and extrapolation are disabled."
        )
    return evidence.total_price_pkr
