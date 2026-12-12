from __future__ import annotations

import csv
import hashlib
import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from threading import RLock
from typing import Final

import pandas as pd

COST_CATALOGUE_SCHEMA_VERSION: Final = "greeninvest-cost-catalogue-v2"
COST_CATALOGUE_COLUMNS: Final = (
    "record_id",
    "equipment_type",
    "pricing_mode",
    "technology",
    "size_exact",
    "size_min",
    "size_max",
    "size_unit",
    "fixed_cost_pkr",
    "cost_per_unit_pkr",
    "total_cost_pkr",
    "architecture_premium_pkr",
    "effective_date",
    "source",
    "confidence",
    "active",
    "region",
    "notes",
    "included_components",
    "source_description",
    "editable",
)
EQUIPMENT_TYPES: Final = frozenset(
    {
        "solar_system",
        "solar_panel",
        "balance_of_system",
        "battery",
        "pv_inverter",
        "battery_inverter",
        "single_hybrid",
        "ac_coupled",
        "modular_hybrid",
    }
)
PRICING_MODES: Final = frozenset({"exact", "range"})
SIZE_UNITS: Final = frozenset({"kW", "kWh", "W"})
CONFIDENCE_VALUES: Final = frozenset({"High", "Medium", "Low"})
ACTIVE_VALUES: Final = frozenset({"Yes", "No"})
INCLUDED_COMPONENT_VALUES: Final = frozenset(
    {
        "pv_inverter",
        "installation",
        "mounting",
        "balance_of_system",
        "architecture_premium",
    }
)
ARCHITECTURE_TYPES: Final = frozenset({"single_hybrid", "ac_coupled", "modular_hybrid"})
SUPPORTED_TECHNOLOGIES: Final = {
    "solar_system": frozenset({"standard", "commercial"}),
    "solar_panel": frozenset({"standard"}),
    "balance_of_system": frozenset({"standard"}),
    "battery": frozenset({"lifepo4"}),
    "pv_inverter": frozenset({"standard"}),
    "battery_inverter": frozenset({"standard"}),
    "single_hybrid": frozenset({"standard"}),
    "ac_coupled": frozenset({"standard"}),
    "modular_hybrid": frozenset({"standard"}),
}
DEFAULT_STALE_AFTER_DAYS: Final = 90


@dataclass(frozen=True)
class CostCatalogueMetadata:
    schema_version: str
    source_path: str
    file_sha256: str
    active_records_sha256: str
    file_modified_ns: int
    file_size_bytes: int
    loaded_at: datetime
    latest_effective_date: date | None
    active_record_count: int
    stale_record_count: int
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class CostRecord:
    record_id: str
    equipment_type: str
    pricing_mode: str
    technology: str
    size_exact: float | None
    size_min: float | None
    size_max: float | None
    size_unit: str
    fixed_cost_pkr: float
    cost_per_unit_pkr: float
    total_cost_pkr: float | None
    architecture_premium_pkr: float
    effective_date: date
    source: str
    confidence: str
    active: bool
    region: str
    notes: str
    included_components: tuple[str, ...]
    source_description: str = ""
    editable: bool = True


@dataclass(frozen=True)
class CostCatalogue:
    metadata: CostCatalogueMetadata
    records: tuple[CostRecord, ...]

    @property
    def active_records(self) -> tuple[CostRecord, ...]:
        return tuple(record for record in self.records if record.active)


@dataclass(frozen=True)
class PriceEvidence:
    equipment_type: str
    requested_size: float
    size_unit: str
    total_price_pkr: float | None
    pricing_method: str
    record_ids: tuple[str, ...]
    source: str
    effective_date: date | None
    confidence: str
    is_user_quotation: bool
    screening_low_pkr: float | None
    screening_high_pkr: float | None
    explanation: str
    included_components: tuple[str, ...] = ()
    source_description: str = ""
    editable: bool = True
    extrapolated: bool = False

    @property
    def priced(self) -> bool:
        return self.total_price_pkr is not None


@dataclass(frozen=True)
class CatalogueRefresh:
    catalogue: CostCatalogue | None
    refreshed: bool
    retained_last_valid: bool
    errors: tuple[str, ...]
    observed_file_sha256: str | None


class CatalogueValidationError(ValueError):
    def __init__(self, errors: Iterable[str]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(self.errors))


