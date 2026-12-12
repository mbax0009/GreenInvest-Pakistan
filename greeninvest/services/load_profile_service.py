from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, replace

from greeninvest.config.defaults import DAYS_IN_MONTH, PROFILE_ASSUMPTIONS
from greeninvest.core.models import (
    ApplianceEntry,
    EstimateMode,
    LoadProfileSummary,
    PlanConfig,
)

LOAD_PROFILE_VERSION = "load-profile-v1"
FUTURE_LOAD_PRIORITIES = ("Informational", "Preferred", "Mandatory")
BACKUP_PRIORITY_ORDER = {
    "emergency": 0,
    "critical": 0,
    "essential": 1,
    "important": 2,
    "high": 2,
    "optional": 3,
}


class LoadProfileValidationError(ValueError):
    def __init__(self, errors: tuple[str, ...]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


def appliance_inventory_hash(entries: tuple[ApplianceEntry, ...]) -> str:
    payload = [
        asdict(entry)
        for entry in sorted(entries, key=lambda item: item.appliance_id.casefold())
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_appliance_entries(
    entries: tuple[ApplianceEntry, ...],
) -> tuple[str, ...]:
    errors: list[str] = []
    seen: set[str] = set()
    for index, entry in enumerate(entries, start=1):
        label = entry.name.strip() or f"Appliance {index}"
        if not entry.appliance_id.strip():
            errors.append(f"{label}: appliance ID is required.")
        elif entry.appliance_id in seen:
            errors.append(f"{label}: appliance ID must be unique.")
        seen.add(entry.appliance_id)
        if not entry.name.strip():
            errors.append(f"Appliance {index}: name is required.")
        if entry.quantity < 1:
            errors.append(f"{label}: installed quantity must be at least 1.")
        if entry.effective_current_quantity < 0:
            errors.append(f"{label}: current quantity cannot be negative.")
        if entry.future_additional_quantity < 0:
            errors.append(f"{label}: future additional quantity cannot be negative.")
        total_quantity = (
            entry.effective_current_quantity
            + entry.effective_future_additional_quantity
        )
        if entry.running_power_w_each < 0 or not math.isfinite(
            entry.running_power_w_each
        ):
            errors.append(f"{label}: running power must be finite and non-negative.")
        if entry.starting_power_w_each < 0 or not math.isfinite(
            entry.starting_power_w_each
        ):
            errors.append(f"{label}: starting power must be finite and non-negative.")
        if (
            entry.maximum_simultaneous_quantity is not None
            and entry.maximum_simultaneous_quantity > total_quantity
        ):
            errors.append(
                f"{label}: Maximum simultaneous quantity cannot exceed the "
                "current plus future quantity."
            )
        if (
            entry.maximum_simultaneous_quantity is not None
            and entry.maximum_simultaneous_quantity < 0
        ):
            errors.append(f"{label}: maximum simultaneous quantity cannot be negative.")
        if (
            entry.maximum_simultaneous_starting_quantity is not None
            and entry.maximum_simultaneous_starting_quantity < 0
        ):
            errors.append(
                f"{label}: maximum simultaneous starting quantity cannot be negative."
            )
        if (
            entry.maximum_simultaneous_starting_quantity is not None
            and entry.maximum_simultaneous_quantity is not None
            and entry.maximum_simultaneous_starting_quantity
            > entry.maximum_simultaneous_quantity
        ):
            errors.append(
                f"{label}: maximum simultaneous starting quantity cannot exceed "
                "maximum simultaneous running quantity."
            )
        if not 0 <= entry.hours_per_day <= 24:
            errors.append(f"{label}: hours per day must be between 0 and 24.")
        if not 0 <= entry.days_per_week <= 7:
            errors.append(f"{label}: days per week must be between 0 and 7.")
        if not entry.active_months or any(
            month < 1 or month > 12 for month in entry.active_months
        ):
            errors.append(f"{label}: active months must be between 1 and 12.")
        fractions = (
            entry.daytime_fraction,
            entry.evening_fraction,
            entry.overnight_fraction,
        )
        if any(not math.isfinite(value) or value < 0 for value in fractions):
            errors.append(f"{label}: time-of-use fractions cannot be negative.")
        elif not math.isclose(sum(fractions), 1.0, abs_tol=1e-6):
            errors.append(
                f"{label}: daytime, evening, and overnight fractions must sum to 1."
            )
        if entry.effective_future_additional_quantity > 0:
            if entry.future_start_year is None or entry.future_start_year < 1:
                errors.append(f"{label}: future start year must be at least 1.")
    return tuple(errors)


def _simultaneous_quantity(
    entry: ApplianceEntry,
    available_quantity: int,
) -> tuple[int, bool]:
    if entry.maximum_simultaneous_quantity is not None:
        return min(available_quantity, entry.maximum_simultaneous_quantity), True
    return max(0, math.ceil(available_quantity * 0.7)), False


def _monthly_energy(
    entries: tuple[ApplianceEntry, ...],
    *,
    future: bool = False,
) -> tuple[float, ...]:
    values = [0.0] * 12
    for entry in entries:
        quantity = (
            entry.effective_future_additional_quantity
            if future
            else entry.effective_current_quantity
        )
        daily_kwh = (
            quantity
            * entry.running_power_w_each
            * entry.hours_per_day
            * entry.days_per_week
            / 7
            / 1000
        )
        active = set(entry.active_months)
        for month_index, days in enumerate(DAYS_IN_MONTH, start=1):
            if month_index in active:
                values[month_index - 1] += daily_kwh * days
    return tuple(values)


def _energy_fractions(
    entries: tuple[ApplianceEntry, ...],
    *,
    future: bool = False,
) -> tuple[float, float, float]:
    weighted_day = 0.0
    weighted_evening = 0.0
    weighted_overnight = 0.0
    total = 0.0
    for entry in entries:
        annual = sum(_monthly_energy((entry,), future=future))
        total += annual
        weighted_day += annual * entry.daytime_fraction
        weighted_evening += annual * entry.evening_fraction
        weighted_overnight += annual * entry.overnight_fraction
    if total <= 0:
        return 0.0, 0.0, 0.0
    return (
        weighted_day / total,
        weighted_evening / total,
        weighted_overnight / total,
    )


def _connected_kw(
    entries: tuple[ApplianceEntry, ...],
    *,
    future: bool = False,
    combined: bool = False,
) -> float:
    return (
        sum(
            (
                entry.effective_current_quantity
                + entry.effective_future_additional_quantity
                if combined
                else entry.effective_future_additional_quantity
                if future
                else entry.effective_current_quantity
            )
            * entry.running_power_w_each
            for entry in entries
        )
        / 1000
    )


def _simultaneous_kw(
    entries: tuple[ApplianceEntry, ...],
    *,
    future: bool = False,
    combined: bool = False,
) -> tuple[float, float, bool]:
    all_confirmed = True
    group_running: dict[str, float] = {}
    group_starting_state: dict[str, float] = {}
    for entry in entries:
        available = (
            entry.effective_current_quantity
            + entry.effective_future_additional_quantity
            if combined
            else entry.effective_future_additional_quantity
            if future
            else entry.effective_current_quantity
        )
        if available <= 0:
            continue
        quantity, confirmed = _simultaneous_quantity(entry, available)
        start_quantity = entry.maximum_simultaneous_starting_quantity
        if start_quantity is None:
            start_quantity = min(1, quantity)
            start_confirmed = False
        else:
            start_quantity = min(start_quantity, quantity)
            start_confirmed = True
        all_confirmed = all_confirmed and confirmed and start_confirmed
        load = quantity * entry.running_power_w_each
        group_text = (entry.simultaneity_group or "").strip()
        group = (
            f"explicit:{group_text.casefold()}"
            if group_text
            else f"independent:{entry.appliance_id}"
        )
        # Rows sharing an explicit group are mutually exclusive. A group's
        # running maximum and its starting maximum must each be a complete,
        # physically valid appliance state; mixing the running maximum from
        # one row with the starting increment from another overstates surge.
        # Blank groups are independent UUID-backed groups and therefore add.
        group_running[group] = max(group_running.get(group, 0.0), load)
        if quantity > 0:
            start_increment = start_quantity * max(
                0.0,
                entry.starting_power_w_each - entry.running_power_w_each,
            )
            starting_state = load + start_increment
            group_starting_state[group] = max(
                group_starting_state.get(group, 0.0),
                starting_state,
            )
    running_watts = sum(group_running.values())
    return (
        running_watts / 1000,
        sum(group_starting_state.values()) / 1000,
        all_confirmed,
    )


def build_detailed_load_profile(
    entries: tuple[ApplianceEntry, ...],
) -> LoadProfileSummary:
    errors = validate_appliance_entries(entries)
    if errors:
        raise LoadProfileValidationError(errors)
    current = tuple(entry for entry in entries if entry.effective_current_quantity > 0)
    future = tuple(
        entry for entry in entries if entry.effective_future_additional_quantity > 0
    )
    critical = tuple(
        entry
        for entry in entries
        if entry.included_in_backup and entry.effective_current_quantity > 0
    )
    future_critical = tuple(
        entry
        for entry in entries
        if entry.included_in_backup and entry.effective_future_additional_quantity > 0
    )
    combined_critical = tuple(
        entry
        for entry in entries
        if entry.included_in_backup
        and (
            entry.effective_current_quantity
            + entry.effective_future_additional_quantity
            > 0
        )
    )
    current_monthly = _monthly_energy(current)
    future_monthly = _monthly_energy(future, future=True)
    annual = sum(current_monthly)
    future_annual = sum(future_monthly)
    if annual <= 0:
        raise LoadProfileValidationError(
            ("Detailed mode requires at least one current-use appliance with energy.",)
        )
    simultaneous, surge, current_confirmed = _simultaneous_kw(current)
    future_simultaneous, future_surge, future_confirmed = _simultaneous_kw(
        future,
        future=True,
    )
    critical_continuous, critical_surge, critical_confirmed = _simultaneous_kw(critical)
    future_critical_continuous, future_critical_surge, future_critical_confirmed = (
        _simultaneous_kw(future_critical, future=True)
    )
    combined_future_monthly = tuple(
        current_value + future_value
        for current_value, future_value in zip(
            current_monthly,
            future_monthly,
            strict=True,
        )
    )
    combined_future_simultaneous, combined_future_surge, combined_confirmed = (
        _simultaneous_kw(entries, combined=True)
    )
    (
        combined_critical_continuous,
        combined_critical_surge,
        combined_critical_confirmed,
    ) = _simultaneous_kw(combined_critical, combined=True)
    daytime, evening, overnight = _energy_fractions(current)
    future_daytime, future_evening, future_overnight = _energy_fractions(
        future,
        future=True,
    )
    if future_annual <= 0:
        future_daytime, future_evening, future_overnight = (
            daytime,
            evening,
            overnight,
        )
    all_confirmed = (
        current_confirmed
        and future_confirmed
        and critical_confirmed
        and future_critical_confirmed
        and combined_confirmed
        and combined_critical_confirmed
    )
    return LoadProfileSummary(
        connected_load_kw=_connected_kw(current),
        estimated_maximum_simultaneous_kw=simultaneous,
        estimated_maximum_surge_kw=surge,
        average_daily_energy_kwh=annual / 365,
        monthly_energy_kwh=current_monthly,
        annual_energy_kwh=annual,
        daytime_energy_fraction=daytime,
        evening_energy_fraction=evening,
        overnight_energy_fraction=overnight,
        future_connected_load_kw=_connected_kw(future, future=True),
        future_maximum_simultaneous_kw=future_simultaneous,
        future_maximum_surge_kw=future_surge,
        future_monthly_energy_kwh=future_monthly,
        future_annual_energy_kwh=future_annual,
        future_daytime_energy_fraction=future_daytime,
        future_evening_energy_fraction=future_evening,
        future_overnight_energy_fraction=future_overnight,
        critical_continuous_load_kw=critical_continuous,
        critical_surge_load_kw=critical_surge,
        future_critical_continuous_load_kw=future_critical_continuous,
        future_critical_surge_load_kw=future_critical_surge,
        source="Detailed appliance inventory",
        confidence=(
            "User-confirmed appliance simultaneity"
            if all_confirmed
            else "Estimated — conservative appliance simultaneity"
        ),
        inventory_hash=appliance_inventory_hash(entries),
        combined_future_connected_load_kw=_connected_kw(entries, combined=True),
        combined_future_maximum_simultaneous_kw=combined_future_simultaneous,
        combined_future_maximum_surge_kw=combined_future_surge,
        combined_future_monthly_energy_kwh=combined_future_monthly,
        combined_future_annual_energy_kwh=sum(combined_future_monthly),
        combined_future_critical_continuous_load_kw=combined_critical_continuous,
        combined_future_critical_surge_load_kw=combined_critical_surge,
    )


def backup_load_tiers(
    entries: tuple[ApplianceEntry, ...],
) -> tuple[tuple[str, float, float, str], ...]:
    """Return appliance-derived backup shedding tiers from visible priorities."""
    eligible = tuple(
        entry
        for entry in entries
        if entry.included_in_backup and entry.effective_current_quantity > 0
    )
    if not eligible:
        return ()
    definitions = (
        ("Emergency-load plan", 0),
        ("Essential-load plan", 1),
        ("Priority-load plan", 2),
        ("All selected backup loads", 3),
    )
    rows: list[tuple[str, float, float, str]] = []
    seen: set[tuple[float, float]] = set()
    for label, maximum_priority in definitions:
        included = tuple(
            entry
            for entry in eligible
            if BACKUP_PRIORITY_ORDER.get(entry.backup_priority.strip().casefold(), 3)
            <= maximum_priority
        )
        if not included:
            continue
        continuous, surge, _ = _simultaneous_kw(included)
        identity = (round(continuous, 6), round(surge, 6))
        if identity in seen:
            continue
        seen.add(identity)
        excluded = [entry.name for entry in eligible if entry not in included]
        note = (
            "Shed: " + ", ".join(excluded)
            if excluded
            else "Retain every appliance selected for backup."
        )
        rows.append((label, continuous, surge, note))
    return tuple(rows)


def build_quick_load_profile(config: PlanConfig) -> LoadProfileSummary:
    monthly = tuple(float(value) for value in config.quick_monthly_consumption_kwh)
    annual = sum(monthly)
    profile = PROFILE_ASSUMPTIONS[config.load_profile]
    daytime = (
        config.custom_direct_use_percent / 100
        if config.load_profile == "Custom screening percentage"
        else profile.direct_use_fraction
    )
    future_monthly = tuple(
        value * max(0.0, config.future_additional_consumption_percent) / 100
        for value in monthly
    )
    return LoadProfileSummary(
        connected_load_kw=0.0,
        estimated_maximum_simultaneous_kw=0.0,
        estimated_maximum_surge_kw=0.0,
        average_daily_energy_kwh=annual / 365,
        monthly_energy_kwh=monthly,
        annual_energy_kwh=annual,
        daytime_energy_fraction=daytime,
        evening_energy_fraction=max(0.0, 1 - daytime) * 0.7,
        overnight_energy_fraction=max(0.0, 1 - daytime) * 0.3,
        future_connected_load_kw=0.0,
        future_maximum_simultaneous_kw=0.0,
        future_maximum_surge_kw=0.0,
        future_monthly_energy_kwh=future_monthly,
        future_annual_energy_kwh=sum(future_monthly),
        future_daytime_energy_fraction=daytime,
        future_evening_energy_fraction=max(0.0, 1 - daytime) * 0.7,
        future_overnight_energy_fraction=max(0.0, 1 - daytime) * 0.3,
        critical_continuous_load_kw=config.critical_load_kw,
        critical_surge_load_kw=config.critical_surge_load_kw,
        future_critical_continuous_load_kw=config.future_critical_load_kw,
        future_critical_surge_load_kw=config.future_critical_surge_load_kw,
        source="Average monthly estimate",
        confidence="Screening assumption",
        inventory_hash=appliance_inventory_hash(config.appliance_entries),
        combined_future_connected_load_kw=0.0,
        combined_future_maximum_simultaneous_kw=config.future_maximum_simultaneous_kw,
        combined_future_maximum_surge_kw=config.future_maximum_surge_kw,
        combined_future_monthly_energy_kwh=tuple(
            current + future
            for current, future in zip(monthly, future_monthly, strict=True)
        ),
        combined_future_annual_energy_kwh=annual + sum(future_monthly),
        combined_future_critical_continuous_load_kw=(
            config.critical_load_kw + config.future_critical_load_kw
        ),
        combined_future_critical_surge_load_kw=(
            config.critical_surge_load_kw + config.future_critical_surge_load_kw
        ),
    )


def apply_authoritative_load_profile(
    config: PlanConfig,
) -> tuple[PlanConfig, LoadProfileSummary]:
    if config.estimate_mode == EstimateMode.DETAILED:
        summary = build_detailed_load_profile(config.appliance_entries)
        future_start_years = [
            entry.future_start_year or 1
            for entry in config.appliance_entries
            if entry.effective_future_additional_quantity > 0
        ]
        updated = replace(
            config,
            monthly_consumption_kwh=summary.monthly_energy_kwh,
            future_monthly_consumption_kwh=summary.future_monthly_energy_kwh,
            load_data_source=summary.source,
            load_profile_version=LOAD_PROFILE_VERSION,
            appliance_inventory_hash=summary.inventory_hash,
            detailed_load_confidence=summary.confidence,
            custom_direct_use_percent=summary.daytime_energy_fraction * 100,
            load_profile="Custom screening percentage",
            critical_load_kw=summary.critical_continuous_load_kw,
            critical_surge_load_kw=summary.critical_surge_load_kw,
            future_connected_load_kw=summary.combined_future_connected_load_kw,
            future_maximum_simultaneous_kw=(
                summary.combined_future_maximum_simultaneous_kw
            ),
            future_maximum_surge_kw=summary.combined_future_maximum_surge_kw,
            # These fields are explicitly *additional* future critical demand.
            # Constraint and inverter sizing add them to the current demand.
            future_critical_load_kw=summary.future_critical_continuous_load_kw,
            future_critical_surge_load_kw=summary.future_critical_surge_load_kw,
            future_load_start_year=min(
                future_start_years,
                default=config.future_load_start_year,
            ),
            daytime_energy_fraction=summary.daytime_energy_fraction,
            evening_energy_fraction=summary.evening_energy_fraction,
            overnight_energy_fraction=summary.overnight_energy_fraction,
            future_daytime_energy_fraction=(summary.future_daytime_energy_fraction),
            future_evening_energy_fraction=(summary.future_evening_energy_fraction),
            future_overnight_energy_fraction=(summary.future_overnight_energy_fraction),
        )
        return updated, summary
    summary = build_quick_load_profile(config)
    updated = replace(
        config,
        monthly_consumption_kwh=summary.monthly_energy_kwh,
        future_monthly_consumption_kwh=summary.future_monthly_energy_kwh,
        load_data_source=summary.source,
        load_profile_version=LOAD_PROFILE_VERSION,
        appliance_inventory_hash=summary.inventory_hash,
        detailed_load_confidence="Not applicable",
        daytime_energy_fraction=summary.daytime_energy_fraction,
        evening_energy_fraction=summary.evening_energy_fraction,
        overnight_energy_fraction=summary.overnight_energy_fraction,
        future_daytime_energy_fraction=summary.future_daytime_energy_fraction,
        future_evening_energy_fraction=summary.future_evening_energy_fraction,
        future_overnight_energy_fraction=summary.future_overnight_energy_fraction,
    )
    return updated, summary


def future_monthly_energy_for_year(
    config: PlanConfig,
    year: int,
) -> tuple[float, ...]:
    """Return only future additions active in an analysis year."""
    if year < 1:
        raise ValueError("Analysis year must be at least 1.")
    if config.estimate_mode == EstimateMode.DETAILED:
        values = [0.0] * 12
        future_growth = 1 + config.future_load_growth_percent / 100
        for entry in config.appliance_entries:
            start_year = entry.future_start_year or 1
            if entry.effective_future_additional_quantity <= 0 or start_year > year:
                continue
            growth_factor = future_growth ** (year - start_year)
            entry_monthly = _monthly_energy((entry,), future=True)
            values = [
                total + monthly * growth_factor
                for total, monthly in zip(values, entry_monthly, strict=True)
            ]
        return tuple(values)
    start_year = max(1, config.future_load_start_year)
    if year < start_year:
        return (0.0,) * 12
    growth_factor = (1 + config.future_load_growth_percent / 100) ** (year - start_year)
    return tuple(
        float(value) * growth_factor for value in config.future_monthly_consumption_kwh
    )


def future_time_of_use_fractions_for_year(
    config: PlanConfig,
    year: int,
) -> tuple[float, float, float]:
    """Return the time-of-use shape of future additions active in ``year``."""
    if config.estimate_mode == EstimateMode.DETAILED:
        active = tuple(
            entry
            for entry in config.appliance_entries
            if entry.effective_future_additional_quantity > 0
            and (entry.future_start_year or 1) <= year
        )
        return _energy_fractions(active, future=True)
    if year < max(1, config.future_load_start_year):
        return (0.0, 0.0, 0.0)
    return (
        config.future_daytime_energy_fraction,
        config.future_evening_energy_fraction,
        config.future_overnight_energy_fraction,
    )


__all__ = [
    "BACKUP_PRIORITY_ORDER",
    "FUTURE_LOAD_PRIORITIES",
    "LOAD_PROFILE_VERSION",
    "LoadProfileValidationError",
    "appliance_inventory_hash",
    "apply_authoritative_load_profile",
    "build_detailed_load_profile",
    "backup_load_tiers",
    "build_quick_load_profile",
    "future_monthly_energy_for_year",
    "future_time_of_use_fractions_for_year",
    "validate_appliance_entries",
]