def _trim(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _optional_number(
    value: object,
    *,
    record_id: str,
    field_name: str,
    errors: list[str],
) -> float | None:
    text = _trim(value)
    if not text:
        return None
    try:
        number = float(text)
    except (TypeError, ValueError):
        errors.append(f"{record_id}: {field_name} must be numeric.")
        return None
    if not math.isfinite(number):
        errors.append(f"{record_id}: {field_name} must be finite.")
        return None
    return number


def _required_price(
    value: object,
    *,
    record_id: str,
    field_name: str,
    errors: list[str],
) -> float:
    number = _optional_number(
        value,
        record_id=record_id,
        field_name=field_name,
        errors=errors,
    )
    if number is None:
        errors.append(f"{record_id}: {field_name} is required.")
        return 0.0
    if number < 0:
        errors.append(f"{record_id}: {field_name} cannot be negative.")
    return number


def _normalise_region(value: object) -> str:
    text = " ".join(_trim(value).split())
    return text or "Pakistan"


def _normalise_technology(value: object) -> str:
    return " ".join(_trim(value).split())


def _read_header(path: Path) -> tuple[str, ...]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            header = next(csv.reader(handle), None)
    except OSError as exc:
        raise CatalogueValidationError(
            (f"Default pricing file could not be read: {exc}",)
        ) from exc
    if header is None:
        raise CatalogueValidationError(("Default pricing file is empty.",))
    stripped = tuple(item.strip() for item in header)
    duplicates = sorted({item for item in stripped if stripped.count(item) > 1})
    if duplicates:
        raise CatalogueValidationError(
            (f"Duplicate CSV columns are not allowed: {duplicates}.",)
        )
    optional_columns = {"included_components", "source_description", "editable"}
    missing = [
        column
        for column in COST_CATALOGUE_COLUMNS
        if column not in optional_columns and column not in stripped
    ]
    if missing:
        raise CatalogueValidationError(
            (f"Default pricing schema is missing columns: {missing}.",)
        )
    return stripped


def _record_key(record: CostRecord) -> tuple[str, str, str, str]:
    return (
        record.equipment_type,
        record.technology.casefold(),
        record.region.casefold(),
        record.size_unit,
    )


def _validate_record_relationships(
    records: list[CostRecord],
    errors: list[str],
) -> None:
    active = [record for record in records if record.active]
    exact_keys: dict[tuple[tuple[str, str, str, str], float], str] = {}
    range_groups: dict[tuple[str, str, str, str], list[CostRecord]] = {}
    for record in active:
        key = _record_key(record)
        if record.pricing_mode == "exact":
            assert record.size_exact is not None
            exact_key = (key, record.size_exact)
            if exact_key in exact_keys:
                errors.append(
                    f"{record.record_id}: duplicate active exact size with "
                    f"{exact_keys[exact_key]}."
                )
            else:
                exact_keys[exact_key] = record.record_id
        else:
            range_groups.setdefault(key, []).append(record)
    for rows in range_groups.values():
        ordered = sorted(rows, key=lambda item: float(item.size_min or 0.0))
        for previous, current in zip(ordered, ordered[1:], strict=False):
            assert previous.size_max is not None
            assert current.size_min is not None
            if current.size_min <= previous.size_max:
                errors.append(
                    f"{current.record_id}: active range overlaps {previous.record_id}."
                )


def _canonical_active_records(records: Iterable[CostRecord]) -> bytes:
    payload = []
    for record in sorted(records, key=lambda item: item.record_id):
        if not record.active:
            continue
        payload.append(
            {
                "record_id": record.record_id,
                "equipment_type": record.equipment_type,
                "pricing_mode": record.pricing_mode,
                "technology": record.technology,
                "size_exact": record.size_exact,
                "size_min": record.size_min,
                "size_max": record.size_max,
                "size_unit": record.size_unit,
                "fixed_cost_pkr": record.fixed_cost_pkr,
                "cost_per_unit_pkr": record.cost_per_unit_pkr,
                "total_cost_pkr": record.total_cost_pkr,
                "architecture_premium_pkr": record.architecture_premium_pkr,
                "effective_date": record.effective_date.isoformat(),
                "source": record.source,
                "confidence": record.confidence,
                "region": record.region,
                "notes": record.notes,
                "included_components": record.included_components,
                "source_description": record.source_description,
                "editable": record.editable,
            }
        )
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def load_cost_catalogue(
    path: Path,
    *,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
    today: date | None = None,
) -> CostCatalogue:
    """Parse and atomically validate the complete editable pricing catalogue."""
    source_path = Path(path).resolve()
    if not source_path.exists():
        raise CatalogueValidationError(
            (f"Default pricing file was not found: {source_path}",)
        )
    if not source_path.is_file():
        raise CatalogueValidationError(
            (f"Default pricing path is not a file: {source_path}",)
        )
    header = _read_header(source_path)
    try:
        raw_bytes = source_path.read_bytes()
        frame = pd.read_csv(
            source_path,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8-sig",
        )
        file_stat = source_path.stat()
    except (OSError, pd.errors.ParserError, UnicodeError) as exc:
        raise CatalogueValidationError(
            (f"Default pricing file could not be parsed: {exc}",)
        ) from exc

    errors: list[str] = []
    unexpected = [column for column in header if column not in COST_CATALOGUE_COLUMNS]
    if unexpected:
        errors.append(f"Unexpected CSV columns are not supported: {unexpected}.")
    records: list[CostRecord] = []
    seen_ids: set[str] = set()
    for index, row in frame.iterrows():
        row_number = index + 2
        record_id = _trim(row.get("record_id")) or f"row {row_number}"
        if record_id == f"row {row_number}":
            errors.append(f"Row {row_number}: record_id is required.")
        elif record_id in seen_ids:
            errors.append(f"{record_id}: record_id is duplicated.")
        seen_ids.add(record_id)

        equipment_type = _trim(row.get("equipment_type")).casefold()
        pricing_mode = _trim(row.get("pricing_mode")).casefold()
        technology = _normalise_technology(row.get("technology"))
        size_unit = _trim(row.get("size_unit"))
        confidence = _trim(row.get("confidence")).title()
        active_text = _trim(row.get("active")).title()
        region = _normalise_region(row.get("region"))
        source = _trim(row.get("source"))
        source_description = _trim(row.get("source_description")) or source
        notes = _trim(row.get("notes"))
        editable_text = _trim(row.get("editable")).title() or "Yes"
        if editable_text not in ACTIVE_VALUES:
            errors.append(f"{record_id}: editable must be Yes or No.")
        editable = editable_text == "Yes"
        included_components = tuple(
            dict.fromkeys(
                item.strip().casefold().replace("-", "_").replace(" ", "_")
                for item in _trim(row.get("included_components")).split(";")
                if item.strip()
            )
        )
        unknown_included_components = sorted(
            set(included_components) - INCLUDED_COMPONENT_VALUES
        )
        if unknown_included_components:
            errors.append(
                f"{record_id}: unsupported included_components values "
                f"{unknown_included_components}."
            )

        if equipment_type not in EQUIPMENT_TYPES:
            errors.append(
                f"{record_id}: unsupported equipment_type {equipment_type!r}."
            )
        if pricing_mode not in PRICING_MODES:
            errors.append(f"{record_id}: unsupported pricing_mode {pricing_mode!r}.")
        if not technology:
            errors.append(f"{record_id}: technology is required.")
        elif (
            equipment_type in SUPPORTED_TECHNOLOGIES
            and technology.casefold() not in SUPPORTED_TECHNOLOGIES[equipment_type]
        ):
            errors.append(
                f"{record_id}: unsupported technology {technology!r} for "
                f"{equipment_type}."
            )
        if size_unit not in SIZE_UNITS:
            errors.append(f"{record_id}: unsupported size_unit {size_unit!r}.")
        if confidence not in CONFIDENCE_VALUES:
            errors.append(f"{record_id}: unsupported confidence {confidence!r}.")
        if active_text not in ACTIVE_VALUES:
            errors.append(f"{record_id}: active must be Yes or No.")
        active = active_text == "Yes"
        if active and not source:
            errors.append(f"{record_id}: source is required for active records.")

        size_exact = _optional_number(
            row.get("size_exact"),
            record_id=record_id,
            field_name="size_exact",
            errors=errors,
        )
        size_min = _optional_number(
            row.get("size_min"),
            record_id=record_id,
            field_name="size_min",
            errors=errors,
        )
        size_max = _optional_number(
            row.get("size_max"),
            record_id=record_id,
            field_name="size_max",
            errors=errors,
        )
        fixed_cost = _required_price(
            row.get("fixed_cost_pkr"),
            record_id=record_id,
            field_name="fixed_cost_pkr",
            errors=errors,
        )
        per_unit_cost = _required_price(
            row.get("cost_per_unit_pkr"),
            record_id=record_id,
            field_name="cost_per_unit_pkr",
            errors=errors,
        )
        total_cost = _optional_number(
            row.get("total_cost_pkr"),
            record_id=record_id,
            field_name="total_cost_pkr",
            errors=errors,
        )
        architecture_premium = _required_price(
            row.get("architecture_premium_pkr"),
            record_id=record_id,
            field_name="architecture_premium_pkr",
            errors=errors,
        )
        if total_cost is not None and total_cost < 0:
            errors.append(f"{record_id}: total_cost_pkr cannot be negative.")

        if pricing_mode == "exact":
            if size_exact is None:
                errors.append(f"{record_id}: exact records require size_exact.")
            if size_min is not None or size_max is not None:
                errors.append(
                    f"{record_id}: exact records cannot contain range bounds."
                )
            if (
                total_cost is None
                and fixed_cost == 0
                and per_unit_cost == 0
                and architecture_premium == 0
            ):
                errors.append(f"{record_id}: exact records require a valid cost basis.")
        elif pricing_mode == "range":
            if size_min is None or size_max is None:
                errors.append(
                    f"{record_id}: range records require size_min and size_max."
                )
            if size_exact is not None:
                errors.append(f"{record_id}: range records cannot contain size_exact.")
            if size_min is not None and size_max is not None and size_min > size_max:
                errors.append(f"{record_id}: size_min cannot exceed size_max.")

        sizes = [
            value for value in (size_exact, size_min, size_max) if value is not None
        ]
        if equipment_type == "battery":
            if size_unit and size_unit != "kWh":
                errors.append(f"{record_id}: battery records must use kWh.")
            if any(value < 0 for value in sizes):
                errors.append(f"{record_id}: battery sizes cannot be negative.")
        elif equipment_type == "solar_panel":
            if size_unit and size_unit != "W":
                errors.append(f"{record_id}: solar-panel records must use W.")
            if any(value <= 0 for value in sizes):
                errors.append(f"{record_id}: solar-panel sizes must be positive.")
        elif equipment_type in EQUIPMENT_TYPES:
            if size_unit and size_unit != "kW":
                errors.append(
                    f"{record_id}: solar, inverter, and architecture records must use kW."
                )
            if any(value <= 0 for value in sizes):
                errors.append(f"{record_id}: sizes must be positive.")

        effective_text = _trim(row.get("effective_date"))
        try:
            effective_date = date.fromisoformat(effective_text)
        except ValueError:
            errors.append(
                f"{record_id}: effective_date must be a valid ISO date (YYYY-MM-DD)."
            )
            effective_date = date.min

        records.append(
            CostRecord(
                record_id=record_id,
                equipment_type=equipment_type,
                pricing_mode=pricing_mode,
                technology=technology,
                size_exact=size_exact,
                size_min=size_min,
                size_max=size_max,
                size_unit=size_unit,
                fixed_cost_pkr=fixed_cost,
                cost_per_unit_pkr=per_unit_cost,
                total_cost_pkr=total_cost,
                architecture_premium_pkr=architecture_premium,
                effective_date=effective_date,
                source=source,
                confidence=confidence,
                active=active,
                region=region,
                notes=notes,
                included_components=included_components,
                source_description=source_description,
                editable=editable,
            )
        )

    _validate_record_relationships(records, errors)
    if errors:
        raise CatalogueValidationError(errors)

    active_records = tuple(record for record in records if record.active)
    comparison_date = today or datetime.now(UTC).date()
    stale = tuple(
        record
        for record in active_records
        if (comparison_date - record.effective_date).days > stale_after_days
    )
    warnings: list[str] = []
    if stale:
        warnings.append(
            f"{len(stale)} active price record(s) are older than "
            f"{stale_after_days} days."
        )
    latest_effective = max(
        (record.effective_date for record in active_records),
        default=None,
    )
    metadata = CostCatalogueMetadata(
        schema_version=COST_CATALOGUE_SCHEMA_VERSION,
        source_path=str(source_path),
        file_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        active_records_sha256=hashlib.sha256(
            _canonical_active_records(active_records)
        ).hexdigest(),
        file_modified_ns=file_stat.st_mtime_ns,
        file_size_bytes=file_stat.st_size,
        loaded_at=datetime.now(UTC),
        latest_effective_date=latest_effective,
        active_record_count=len(active_records),
        stale_record_count=len(stale),
        warnings=tuple(warnings),
    )
    return CostCatalogue(metadata=metadata, records=tuple(records))


def _matching_records(
    catalogue: CostCatalogue,
    *,
    equipment_type: str,
    technology: str,
    size_unit: str,
    region: str,
) -> tuple[CostRecord, ...]:
    technology_key = _normalise_technology(technology).casefold()
    region_key = _normalise_region(region).casefold()
    return tuple(
        record
        for record in catalogue.active_records
        if record.equipment_type == equipment_type
        and record.technology.casefold() == technology_key
        and record.size_unit == size_unit
        and record.region.casefold() in {region_key, "pakistan"}
    )


def _record_total(record: CostRecord, requested_size: float) -> float:
    if record.total_cost_pkr is not None:
        return record.total_cost_pkr
    return (
        record.fixed_cost_pkr
        + requested_size * record.cost_per_unit_pkr
        + record.architecture_premium_pkr
    )


def _price_evidence(
    *,
    equipment_type: str,
    requested_size: float,
    size_unit: str,
    total: float,
    pricing_method: str,
    records: tuple[CostRecord, ...],
    explanation: str,
) -> PriceEvidence:
    confidence_order = {"High": 0, "Medium": 1, "Low": 2}
    confidence = max(
        (record.confidence for record in records),
        key=lambda value: confidence_order[value],
    )
    low = total * 0.9 if confidence == "Low" else total
    high = total * 1.1 if confidence == "Low" else total
    return PriceEvidence(
        equipment_type=equipment_type,
        requested_size=requested_size,
        size_unit=size_unit,
        total_price_pkr=total,
        pricing_method=pricing_method,
        record_ids=tuple(record.record_id for record in records),
        source="; ".join(dict.fromkeys(record.source for record in records)),
        effective_date=max(record.effective_date for record in records),
        confidence=confidence,
        is_user_quotation=False,
        screening_low_pkr=low,
        screening_high_pkr=high,
        explanation=explanation,
        included_components=tuple(
            sorted(
                set.intersection(
                    *(set(record.included_components) for record in records)
                )
            )
        ),
        source_description="; ".join(
            dict.fromkeys(
                record.source_description or record.source for record in records
            )
        ),
        editable=all(record.editable for record in records),
        extrapolated=pricing_method == "EXTRAPOLATED_REFERENCE",
    )


def unpriced_evidence(
    *,
    equipment_type: str,
    requested_size: float,
    size_unit: str,
    explanation: str | None = None,
) -> PriceEvidence:
    return PriceEvidence(
        equipment_type=equipment_type,
        requested_size=requested_size,
        size_unit=size_unit,
        total_price_pkr=None,
        pricing_method="UNPRICED",
        record_ids=(),
        source="No active default record",
        effective_date=None,
        confidence="Unavailable",
        is_user_quotation=False,
        screening_low_pkr=None,
        screening_high_pkr=None,
        explanation=explanation
        or "No active default price covers this configuration, so it has not "
        "been financially ranked.",
    )


def quotation_evidence(
    *,
    equipment_type: str,
    requested_size: float,
    size_unit: str,
    total_price_pkr: float,
    explanation: str,
) -> PriceEvidence:
    return PriceEvidence(
        equipment_type=equipment_type,
        requested_size=requested_size,
        size_unit=size_unit,
        total_price_pkr=total_price_pkr,
        pricing_method="USER_QUOTATION",
        record_ids=(),
        source="User-provided quotation",
        effective_date=None,
        confidence="High",
        is_user_quotation=True,
        screening_low_pkr=total_price_pkr,
        screening_high_pkr=total_price_pkr,
        explanation=explanation,
    )


def find_price(
    catalogue: CostCatalogue,
    *,
    equipment_type: str,
    requested_size: float,
    size_unit: str,
    technology: str,
    region: str = "Pakistan",
) -> PriceEvidence:
    """Apply exact, interpolation, declared rate, then transparent curve extrapolation."""
    if not math.isfinite(requested_size) or requested_size < 0:
        return unpriced_evidence(
            equipment_type=equipment_type,
            requested_size=requested_size,
            size_unit=size_unit,
            explanation="The requested size is invalid.",
        )
    rows = _matching_records(
        catalogue,
        equipment_type=equipment_type,
        technology=technology,
        size_unit=size_unit,
        region=region,
    )
    exact_rows = tuple(
        record
        for record in rows
        if record.pricing_mode == "exact"
        and record.size_exact is not None
        and math.isclose(record.size_exact, requested_size, abs_tol=1e-9)
    )
    if exact_rows:
        record = exact_rows[0]
        total = _record_total(record, requested_size)
        return _price_evidence(
            equipment_type=equipment_type,
            requested_size=requested_size,
            size_unit=size_unit,
            total=total,
            pricing_method="EXACT_REFERENCE",
            records=(record,),
            explanation=(
                f"Uses the active exact {requested_size:g} {size_unit} default "
                "reference."
            ),
        )

    exact = sorted(
        (
            record
            for record in rows
            if record.pricing_mode == "exact" and record.size_exact is not None
        ),
        key=lambda record: float(record.size_exact or 0.0),
    )
    lower = [
        record for record in exact if float(record.size_exact or 0) < requested_size
    ]
    upper = [
        record for record in exact if float(record.size_exact or 0) > requested_size
    ]
    if lower and upper:
        low_record = lower[-1]
        high_record = upper[0]
        assert low_record.size_exact is not None
        assert high_record.size_exact is not None
        fraction = (requested_size - low_record.size_exact) / (
            high_record.size_exact - low_record.size_exact
        )
        low_total = _record_total(low_record, low_record.size_exact)
        high_total = _record_total(high_record, high_record.size_exact)
        total = low_total + fraction * (high_total - low_total)
        return _price_evidence(
            equipment_type=equipment_type,
            requested_size=requested_size,
            size_unit=size_unit,
            total=total,
            pricing_method="INTERPOLATED_REFERENCE",
            records=(low_record, high_record),
            explanation=(
                "Linearly interpolates total cost between active exact records at "
                f"{low_record.size_exact:g} and {high_record.size_exact:g} {size_unit}."
            ),
        )

    extrapolated_types = {
        "battery",
        "single_hybrid",
        "pv_inverter",
        "balance_of_system",
    }
    if equipment_type in extrapolated_types and len(exact) >= 2:
        if requested_size < float(exact[0].size_exact or 0.0):
            low_record, high_record = exact[0], exact[1]
        elif requested_size > float(exact[-1].size_exact or 0.0):
            low_record, high_record = exact[-2], exact[-1]
        else:
            low_record = high_record = None
        if low_record is not None and high_record is not None:
            assert low_record.size_exact is not None
            assert high_record.size_exact is not None
            fraction = (requested_size - low_record.size_exact) / (
                high_record.size_exact - low_record.size_exact
            )
            low_total = _record_total(low_record, low_record.size_exact)
            high_total = _record_total(high_record, high_record.size_exact)
            total = max(0.0, low_total + fraction * (high_total - low_total))
            return _price_evidence(
                equipment_type=equipment_type,
                requested_size=requested_size,
                size_unit=size_unit,
                total=total,
                pricing_method="EXTRAPOLATED_REFERENCE",
                records=(low_record, high_record),
                explanation=(
                    "Linearly extrapolates the editable market curve from its "
                    f"{low_record.size_exact:g} and {high_record.size_exact:g} "
                    f"{size_unit} boundary anchors. Treat this estimate with "
                    "additional caution."
                ),
            )

    ranges = tuple(
        record
        for record in rows
        if record.pricing_mode == "range"
        and record.size_min is not None
        and record.size_max is not None
        and record.size_min <= requested_size <= record.size_max
    )
    if ranges:
        record = ranges[0]
        total = _record_total(record, requested_size)
        market_rate = equipment_type == "solar_panel"
        return _price_evidence(
            equipment_type=equipment_type,
            requested_size=requested_size,
            size_unit=size_unit,
            total=total,
            pricing_method=("MARKET_RATE" if market_rate else "COMMERCIAL_ESTIMATE"),
            records=(record,),
            explanation=(
                f"Uses the editable PKR {record.cost_per_unit_pkr:,.2f}/W "
                "panel market rate without rounding capacity to a panel model."
                if market_rate
                else f"Uses the active {record.size_min:g}–{record.size_max:g} "
                f"{size_unit} screening range."
            ),
        )
    return unpriced_evidence(
        equipment_type=equipment_type,
        requested_size=requested_size,
        size_unit=size_unit,
    )


class CostCatalogueStore:
    """Process-local last-valid catalogue with hash-based refresh detection."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._catalogue: CostCatalogue | None = None
        self._observed_signature: tuple[int, int] | None = None
        self._observed_file_sha256: str | None = None
        self._errors: tuple[str, ...] = ()

    @property
    def catalogue(self) -> CostCatalogue | None:
        with self._lock:
            return self._catalogue

    @property
    def errors(self) -> tuple[str, ...]:
        with self._lock:
            return self._errors

    def refresh(
        self,
        path: Path,
        *,
        stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
        force: bool = False,
    ) -> CatalogueRefresh:
        source_path = Path(path).resolve()
        with self._lock:
            try:
                stat = source_path.stat()
                signature: tuple[int, int] | None = (stat.st_mtime_ns, stat.st_size)
                observed_bytes = source_path.read_bytes()
                observed_hash = hashlib.sha256(observed_bytes).hexdigest()
            except OSError:
                signature = None
                observed_hash = None
            if (
                not force
                and signature == self._observed_signature
                and observed_hash == self._observed_file_sha256
            ):
                return CatalogueRefresh(
                    catalogue=self._catalogue,
                    refreshed=False,
                    retained_last_valid=False,
                    errors=self._errors,
                    observed_file_sha256=self._observed_file_sha256,
                )
            self._observed_signature = signature
            self._observed_file_sha256 = observed_hash
            previous = self._catalogue
            try:
                candidate = load_cost_catalogue(
                    source_path,
                    stale_after_days=stale_after_days,
                )
            except CatalogueValidationError as exc:
                self._errors = exc.errors
                return CatalogueRefresh(
                    catalogue=previous,
                    refreshed=True,
                    retained_last_valid=previous is not None,
                    errors=exc.errors,
                    observed_file_sha256=self._observed_file_sha256,
                )
            self._catalogue = candidate
            self._errors = ()
            return CatalogueRefresh(
                catalogue=candidate,
                refreshed=True,
                retained_last_valid=False,
                errors=(),
                observed_file_sha256=self._observed_file_sha256,
            )


_DEFAULT_STORE = CostCatalogueStore()


def refresh_default_catalogue(
    path: Path,
    *,
    stale_after_days: int = DEFAULT_STALE_AFTER_DAYS,
    force: bool = False,
) -> CatalogueRefresh:
    return _DEFAULT_STORE.refresh(
        path,
        stale_after_days=stale_after_days,
        force=force,
    )


def unavailable_catalogue(
    path: Path,
    *,
    errors: Iterable[str] = (),
    observed_file_sha256: str | None = None,
) -> CostCatalogue:
    """Return an explicit empty catalogue so non-financial evidence can continue."""
    source_path = Path(path).resolve()
    try:
        stat = source_path.stat()
        modified_ns = stat.st_mtime_ns
        size_bytes = stat.st_size
    except OSError:
        modified_ns = 0
        size_bytes = 0
    warning_items = tuple(errors) or ("Default pricing data is unavailable.",)
    metadata = CostCatalogueMetadata(
        schema_version=COST_CATALOGUE_SCHEMA_VERSION,
        source_path=str(source_path),
        file_sha256=observed_file_sha256 or "",
        active_records_sha256="",
        file_modified_ns=modified_ns,
        file_size_bytes=size_bytes,
        loaded_at=datetime.now(UTC),
        latest_effective_date=None,
        active_record_count=0,
        stale_record_count=0,
        warnings=warning_items,
    )
    return CostCatalogue(metadata=metadata, records=())


__all__ = [
    "ACTIVE_VALUES",
    "ARCHITECTURE_TYPES",
    "CONFIDENCE_VALUES",
    "COST_CATALOGUE_COLUMNS",
    "COST_CATALOGUE_SCHEMA_VERSION",
    "CatalogueRefresh",
    "CatalogueValidationError",
    "CostCatalogue",
    "CostCatalogueMetadata",
    "CostCatalogueStore",
    "CostRecord",
    "DEFAULT_STALE_AFTER_DAYS",
    "EQUIPMENT_TYPES",
    "PRICING_MODES",
    "PriceEvidence",
    "SIZE_UNITS",
    "find_price",
    "load_cost_catalogue",
    "quotation_evidence",
    "refresh_default_catalogue",
    "unpriced_evidence",
    "unavailable_catalogue",
]
