from __future__ import annotations

import json
import math
import time
import uuid
from dataclasses import replace

import pandas as pd
import streamlit as st

from greeninvest.config.defaults import FINANCIAL_PRESETS, MONTH_NAMES
from greeninvest.config.model_version import MODEL_VERSION
from greeninvest.config.tariffs import ILLUSTRATIVE_TARIFF, tariff_customer_class
from greeninvest.core.identifiers import configuration_hash
from greeninvest.core.models import (
    ApplianceEntry,
    BatteryPurpose,
    BillTargetMode,
    BillTargetRequirementMode,
    CustomerType,
    DecisionMode,
    EstimateMode,
    PrimaryGoal,
    PurchaseMode,
    RequirementMode,
    SystemArchitecture,
)
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.data_service import city_details
from greeninvest.services.load_profile_service import (
    FUTURE_LOAD_PRIORITIES,
    LoadProfileValidationError,
    build_detailed_load_profile,
)
from greeninvest.services.monthly_data_service import (
    monthly_template_csv,
    validate_monthly_csv,
)
from greeninvest.services.quote_service import REQUIRED_QUOTE_COMPONENTS
from greeninvest.services.saved_plan_service import (
    UNVERIFIED_HISTORICAL_RECORD,
    VERIFIED_FROZEN_CALCULATION,
)
from greeninvest.ui.charts import monthly_bill_chart, selected_plan_energy_chart
from greeninvest.ui.components import (
    chart_summary,
    component_verdict_card,
    consumer_decision_banner,
    empty_state,
    metric_card,
    section,
)
from greeninvest.ui.formatting import (
    format_energy,
    format_estimated_price,
    format_pkr,
    format_years,
)
from greeninvest.ui.state import (
    calculate_draft,
    delete_saved_plan,
    export_saved_plan_json,
    has_unsaved_changes,
    import_saved_plan_as_draft,
    load_saved_plan_as_draft,
    open_imported_historical_plan,
    reset_to_defaults,
    restore_last_calculated,
    save_named_plan,
    seasonal_values,
    set_draft_config,
)


def _enum_index(options, value) -> int:
    return list(options).index(value)


def _target_inputs(config, columns):
    with columns[0]:
        mode = st.selectbox(
            "How much should the grid bill fall?",
            list(BillTargetMode),
            index=_enum_index(BillTargetMode, config.bill_target_mode),
            format_func=lambda value: value.value,
            key="draft_bill_target_mode",
        )
    with columns[1]:
        target_average = st.number_input(
            "Target average bill (PKR/month)",
            min_value=0.0,
            value=float(config.target_average_monthly_bill_pkr),
            step=1_000.0,
            disabled=mode != BillTargetMode.TARGET_AVERAGE,
            key="draft_target_average_bill",
        )
    with columns[2]:
        reduction = st.number_input(
            "Target bill reduction (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(config.target_bill_reduction_percent),
            step=5.0,
            disabled=mode != BillTargetMode.REDUCTION_PERCENTAGE,
            key="draft_target_reduction",
        )
    with columns[3]:
        peak = st.number_input(
            "Peak-month maximum (PKR, 0 if unused)",
            min_value=0.0,
            value=float(config.maximum_peak_month_bill_pkr),
            step=1_000.0,
            disabled=mode
            not in {
                BillTargetMode.MAXIMUM_PEAK,
                BillTargetMode.TARGET_AVERAGE,
                BillTargetMode.REDUCTION_PERCENTAGE,
            },
            key="draft_peak_bill",
        )
    with columns[4]:
        requirement = st.selectbox(
            "Bill-target priority",
            list(BillTargetRequirementMode),
            index=_enum_index(
                BillTargetRequirementMode,
                config.bill_target_requirement_mode,
            ),
            format_func=lambda value: value.value.title(),
            disabled=mode
            in {
                BillTargetMode.FINANCIALLY_SENSIBLE,
                BillTargetMode.NOT_SURE,
            },
            key="draft_bill_target_priority",
        )
    if mode in {
        BillTargetMode.FINANCIALLY_SENSIBLE,
        BillTargetMode.NOT_SURE,
    }:
        requirement = BillTargetRequirementMode.INFORMATIONAL
    return mode, target_average, reduction, peak, requirement


def _quote_inputs(config):
    existing_quote = config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
    st.markdown("#### Installer proposal")
    st.caption(
        "These fields describe the proposal being checked. They do not control "
        "the independent recommendation."
    )
    solar_col, battery_col, inverter_col = st.columns(3)
    with solar_col:
        solar_size = st.number_input(
            "Proposed solar capacity (kW)",
            min_value=0.1,
            value=float(config.selected_system_size_kw),
            step=0.5,
            key="draft_quote_solar_size",
        )
        solar_quote = st.number_input(
            "Solar equipment quote (PKR)",
            min_value=0.0,
            value=float(config.solar_quote_pkr),
            step=25_000.0,
            key="draft_quote_solar_cost",
        )
    with battery_col:
        battery_size = st.number_input(
            "Proposed battery capacity (kWh)",
            min_value=0.0,
            value=float(config.battery_size_kwh if config.battery_required else 0.0),
            step=0.5,
            key="draft_quote_battery_size",
        )
        battery_quote = st.number_input(
            "Battery quote (PKR)",
            min_value=0.0,
            value=float(
                config.battery_total_cost_pkr if config.battery_required else 0.0
            ),
            step=25_000.0,
            key="draft_quote_battery_cost",
        )
    with inverter_col:
        pv_inverter_rating = st.number_input(
            "Quoted PV inverter output (kW, 0 if unknown)",
            min_value=0.0,
            value=float(
                (config.pv_inverter_rating_kw or config.inverter_rating_kw)
                if existing_quote
                else 0.0
            ),
            step=0.5,
            key="draft_quote_inverter_size",
        )
        inverter_quote = st.number_input(
            "Separate inverter quote (PKR, 0 if included)",
            min_value=0.0,
            value=float(config.inverter_quote_pkr),
            step=25_000.0,
            key="draft_quote_inverter_cost",
        )

    architecture_col, battery_inverter_col, surge_col = st.columns(3)
    with architecture_col:
        architecture = st.selectbox(
            "Quoted architecture",
            list(SystemArchitecture),
            index=_enum_index(
                SystemArchitecture,
                config.system_architecture
                if existing_quote
                else SystemArchitecture.UNKNOWN,
            ),
            format_func=lambda value: value.value,
            key="draft_quote_architecture",
        )
    with battery_inverter_col:
        battery_inverter_rating = st.number_input(
            "Quoted battery inverter output (kW, 0 if absent/unknown)",
            min_value=0.0,
            value=float(
                config.battery_inverter_continuous_kw if existing_quote else 0.0
            ),
            step=0.5,
            key="draft_quote_battery_inverter_size",
        )
    with surge_col:
        quoted_surge = st.number_input(
            "Quoted inverter surge output (kW, 0 if unknown)",
            min_value=0.0,
            value=float(config.inverter_surge_rating_kw if existing_quote else 0.0),
            step=0.5,
            key="draft_quote_inverter_surge",
        )

    panel_col, generation_col = st.columns(2)
    with panel_col:
        panel_wattage = st.number_input(
            "Panel wattage (W)",
            min_value=0.0,
            value=float(config.quote_panel_wattage),
            step=5.0,
            key="draft_quote_panel_wattage",
        )
        panel_quantity = st.number_input(
            "Panel quantity",
            min_value=0,
            value=int(config.quote_panel_quantity),
            step=1,
            key="draft_quote_panel_quantity",
        )
    with generation_col:
        expected_generation = st.number_input(
            "Installer-stated annual generation (kWh, 0 if absent)",
            min_value=0.0,
            value=float(config.quote_expected_generation_kwh),
            step=100.0,
            key="draft_quote_generation",
        )
        included = st.multiselect(
            "Included quote components",
            (*REQUIRED_QUOTE_COMPONENTS, "PV inverter", "Battery inverter"),
            default=list(config.quote_included_components),
            key="draft_quote_components",
        )

    with st.expander("Equipment, warranty, and service details"):
        st.caption(
            "Optional itemised charges are added once to the total quotation. "
            "Leave a field at zero when it is already included elsewhere."
        )
        scope = st.columns(4)
        with scope[0]:
            structures_cost = st.number_input(
                "Structures (PKR)",
                min_value=0.0,
                value=float(config.quote_structures_pkr),
                key="draft_quote_structures_cost",
            )
            monitoring_cost = st.number_input(
                "Monitoring (PKR)",
                min_value=0.0,
                value=float(config.quote_monitoring_pkr),
                key="draft_quote_monitoring_cost",
            )
        with scope[1]:
            installation_cost = st.number_input(
                "Installation (PKR)",
                min_value=0.0,
                value=float(config.quote_installation_pkr),
                key="draft_quote_installation_cost",
            )
            taxes_cost = st.number_input(
                "Taxes (PKR)",
                min_value=0.0,
                value=float(config.quote_taxes_pkr),
                key="draft_quote_taxes_cost",
            )
        with scope[2]:
            protections_cost = st.number_input(
                "Protections (PKR)",
                min_value=0.0,
                value=float(config.quote_protections_pkr),
                key="draft_quote_protections_cost",
            )
            warranty_cost = st.number_input(
                "Warranty charges (PKR)",
                min_value=0.0,
                value=float(config.quote_warranty_pkr),
                key="draft_quote_warranty_cost",
            )
        with scope[3]:
            other_cost = st.number_input(
                "Other charges (PKR)",
                min_value=0.0,
                value=float(config.quote_other_charges_pkr),
                key="draft_quote_other_cost",
            )
        brands = st.columns(3)
        with brands[0]:
            panel_brand = st.text_input(
                "Panel brand / model",
                value=config.quote_panel_brand,
                key="draft_quote_panel_brand",
            )
        with brands[1]:
            inverter_brand = st.text_input(
                "Inverter brand / model",
                value=config.quote_inverter_brand,
                key="draft_quote_inverter_brand",
            )
        with brands[2]:
            battery_brand = st.text_input(
                "Battery brand / model",
                value=config.quote_battery_brand,
                key="draft_quote_battery_brand",
            )
        chemistry = st.text_input(
            "Battery chemistry",
            value=config.quote_battery_chemistry,
            key="draft_quote_battery_chemistry",
        )
        warranties = st.columns(3)
        with warranties[0]:
            panel_warranty = st.number_input(
                "Panel warranty (years)",
                min_value=0,
                value=int(config.quote_panel_warranty_years),
                key="draft_quote_panel_warranty",
            )
        with warranties[1]:
            inverter_warranty = st.number_input(
                "Inverter warranty (years)",
                min_value=0,
                value=int(config.quote_inverter_warranty_years),
                key="draft_quote_inverter_warranty",
            )
        with warranties[2]:
            workmanship_warranty = st.number_input(
                "Workmanship warranty (years)",
                min_value=0,
                value=int(config.quote_workmanship_warranty_years),
                key="draft_quote_workmanship_warranty",
            )
        after_sales = st.text_area(
            "After-sales service commitment",
            value=config.quote_after_sales_note,
            key="draft_quote_after_sales",
        )
    return {
        "selected_system_size_kw": float(solar_size),
        "solar_quote_pkr": float(solar_quote),
        "battery_size_kwh": float(battery_size),
        "battery_total_cost_pkr": float(battery_quote),
        "inverter_rating_kw": float(max(pv_inverter_rating, battery_inverter_rating)),
        "inverter_surge_rating_kw": float(quoted_surge),
        "pv_inverter_rating_kw": float(pv_inverter_rating),
        "battery_inverter_continuous_kw": float(battery_inverter_rating),
        "battery_inverter_surge_kw": float(quoted_surge),
        "system_architecture": architecture,
        "inverter_quote_pkr": float(inverter_quote),
        "quote_panel_wattage": float(panel_wattage),
        "quote_panel_quantity": int(panel_quantity),
        "quote_expected_generation_kwh": float(expected_generation),
        "quote_included_components": tuple(included),
        "quote_panel_brand": panel_brand,
        "quote_inverter_brand": inverter_brand,
        "quote_battery_brand": battery_brand,
        "quote_battery_chemistry": chemistry,
        "quote_panel_warranty_years": int(panel_warranty),
        "quote_inverter_warranty_years": int(inverter_warranty),
        "quote_workmanship_warranty_years": int(workmanship_warranty),
        "quote_after_sales_note": after_sales,
        "quote_structures_pkr": float(structures_cost),
        "quote_installation_pkr": float(installation_cost),
        "quote_protections_pkr": float(protections_cost),
        "quote_monitoring_pkr": float(monitoring_cost),
        "quote_taxes_pkr": float(taxes_cost),
        "quote_warranty_pkr": float(warranty_cost),
        "quote_other_charges_pkr": float(other_cost),
    }


def _cleared_quote_inputs() -> dict[str, object]:
    """Return neutral proposal fields for the independent recommendation path."""
    return {
        "selected_system_size_kw": 1.0,
        "solar_quote_pkr": 0.0,
        "battery_size_kwh": 0.0,
        "battery_total_cost_pkr": 0.0,
        # These legacy fields are validated before the recommendation engine
        # derives its own candidate inverter sizes. Keep safe non-quote seed
        # values here; zero would reject an otherwise valid recommendation.
        "inverter_rating_kw": 5.0,
        "inverter_surge_rating_kw": 7.5,
        "pv_inverter_rating_kw": 0.0,
        "battery_inverter_continuous_kw": 0.0,
        "battery_inverter_surge_kw": 0.0,
        "system_architecture": SystemArchitecture.SOLAR_ONLY,
        "inverter_quote_pkr": 0.0,
        "quote_panel_wattage": 0.0,
        "quote_panel_quantity": 0,
        "quote_expected_generation_kwh": 0.0,
        "quote_included_components": (),
        "quote_panel_brand": "",
        "quote_inverter_brand": "",
        "quote_battery_brand": "",
        "quote_battery_chemistry": "",
        "quote_panel_warranty_years": 0,
        "quote_inverter_warranty_years": 0,
        "quote_workmanship_warranty_years": 0,
        "quote_after_sales_note": "",
        "quote_structures_pkr": 0.0,
        "quote_installation_pkr": 0.0,
        "quote_protections_pkr": 0.0,
        "quote_monitoring_pkr": 0.0,
        "quote_taxes_pkr": 0.0,
        "quote_warranty_pkr": 0.0,
        "quote_other_charges_pkr": 0.0,
    }


def _monthly_inputs(config, estimate_mode, customer):
    if estimate_mode == EstimateMode.QUICK:
        average = st.number_input(
            "Average monthly electricity use (kWh)",
            min_value=1.0,
            value=float(config.average_monthly_consumption_kwh),
            step=25.0,
            key="draft_average_monthly",
        )
        return (
            seasonal_values(customer.value, float(average)),
            "Average monthly estimate",
        )

    st.caption(
        "Enter twelve bill readings or apply a validated CSV. Values do not "
        "change the calculated result until you press Calculate my decision."
    )
    uploaded = st.file_uploader(
        "Monthly electricity CSV",
        type=["csv"],
        key="draft_monthly_csv",
    )
    applied_values = None
    applied_source = None
    if uploaded is not None:
        validation = validate_monthly_csv(uploaded.getvalue())
        for warning in validation.warnings:
            st.warning(warning)
        for error in validation.errors:
            st.error(error)
        if validation.valid and st.button(
            "Apply validated CSV",
            key="apply_monthly_upload",
        ):
            applied_values = validation.values_kwh
            applied_source = f"Validated twelve-month CSV: {uploaded.name}"
    columns = st.columns(4)
    values: list[float] = []
    for index, month in enumerate(MONTH_NAMES):
        with columns[index % 4]:
            values.append(
                st.number_input(
                    f"{month} (kWh)",
                    min_value=0.0,
                    value=float(config.monthly_consumption_kwh[index]),
                    step=10.0,
                    key=f"draft_month_{index}",
                )
            )
    st.download_button(
        "Download CSV template",
        monthly_template_csv(),
        "greeninvest_monthly_consumption_template.csv",
        "text/csv",
        key="monthly_template_download",
    )
    return (
        applied_values or tuple(values),
        applied_source or "Twelve monthly bill readings",
    )


def _starter_appliances() -> tuple[ApplianceEntry, ...]:
    return (
        ApplianceEntry(
            appliance_id="starter-lights",
            category="Lighting",
            name="LED lights",
            quantity=8,
            running_power_w_each=12,
            starting_power_w_each=12,
            hours_per_day=6,
            days_per_week=7,
            maximum_simultaneous_quantity=6,
            simultaneity_group="Lighting",
            included_in_backup=True,
            backup_priority="Essential",
        ),
        ApplianceEntry(
            appliance_id="starter-fans",
            category="Cooling",
            name="Ceiling fans",
            quantity=4,
            running_power_w_each=75,
            starting_power_w_each=100,
            hours_per_day=8,
            days_per_week=7,
            maximum_simultaneous_quantity=3,
            simultaneity_group="Cooling",
            included_in_backup=True,
            backup_priority="Essential",
        ),
        ApplianceEntry(
            appliance_id="starter-fridge",
            category="Refrigeration",
            name="Refrigerator",
            quantity=1,
            running_power_w_each=180,
            starting_power_w_each=900,
            hours_per_day=10,
            days_per_week=7,
            maximum_simultaneous_quantity=1,
            simultaneity_group="Refrigeration",
            included_in_backup=True,
            backup_priority="Essential",
        ),
    )


def _months_text(months: tuple[int, ...]) -> str:
    return ",".join(str(month) for month in months)


def _parse_months(value: object) -> tuple[int, ...]:
    if pd.isna(value):
        return ()
    text = str(value).strip()
    if not text:
        return ()
    try:
        return tuple(
            sorted(
                {
                    int(item.strip())
                    for item in text.replace(";", ",").split(",")
                    if item.strip()
                }
            )
        )
    except ValueError:
        return ()


def _editor_number(row: pd.Series, column: str, default: float) -> float:
    value = row.get(column, default)
    if value is None or pd.isna(value) or str(value).strip() == "":
        return default
    return float(value)


def _editor_bool(row: pd.Series, column: str) -> bool:
    value = row.get(column, False)
    if value is None or pd.isna(value):
        return False
    return bool(value)


def _editor_text(row: pd.Series, column: str, default: str = "") -> str:
    value = row.get(column, default)
    if value is None or pd.isna(value):
        return default
    return str(value).strip()


_APPLIANCE_EDITOR_COLUMNS = (
    "Current qty",
    "Future additional qty",
    "Backup",
    "Category",
    "Appliance",
    "Max at once",
    "Max starting at once",
    "Running W each",
    "Starting W each",
    "Hours/day",
    "Days/week",
    "Active months",
    "Day %",
    "Evening %",
    "Overnight %",
    "Simultaneity group",
    "Future start year",
    "Backup priority",
    "Notes",
)


def _permanent_appliance_id(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"greeninvest-appliance:{value}"))


def _entries_to_rows(entries: tuple[ApplianceEntry, ...]) -> list[dict[str, object]]:
    """Convert applied entries to editor rows with permanent UUID identities."""
    return [
        {
            "__id": _permanent_appliance_id(entry.appliance_id),
            "Current qty": entry.effective_current_quantity,
            "Future additional qty": entry.effective_future_additional_quantity,
            "Backup": entry.included_in_backup,
            "Category": entry.category,
            "Appliance": entry.name,
            "Max at once": entry.maximum_simultaneous_quantity,
            "Max starting at once": entry.maximum_simultaneous_starting_quantity,
            "Running W each": entry.running_power_w_each,
            "Starting W each": entry.starting_power_w_each,
            "Hours/day": entry.hours_per_day,
            "Days/week": entry.days_per_week,
            "Active months": _months_text(entry.active_months),
            "Day %": entry.daytime_fraction * 100,
            "Evening %": entry.evening_fraction * 100,
            "Overnight %": entry.overnight_fraction * 100,
            # Blank is meaningful: it makes this appliance independent. Only
            # an explicit shared label creates mutual exclusion.
            "Simultaneity group": entry.simultaneity_group,
            "Future start year": entry.future_start_year or 1,
            "Backup priority": entry.backup_priority,
            "Notes": entry.notes,
        }
        for entry in entries
    ]


def _normalise_editor_rows(frame: pd.DataFrame) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for record in frame.to_dict(orient="records"):
        raw_id = record.get("__id")
        record["__id"] = (
            _permanent_appliance_id(str(raw_id))
            if raw_id is not None and not pd.isna(raw_id) and str(raw_id).strip()
            else str(uuid.uuid4())
        )
        for nullable_column in ("Max at once", "Max starting at once"):
            value = record.get(nullable_column)
            if value is None or pd.isna(value):
                record[nullable_column] = None
        rows.append(record)
    return rows


def _row_number(
    row: pd.Series,
    *,
    row_label: str,
    column: str,
    default: float,
    errors: list[str],
) -> float:
    try:
        return _editor_number(row, column, default)
    except (TypeError, ValueError):
        errors.append(f"{row_label} — {column}: enter a valid number.")
        return default


def _parse_editor_rows(
    edited: pd.DataFrame,
) -> tuple[tuple[ApplianceEntry, ...], tuple[str, ...]]:
    """Parse the buffer without mutating it; errors identify the exact cell."""
    parsed: list[ApplianceEntry] = []
    errors: list[str] = []
    for index, row in edited.reset_index(drop=True).iterrows():
        name = _editor_text(row, "Appliance")
        row_label = f"Row {index + 1}" + (f" ({name})" if name else "")
        if not name:
            errors.append(f"{row_label} — Appliance: enter a name.")
            continue
        raw_id = row.get("__id")
        if raw_id is None or pd.isna(raw_id) or not str(raw_id).strip():
            errors.append(f"{row_label} — internal ID: add the row again.")
            continue
        appliance_id = _permanent_appliance_id(str(raw_id).strip())
        current_value = _row_number(
            row,
            row_label=row_label,
            column="Current qty",
            default=0,
            errors=errors,
        )
        future_value = _row_number(
            row,
            row_label=row_label,
            column="Future additional qty",
            default=0,
            errors=errors,
        )
        for column, value in (
            ("Current qty", current_value),
            ("Future additional qty", future_value),
        ):
            if value < 0 or not math.isclose(value, round(value), abs_tol=1e-9):
                errors.append(
                    f"{row_label} — {column}: enter a non-negative whole number."
                )
        maximum_raw = row.get("Max at once")
        maximum: int | None
        if maximum_raw is None or pd.isna(maximum_raw) or not str(maximum_raw).strip():
            maximum = None
        else:
            try:
                maximum_value = float(maximum_raw)
                if maximum_value < 0 or not math.isclose(
                    maximum_value,
                    round(maximum_value),
                    abs_tol=1e-9,
                ):
                    raise ValueError
                maximum = int(maximum_value)
            except (TypeError, ValueError):
                errors.append(
                    f"{row_label} — Max at once: enter a whole number or leave blank."
                )
                maximum = None
        starting_raw = row.get("Max starting at once")
        maximum_starting: int | None
        if (
            starting_raw is None
            or pd.isna(starting_raw)
            or not str(starting_raw).strip()
        ):
            maximum_starting = None
        else:
            try:
                maximum_starting_value = float(starting_raw)
                if maximum_starting_value < 0 or not math.isclose(
                    maximum_starting_value,
                    round(maximum_starting_value),
                    abs_tol=1e-9,
                ):
                    raise ValueError
                maximum_starting = int(maximum_starting_value)
            except (TypeError, ValueError):
                errors.append(
                    f"{row_label} — Max starting at once: enter a whole number or leave blank."
                )
                maximum_starting = None
        current_quantity = int(current_value)
        future_quantity = int(future_value)
        total_quantity = max(1, current_quantity + future_quantity)
        future = future_quantity > 0
        future_start_value = _row_number(
            row,
            row_label=row_label,
            column="Future start year",
            default=1,
            errors=errors,
        )
        if future and (
            future_start_value < 1
            or not math.isclose(
                future_start_value,
                round(future_start_value),
                abs_tol=1e-9,
            )
        ):
            errors.append(
                f"{row_label} — Future start year: enter a whole year of 1 or more."
            )
        parsed.append(
            ApplianceEntry(
                appliance_id=appliance_id,
                category=_editor_text(row, "Category", "Miscellaneous")
                or "Miscellaneous",
                name=name,
                quantity=total_quantity,
                running_power_w_each=_row_number(
                    row,
                    row_label=row_label,
                    column="Running W each",
                    default=0,
                    errors=errors,
                ),
                starting_power_w_each=_row_number(
                    row,
                    row_label=row_label,
                    column="Starting W each",
                    default=0,
                    errors=errors,
                ),
                hours_per_day=_row_number(
                    row,
                    row_label=row_label,
                    column="Hours/day",
                    default=0,
                    errors=errors,
                ),
                days_per_week=_row_number(
                    row,
                    row_label=row_label,
                    column="Days/week",
                    default=0,
                    errors=errors,
                ),
                active_months=_parse_months(row.get("Active months", "")),
                daytime_fraction=_row_number(
                    row,
                    row_label=row_label,
                    column="Day %",
                    default=0,
                    errors=errors,
                )
                / 100,
                evening_fraction=_row_number(
                    row,
                    row_label=row_label,
                    column="Evening %",
                    default=0,
                    errors=errors,
                )
                / 100,
                overnight_fraction=_row_number(
                    row,
                    row_label=row_label,
                    column="Overnight %",
                    default=0,
                    errors=errors,
                )
                / 100,
                simultaneity_group=_editor_text(row, "Simultaneity group", ""),
                maximum_simultaneous_quantity=maximum,
                included_in_current_use=current_quantity > 0,
                included_in_future_use=future,
                included_in_backup=_editor_bool(row, "Backup"),
                future_start_year=(int(future_start_value) if future else None),
                backup_priority=_editor_text(
                    row,
                    "Backup priority",
                    "Optional",
                ),
                notes=_editor_text(row, "Notes"),
                current_quantity=current_quantity,
                future_additional_quantity=future_quantity,
                maximum_simultaneous_starting_quantity=maximum_starting,
            )
        )
    return tuple(parsed), tuple(dict.fromkeys(errors))


def _label_load_errors(
    entries: tuple[ApplianceEntry, ...],
    errors: tuple[str, ...],
) -> tuple[str, ...]:
    field_terms = (
        ("maximum simultaneous", "Max at once"),
        ("current quantity", "Current qty"),
        ("future additional quantity", "Future additional qty"),
        ("running power", "Running W each"),
        ("starting power", "Starting W each"),
        ("hours per day", "Hours/day"),
        ("days per week", "Days/week"),
        ("active months", "Active months"),
        ("daytime, evening", "Day % / Evening % / Overnight %"),
        ("time-of-use", "Day % / Evening % / Overnight %"),
        ("future start year", "Future start year"),
        ("appliance id", "Internal row identity"),
    )
    labelled: list[str] = []
    for error in errors:
        matching_index = next(
            (
                index
                for index, entry in enumerate(entries, start=1)
                if error.casefold().startswith(f"{entry.name}:".casefold())
            ),
            None,
        )
        field = next(
            (label for term, label in field_terms if term in error.casefold()),
            "Appliance details",
        )
        if matching_index is None:
            labelled.append(error)
        else:
            message = error.split(":", 1)[-1].strip()
            labelled.append(
                f"Row {matching_index} ({entries[matching_index - 1].name}) — "
                f"{field}: {message}"
            )
    return tuple(labelled)


def _initialise_appliance_editor(config) -> None:
    if st.session_state.get("appliance_editor_initialized", False):
        return
    entries = config.appliance_entries or _starter_appliances()
    rows = _entries_to_rows(entries)
    st.session_state.appliance_editor_rows = rows
    st.session_state.appliance_editor_base_rows = rows
    st.session_state.appliance_editor_initialized = True
    st.session_state.appliance_editor_dirty = tuple(entries) != tuple(
        config.appliance_entries
    )
    st.session_state.appliance_editor_errors = ()
    st.session_state.appliance_editor_revision = int(
        st.session_state.get("appliance_editor_revision", 0)
    )
    st.session_state.appliance_editor_future_priority = config.future_load_priority


def _applied_detailed_summary(config):
    if not config.appliance_entries:
        return None
    try:
        return build_detailed_load_profile(config.appliance_entries)
    except LoadProfileValidationError:
        return None


@st.fragment
def _appliance_inputs(config):
    st.markdown('<div id="appliance-editor-anchor"></div>', unsafe_allow_html=True)
    if st.session_state.pop("appliance_editor_restore_view", False):
        st.iframe(
            """
            <script>
            const target = window.parent.document.getElementById("appliance-editor-anchor");
            if (target) target.scrollIntoView({behavior: "instant", block: "start"});
            </script>
            """,
            height=1,
            tab_index=-1,
        )
    _initialise_appliance_editor(config)
    st.markdown("#### Detailed appliance analysis")
    st.caption(
        "Edit as many cells as needed, then apply once. Editing stays in this "
        "buffer and does not run the solar or financial analysis."
    )

    revision = int(st.session_state.appliance_editor_revision)
    base_rows = list(st.session_state.appliance_editor_base_rows)
    widget_key = f"appliance_editor_widget_{revision}"
    if widget_key not in st.session_state:
        # The editor widget is removed while another workspace is open. Rebase
        # from the independently persisted buffer when the user returns.
        base_rows = list(st.session_state.appliance_editor_rows)
        st.session_state.appliance_editor_base_rows = base_rows
    edited = st.data_editor(
        pd.DataFrame(base_rows),
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        key=widget_key,
        disabled=["Backup"],
        column_config={
            "Current qty": st.column_config.NumberColumn(
                "Current qty", min_value=0, step=1
            ),
            "Future additional qty": st.column_config.NumberColumn(
                "Future additional qty", min_value=0, step=1
            ),
            "Backup": st.column_config.CheckboxColumn("Backup"),
            "Max at once": st.column_config.NumberColumn(
                "Max at once", min_value=0, step=1
            ),
            "Max starting at once": st.column_config.NumberColumn(
                "Max starting at once", min_value=0, step=1
            ),
            "Running W each": st.column_config.NumberColumn(
                "Running W each", min_value=0.0
            ),
            "Starting W each": st.column_config.NumberColumn(
                "Starting W each", min_value=0.0
            ),
            "Hours/day": st.column_config.NumberColumn(
                "Hours/day", min_value=0.0, max_value=24.0
            ),
            "Days/week": st.column_config.NumberColumn(
                "Days/week", min_value=0.0, max_value=7.0
            ),
            "Day %": st.column_config.NumberColumn(
                "Day %", min_value=0.0, max_value=100.0
            ),
            "Evening %": st.column_config.NumberColumn(
                "Evening %", min_value=0.0, max_value=100.0
            ),
            "Overnight %": st.column_config.NumberColumn(
                "Overnight %", min_value=0.0, max_value=100.0
            ),
        },
        column_order=list(_APPLIANCE_EDITOR_COLUMNS),
    )
    current_rows = _normalise_editor_rows(edited)
    current_ids = tuple(str(row["__id"]) for row in current_rows)
    base_ids = tuple(str(row["__id"]) for row in base_rows)
    structural_change = current_ids != base_ids

    if current_rows:
        st.caption(
            "Outage-backup selection · choose the appliances the battery must "
            "keep running. The table's Backup column mirrors these controls."
        )
        backup_columns = st.columns(2)
        backup_changed = False
        for index, row in enumerate(current_rows):
            appliance_name = str(row.get("Appliance") or "Unnamed appliance")
            current_backup = _editor_bool(row, "Backup")
            selected_backup = backup_columns[index % 2].checkbox(
                f"Include {appliance_name} (row {index + 1}) in outage backup",
                value=current_backup,
                key=(f"appliance_editor_backup_{revision}_{str(row['__id'])}"),
            )
            if bool(selected_backup) != current_backup:
                row["Backup"] = bool(selected_backup)
                backup_changed = True
        if backup_changed:
            st.session_state.appliance_editor_rows = current_rows
            st.session_state.appliance_editor_base_rows = current_rows
            st.session_state.appliance_editor_revision = revision + 1
            st.session_state.appliance_editor_dirty = True
            st.session_state.appliance_editor_restore_view = True
            st.rerun()

    st.session_state.appliance_editor_rows = current_rows
    future_priority = st.selectbox(
        "Future-load priority",
        FUTURE_LOAD_PRIORITIES,
        key="appliance_editor_future_priority",
        help=(
            "Future additions stay outside the current bill baseline. Mandatory "
            "means the future-ready size should be treated as a requirement."
        ),
    )
    st.session_state.appliance_editor_dirty = (
        current_rows != _entries_to_rows(config.appliance_entries)
        or future_priority != config.future_load_priority
    )
    if structural_change:
        st.session_state.appliance_editor_base_rows = current_rows
        st.session_state.appliance_editor_revision = revision + 1
        st.session_state.appliance_editor_restore_view = True
        st.rerun()

    parsed_entries, parse_errors = _parse_editor_rows(pd.DataFrame(current_rows))
    preview_errors: tuple[str, ...] = parse_errors
    preview_summary = None
    if not preview_errors:
        try:
            preview_summary = build_detailed_load_profile(parsed_entries)
        except LoadProfileValidationError as exc:
            preview_errors = _label_load_errors(parsed_entries, exc.errors)

    duplicate_col, remove_col, apply_col, status_col = st.columns([1, 1, 1, 2])
    with duplicate_col:
        labels = {
            str(row["__id"]): (
                str(row.get("Appliance") or "Unnamed appliance")
                + f" · {str(row['__id'])[:8]}"
            )
            for row in current_rows
        }
        duplicate_id = st.selectbox(
            "Row to duplicate",
            tuple(labels),
            format_func=lambda item: labels[item],
            key=f"appliance_editor_duplicate_{revision}",
            disabled=not current_rows,
        )
        if st.button(
            "Duplicate row",
            key=f"appliance_editor_duplicate_button_{revision}",
            width="stretch",
            disabled=not current_rows,
        ):
            source = next(
                row for row in current_rows if str(row["__id"]) == duplicate_id
            )
            duplicate = dict(source)
            duplicate["__id"] = str(uuid.uuid4())
            duplicate["Appliance"] = f"{source.get('Appliance') or 'Appliance'} copy"
            rebased = [*current_rows, duplicate]
            st.session_state.appliance_editor_rows = rebased
            st.session_state.appliance_editor_base_rows = rebased
            st.session_state.appliance_editor_revision = revision + 1
            st.session_state.appliance_editor_dirty = True
            st.session_state.appliance_editor_restore_view = True
            st.rerun()
    with remove_col:
        remove_id = st.selectbox(
            "Row to remove",
            tuple(labels),
            format_func=lambda item: labels[item],
            key=f"appliance_editor_remove_{revision}",
            disabled=not current_rows,
        )
        if st.button(
            "Remove row",
            key=f"appliance_editor_remove_button_{revision}",
            width="stretch",
            disabled=not current_rows,
        ):
            rebased = [row for row in current_rows if str(row["__id"]) != remove_id]
            st.session_state.appliance_editor_rows = rebased
            st.session_state.appliance_editor_base_rows = rebased
            st.session_state.appliance_editor_revision = revision + 1
            st.session_state.appliance_editor_dirty = True
            st.session_state.appliance_editor_restore_view = True
            st.rerun()
    with apply_col:
        apply_clicked = st.button(
            "Apply appliance changes",
            type="primary",
            key=f"appliance_editor_apply_{revision}",
            width="stretch",
            help="Validate the whole buffer and update the draft atomically.",
        )
    with status_col:
        if st.session_state.appliance_editor_dirty:
            st.info("Editor changes are not yet applied to the draft.")
        else:
            st.success("Editor and draft are in sync.")

    if apply_clicked:
        if preview_errors:
            st.session_state.appliance_editor_errors = preview_errors
            # A button interaction can clear Streamlit's transient editor
            # delta. Rebase the complete invalid buffer before the next
            # correction so every typed cell remains authoritative.
            st.session_state.appliance_editor_base_rows = current_rows
            st.session_state.appliance_editor_revision = revision + 1
            st.session_state.appliance_editor_restore_view = True
            st.rerun()
        elif preview_summary is not None:
            updated = replace(
                st.session_state.draft_config,
                appliance_entries=parsed_entries,
                future_load_priority=future_priority,
                monthly_consumption_kwh=preview_summary.monthly_energy_kwh,
                future_monthly_consumption_kwh=(
                    preview_summary.future_monthly_energy_kwh
                ),
                critical_load_kw=preview_summary.critical_continuous_load_kw,
                critical_surge_load_kw=preview_summary.critical_surge_load_kw,
                future_connected_load_kw=preview_summary.future_connected_load_kw,
                future_maximum_simultaneous_kw=(
                    preview_summary.future_maximum_simultaneous_kw
                ),
                future_maximum_surge_kw=preview_summary.future_maximum_surge_kw,
                future_critical_load_kw=(
                    preview_summary.future_critical_continuous_load_kw
                ),
                future_critical_surge_load_kw=(
                    preview_summary.future_critical_surge_load_kw
                ),
                daytime_energy_fraction=preview_summary.daytime_energy_fraction,
                evening_energy_fraction=preview_summary.evening_energy_fraction,
                overnight_energy_fraction=preview_summary.overnight_energy_fraction,
                load_data_source=preview_summary.source,
            )
            set_draft_config(updated)
            normalised_rows = _entries_to_rows(parsed_entries)
            st.session_state.appliance_editor_rows = normalised_rows
            st.session_state.appliance_editor_base_rows = normalised_rows
            st.session_state.appliance_editor_errors = ()
            st.session_state.appliance_editor_dirty = False
            st.session_state.appliance_editor_revision = revision + 1
            st.session_state.appliance_editor_applied_notice = True
            st.session_state.appliance_editor_restore_view = True
            st.rerun()

    errors = tuple(st.session_state.appliance_editor_errors)
    if errors:
        st.error(
            "Appliance changes were not applied. Correct the highlighted row "
            "details below; every typed value remains in the editor."
        )
        for error in errors:
            st.markdown(f"- {error}")
    elif st.session_state.pop("appliance_editor_applied_notice", False):
        st.success(
            "Appliance changes were applied to the draft. Calculate when you "
            "are ready to update the result."
        )

    if preview_summary is not None:
        metrics = st.columns(5)
        metrics[0].metric(
            "Connected load", f"{preview_summary.connected_load_kw:.2f} kW"
        )
        metrics[1].metric(
            "Max simultaneous",
            f"{preview_summary.estimated_maximum_simultaneous_kw:.2f} kW",
        )
        metrics[2].metric(
            "Surge screen", f"{preview_summary.estimated_maximum_surge_kw:.2f} kW"
        )
        metrics[3].metric(
            "Current energy", f"{preview_summary.annual_energy_kwh:,.0f} kWh/y"
        )
        metrics[4].metric(
            "Future addition",
            f"{preview_summary.future_annual_energy_kwh:,.0f} kWh/y",
        )
        st.caption(
            f"Buffer preview · backup selection "
            f"{preview_summary.critical_continuous_load_kw:.2f} kW continuous / "
            f"{preview_summary.critical_surge_load_kw:.2f} kW surge · "
            f"{preview_summary.confidence}"
        )

    return (
        config.appliance_entries,
        _applied_detailed_summary(config),
        config.future_load_priority,
    )


def _render_input_studio(config, city_data: pd.DataFrame):
    section(
        "01 · Your brief",
        "Tell us what the system must achieve",
        "Choose the need, not the equipment. Technical answer fields appear only when checking a quote.",
    )
    decision_options = [
        DecisionMode.RECOMMEND_SYSTEM,
        DecisionMode.CHECK_INSTALLER_QUOTE,
    ]
    mode = st.radio(
        "What would you like to do?",
        decision_options,
        index=(
            decision_options.index(config.decision_mode)
            if config.decision_mode in decision_options
            else 0
        ),
        format_func=lambda value: value.value,
        horizontal=True,
        key="draft_decision_mode",
    )

    with st.container(border=True):
        st.markdown("#### Household or business")
        location_col, customer_col, estimate_col, goal_col = st.columns(4)
        city_names = city_data["city"].astype(str).tolist()
        with location_col:
            city = st.selectbox(
                "City",
                city_names,
                index=city_names.index(config.city),
                key="draft_city",
            )
        with customer_col:
            customer = st.selectbox(
                "Customer type",
                list(CustomerType),
                index=_enum_index(CustomerType, config.customer_type),
                format_func=lambda value: value.value,
                key="draft_customer",
            )
        with estimate_col:
            estimate_mode = st.selectbox(
                "Electricity-use input",
                list(EstimateMode),
                index=_enum_index(EstimateMode, config.estimate_mode),
                format_func=lambda value: value.value,
                key="draft_estimate_mode",
            )
        with goal_col:
            goal = st.selectbox(
                "Primary goal",
                list(PrimaryGoal),
                index=_enum_index(PrimaryGoal, config.primary_goal),
                format_func=lambda value: value.value,
                key="draft_goal",
            )

        appliance_entries = config.appliance_entries
        detailed_summary = None
        future_priority = config.future_load_priority
        use_col, bill_col, budget_col = st.columns(3)
        with use_col:
            if estimate_mode == EstimateMode.QUICK:
                monthly_values, load_source = _monthly_inputs(
                    config,
                    estimate_mode,
                    customer,
                )
            else:
                st.text_input(
                    "Electricity-use detail",
                    value="Appliance inventory below",
                    disabled=True,
                    key="draft_detailed_use_summary",
                )
                monthly_values = config.monthly_consumption_kwh
                load_source = "Detailed appliance inventory"
        with bill_col:
            current_bill = st.number_input(
                "Current average bill (PKR/month)",
                min_value=0.0,
                value=float(config.current_average_monthly_bill_pkr),
                step=1_000.0,
                key="draft_current_bill",
            )
        with budget_col:
            budget = st.number_input(
                "Maximum upfront budget (PKR)",
                min_value=0.0,
                value=float(config.budget_pkr),
                step=50_000.0,
                key="draft_budget",
            )
        if estimate_mode == EstimateMode.DETAILED:
            with st.expander(
                "Appliance, future-load, and backup inventory",
                expanded=True,
            ):
                (
                    appliance_entries,
                    detailed_summary,
                    future_priority,
                ) = _appliance_inputs(config)
                if detailed_summary is not None:
                    monthly_values = detailed_summary.monthly_energy_kwh
                    load_source = detailed_summary.source

        st.markdown("#### Post-solar bill target")
        target_cols = st.columns(5)
        (
            target_mode,
            target_average,
            reduction,
            peak,
            target_requirement,
        ) = _target_inputs(config, target_cols)

        st.markdown("#### Outage protection")
        backup_col, priority_col, hours_col, load_col, surge_col = st.columns(5)
        backup_default = config.backup_requirement_mode != RequirementMode.NOT_REQUIRED
        with backup_col:
            backup_requested = st.toggle(
                "Outage backup required",
                value=backup_default,
                key="draft_backup_requested",
            )
        with priority_col:
            backup_mode = st.selectbox(
                "Backup priority",
                (RequirementMode.PREFERENCE, RequirementMode.MANDATORY),
                index=(
                    1
                    if config.backup_requirement_mode == RequirementMode.MANDATORY
                    else 0
                ),
                format_func=lambda value: value.value.title(),
                disabled=not backup_requested,
                key="draft_backup_priority",
            )
        with hours_col:
            backup_hours = st.number_input(
                "Required hours",
                min_value=0.1,
                value=float(config.backup_hours_required),
                step=0.5,
                disabled=not backup_requested,
                key="draft_backup_hours",
            )
        with load_col:
            if estimate_mode == EstimateMode.DETAILED:
                critical_load = (
                    detailed_summary.critical_continuous_load_kw
                    if detailed_summary is not None
                    else 0.0
                )
                st.text_input(
                    "Critical running load (kW)",
                    value=f"{critical_load:.2f}",
                    disabled=True,
                    key="draft_critical_load_detailed",
                    help="Derived only from appliances marked Backup.",
                )
            else:
                critical_load = st.number_input(
                    "Critical running load (kW)",
                    min_value=0.0,
                    value=float(config.critical_load_kw),
                    step=0.1,
                    disabled=not backup_requested,
                    key="draft_critical_load",
                )
        with surge_col:
            if estimate_mode == EstimateMode.DETAILED:
                critical_surge = (
                    detailed_summary.critical_surge_load_kw
                    if detailed_summary is not None
                    else 0.0
                )
                st.text_input(
                    "Critical surge load (kW)",
                    value=f"{critical_surge:.2f}",
                    disabled=True,
                    key="draft_critical_surge_detailed",
                    help="Derived from the same backup-selected appliances.",
                )
            else:
                critical_surge = st.number_input(
                    "Critical surge load (kW)",
                    min_value=0.0,
                    value=float(config.critical_surge_load_kw),
                    step=0.1,
                    disabled=not backup_requested,
                    key="draft_critical_surge",
                )

        if mode == DecisionMode.CHECK_INSTALLER_QUOTE:
            quote_values = _quote_inputs(config)
        elif config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE:
            # A proposal is evidence for quote review only. Clear it exactly when
            # the user switches back to an independent recommendation so none of
            # the installer-entered capacity or pricing can seed that analysis.
            quote_values = _cleared_quote_inputs()
        else:
            # Preserve ordinary recommendation drafts, including first-launch
            # defaults, instead of manufacturing an unsaved change on each rerun.
            quote_values = {}

        with st.expander("Advanced assumptions"):
            profile_col, tariff_col, finance_col = st.columns(3)
            with profile_col:
                profile_options = (
                    "Mostly evening and night use",
                    "Mixed daytime and evening use",
                    "Mostly daytime use",
                    "Custom screening percentage",
                )
                if estimate_mode == EstimateMode.DETAILED:
                    load_profile = "Custom screening percentage"
                    direct_use = (
                        detailed_summary.daytime_energy_fraction * 100
                        if detailed_summary is not None
                        else config.custom_direct_use_percent
                    )
                    st.text_input(
                        "Daytime-use profile",
                        value="Derived from appliance time-of-use",
                        disabled=True,
                        key="draft_detailed_load_profile",
                    )
                    st.text_input(
                        "Direct daytime-use share",
                        value=f"{direct_use:.1f}%",
                        disabled=True,
                        key="draft_detailed_direct_use",
                    )
                else:
                    load_profile = st.selectbox(
                        "Daytime-use profile",
                        profile_options,
                        index=(profile_options.index(config.load_profile)),
                        key="draft_load_profile",
                    )
                    direct_use = st.number_input(
                        "Direct daytime-use assumption (%)",
                        min_value=0.0,
                        max_value=100.0,
                        value=float(config.custom_direct_use_percent),
                        disabled=load_profile != "Custom screening percentage",
                        key="draft_direct_use",
                    )
                export_limit = st.number_input(
                    "Maximum solar export share (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=float(config.maximum_export_percent),
                    key="draft_export_limit",
                )
                future_growth = st.number_input(
                    "Annual future-use growth after activation (%)",
                    min_value=0.0,
                    value=float(config.future_load_growth_percent),
                    step=1.0,
                    key="draft_future_growth",
                    help=(
                        "This compounds only after each future addition becomes active."
                    ),
                )
                if estimate_mode == EstimateMode.QUICK:
                    future_addition = st.number_input(
                        "Expected additional future electricity use (%)",
                        min_value=0.0,
                        value=float(config.future_additional_consumption_percent),
                        step=1.0,
                        key="draft_future_addition",
                        help=(
                            "A one-time addition applied in the selected activation "
                            "year; it is separate from annual growth."
                        ),
                    )
                    future_start_year = st.number_input(
                        "Future use starts in analysis year",
                        min_value=1,
                        max_value=40,
                        value=int(config.future_load_start_year),
                        step=1,
                        key="draft_future_start_year",
                    )
                    future_priority = st.selectbox(
                        "Future-load priority",
                        FUTURE_LOAD_PRIORITIES,
                        index=FUTURE_LOAD_PRIORITIES.index(config.future_load_priority),
                        key="draft_quick_future_priority",
                    )
                else:
                    future_addition = config.future_additional_consumption_percent
                    future_start_year = config.future_load_start_year
            with tariff_col:
                tariff_category = tariff_customer_class(customer)
                st.caption(f"{tariff_category} LESCO schedule")
                connection_load = config.connection_load_kw
                residential_phase = config.residential_connection_phase
                industrial_tou = config.industrial_time_of_use_meter
                if tariff_category == "Residential":
                    residential_phase = st.selectbox(
                        "Connection phase",
                        ("Single-phase", "Three-phase"),
                        index=(
                            1
                            if config.residential_connection_phase == "Three-phase"
                            else 0
                        ),
                        key="draft_connection_phase",
                    )
                else:
                    connection_load = st.number_input(
                        "Sanctioned / connected load (kW)",
                        min_value=0.1,
                        value=max(0.1, float(config.connection_load_kw)),
                        step=0.5,
                        key="draft_connection_load",
                    )
                    if tariff_category == "Industrial":
                        industrial_tou = st.checkbox(
                            "Time-of-use meter",
                            value=config.industrial_time_of_use_meter,
                            key="draft_industrial_tou",
                        )
                export_rate = st.number_input(
                    "Export credit (PKR/kWh)",
                    min_value=0.0,
                    value=float(config.export_rate_pkr_kwh),
                    key="draft_export_rate",
                )
                tariff_manual = st.checkbox(
                    "Rates copied from my bill",
                    value=config.tariff_manual_override,
                    key="draft_tariff_manual",
                )
                if tariff_manual:
                    import_rate = st.number_input(
                        "Import rate (PKR/kWh)",
                        min_value=0.0,
                        value=float(config.import_tariff_pkr_kwh),
                        key="draft_import_rate",
                    )
                    fixed_charge = st.number_input(
                        "Fixed monthly charge (PKR)",
                        min_value=0.0,
                        value=float(config.fixed_monthly_charge_pkr),
                        key="draft_fixed_charge",
                    )
                else:
                    import_rate = ILLUSTRATIVE_TARIFF.import_tariff_pkr_kwh
                    fixed_charge = 0.0
            with finance_col:
                purchase_mode = st.selectbox(
                    "Purchase method",
                    list(PurchaseMode),
                    index=_enum_index(
                        PurchaseMode,
                        config.financing.purchase_mode,
                    ),
                    format_func=lambda value: value.value,
                    key="draft_purchase_mode",
                )
                preset_name = st.selectbox(
                    "Financial outlook",
                    tuple(FINANCIAL_PRESETS),
                    index=tuple(FINANCIAL_PRESETS).index(config.financial_preset),
                    key="draft_financial_preset",
                )
                analysis_years = st.number_input(
                    "Analysis period (years)",
                    min_value=1,
                    max_value=40,
                    value=int(config.analysis_years),
                    key="draft_analysis_years",
                )
                budget_priority = st.selectbox(
                    "Budget priority",
                    list(RequirementMode),
                    index=_enum_index(
                        RequirementMode,
                        config.budget_requirement_mode,
                    ),
                    format_func=lambda value: (
                        "Informational"
                        if value == RequirementMode.NOT_REQUIRED
                        else value.value.title()
                    ),
                    key="draft_budget_priority",
                )
            st.caption(
                "Default equipment prices come from the validated editable "
                "catalogue. Edit the panel, battery, and inverter market curves "
                "on Methodology & Data, then recalculate."
            )

    details = city_details(city_data, city)
    preset = FINANCIAL_PRESETS[preset_name]
    backup_requirement = (
        backup_mode if backup_requested else RequirementMode.NOT_REQUIRED
    )
    if mode == DecisionMode.RECOMMEND_SYSTEM:
        battery_required = backup_requirement == RequirementMode.MANDATORY
        battery_purpose = (
            BatteryPurpose.FINANCIAL_AND_BACKUP
            if backup_requested
            else BatteryPurpose.NONE
        )
    else:
        battery_required = quote_values["battery_size_kwh"] > 0
        battery_purpose = (
            BatteryPurpose.FINANCIAL_AND_BACKUP
            if backup_requested and battery_required
            else BatteryPurpose.FINANCIAL
            if battery_required
            else BatteryPurpose.NONE
        )

    updated = replace(
        config,
        decision_mode=mode,
        city=city,
        province=str(details["province"]),
        monthly_pv_shares=details["monthly_pv_shares"],
        city_pvout_kwh_per_kw_year=details["pvout_kwh_per_kw_year"],
        city_data_file_sha256=details["city_data_file_sha256"],
        city_profile_source=details["monthly_profile_source"],
        city_profile_effective_date=details["monthly_profile_effective_date"],
        city_monthly_profile_confidence=details["monthly_profile_confidence"],
        customer_type=customer,
        estimate_mode=estimate_mode,
        monthly_consumption_kwh=tuple(float(value) for value in monthly_values),
        quick_monthly_consumption_kwh=(
            tuple(float(value) for value in monthly_values)
            if estimate_mode == EstimateMode.QUICK
            else config.quick_monthly_consumption_kwh
        ),
        appliance_entries=tuple(appliance_entries),
        future_load_priority=future_priority,
        load_data_source=load_source,
        current_average_monthly_bill_pkr=float(current_bill),
        primary_goal=goal,
        budget_pkr=float(budget),
        roof_area_m2=0.0,
        roof_requirement_mode=RequirementMode.NOT_REQUIRED,
        grid_connection_limit_kw=0.0,
        bill_target_mode=target_mode,
        bill_target_requirement_mode=target_requirement,
        target_average_monthly_bill_pkr=float(target_average),
        target_bill_reduction_percent=float(reduction),
        maximum_peak_month_bill_pkr=float(peak),
        battery_required=battery_required,
        battery_purpose=battery_purpose,
        backup_requirement_mode=backup_requirement,
        backup_hours_required=float(backup_hours),
        critical_load_kw=float(critical_load),
        critical_surge_load_kw=float(critical_surge),
        load_profile=load_profile,
        custom_direct_use_percent=float(direct_use),
        maximum_export_percent=float(export_limit),
        future_load_growth_percent=float(future_growth),
        future_additional_consumption_percent=float(future_addition),
        future_load_start_year=int(future_start_year),
        import_tariff_pkr_kwh=float(import_rate),
        export_rate_pkr_kwh=float(export_rate),
        fixed_monthly_charge_pkr=float(fixed_charge),
        tariff_manual_override=bool(tariff_manual),
        connection_load_kw=float(connection_load),
        residential_connection_phase=str(residential_phase),
        industrial_time_of_use_meter=bool(industrial_tou),
        financing=replace(config.financing, purchase_mode=purchase_mode),
        financial_preset=preset_name,
        analysis_years=int(analysis_years),
        discount_rate_percent=preset.discount_rate_percent,
        tariff_escalation_percent=preset.tariff_escalation_percent,
        export_rate_escalation_percent=preset.export_rate_escalation_percent,
        maintenance_escalation_percent=preset.maintenance_escalation_percent,
        budget_requirement_mode=budget_priority,
        commercial_solar_cost_per_kw_pkr=0.0,
        commercial_battery_cost_per_kwh_pkr=0.0,
        battery_fixed_installation_cost_pkr=0.0,
        battery_integration_cost_pkr=0.0,
        storage_inverter_cost_pkr=0.0,
        inverter_upgrade_cost_per_kw_pkr=0.0,
        **quote_values,
    )
    if updated != config:
        set_draft_config(updated)
    return updated


def _calculate_controls(city_data, cost_data) -> None:
    editor_dirty = bool(st.session_state.get("appliance_editor_dirty", False))
    if editor_dirty:
        st.warning(
            "Apply or correct the visible appliance changes before calculating. "
            "The previous applied draft will not be used silently.",
            icon=":material/warning:",
        )
    if has_unsaved_changes():
        st.info(
            "Draft changes are ready. The result below remains tied to the last "
            "successful calculation until you calculate again.",
            icon=":material/edit:",
        )
    if st.button(
        "Calculate my decision",
        type="primary",
        width="stretch",
        key="calculate_my_decision",
        disabled=editor_dirty,
    ):
        try:
            started = time.monotonic()
            with st.status(
                "Building your decision…",
                expanded=True,
            ) as status:

                def show_progress(message: str) -> None:
                    elapsed = time.monotonic() - started
                    status.write(f"{message} · {elapsed:.1f}s elapsed")

                calculate_draft(
                    city_data,
                    cost_data,
                    progress=show_progress,
                )
                elapsed = time.monotonic() - started
                status.update(
                    label=f"Decision ready in {elapsed:.1f}s",
                    state="complete",
                    expanded=False,
                )
            st.session_state.scroll_to_calculated_result = True
            st.rerun()
        except (RuntimeError, ValueError) as error:
            st.error(
                f"We could not complete "
                f"{getattr(error, 'stage', 'the calculation')}: {error}"
            )

    with st.expander("Draft and Session plans"):
        st.caption(
            "Session plans remain available in this browser session. Download the "
            "JSON file if you want to keep or transfer an exact plan."
        )
        restore_col, reset_col, save_col, library_col = st.columns(4)
        with restore_col:
            if st.button("Restore last calculated inputs", width="stretch"):
                restore_last_calculated()
                st.rerun()
        with reset_col:
            if st.button("Reset analysis to defaults", width="stretch"):
                st.session_state.reset_confirmation_pending = True
            if st.session_state.get("reset_confirmation_pending"):
                st.warning(
                    "Reset all inputs and clear the calculated result? Saved plans will remain available."
                )
                if st.button("Confirm reset", key="confirm_reset", width="stretch"):
                    reset_to_defaults(city_data, cost_data)
                    st.rerun()
        with save_col:
            plan_name = st.text_input(
                "Save exact displayed plan as",
                key="save_plan_name",
                placeholder="e.g. Home target",
            )
            if st.button("Save exact plan", width="stretch"):
                try:
                    save_named_plan(plan_name)
                    st.success("The exact displayed equipment plan was saved.")
                except ValueError as error:
                    st.warning(str(error))
        with library_col:
            saved_names = tuple(st.session_state.get("saved_plans", {}))
            if saved_names:
                selected_saved = st.selectbox(
                    "Session plan library",
                    saved_names,
                    key="saved_plan_library",
                )
                saved_record = st.session_state.saved_plans[selected_saved]
                st.caption(saved_record.kind.value)
                if st.button("Open exact saved plan", width="stretch"):
                    load_saved_plan_as_draft(selected_saved)
                    st.rerun()
                st.download_button(
                    "Download exact-plan JSON",
                    export_saved_plan_json(selected_saved).encode("utf-8"),
                    f"{selected_saved.strip().replace(' ', '_') or 'greeninvest_plan'}.json",
                    "application/json",
                    width="stretch",
                )
                if st.button(
                    "Delete saved plan",
                    width="stretch",
                    key="delete_saved_plan",
                ):
                    delete_saved_plan(selected_saved)
                    st.rerun()
            else:
                st.caption("No Session plans yet.")
        imported_file = st.file_uploader(
            "Import a GreenInvest exact-plan JSON",
            type=("json",),
            key="saved_plan_import",
        )
        if imported_file is not None:
            payload_bytes = imported_file.getvalue()
            try:
                imported_payload = json.loads(payload_bytes.decode("utf-8"))
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Evidence": "Model version",
                                "Saved": imported_payload.get("model_version", ""),
                                "Current": MODEL_VERSION,
                            },
                            {
                                "Evidence": "Catalogue file hash",
                                "Saved": imported_payload.get(
                                    "catalogue_file_sha256", ""
                                ),
                                "Current": cost_data.metadata.file_sha256,
                            },
                            {
                                "Evidence": "City-data hash",
                                "Saved": imported_payload.get(
                                    "city_data_file_sha256", ""
                                ),
                                "Current": str(city_data.attrs.get("file_sha256", "")),
                            },
                            {
                                "Evidence": "Tariff identity",
                                "Saved": imported_payload.get("tariff_version", ""),
                                "Current": st.session_state.draft_config.tariff_version,
                            },
                            {
                                "Evidence": "Assumption identity",
                                "Saved": imported_payload.get(
                                    "assumption_identity", ""
                                ),
                                "Current": configuration_hash(
                                    st.session_state.draft_config
                                ),
                            },
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )
            except (UnicodeDecodeError, json.JSONDecodeError):
                st.error("The selected file is not readable GreenInvest JSON.")
                imported_payload = None
            if imported_payload is not None:
                import_action = st.radio(
                    "How should this evidence be opened?",
                    (
                        "Open frozen historical result",
                        "Re-evaluate exact equipment using current data",
                    ),
                    key="saved_plan_import_action",
                )
                if st.button(
                    "Open imported plan",
                    width="stretch",
                    key="import_saved_plan",
                ):
                    try:
                        if import_action == "Open frozen historical result":
                            open_imported_historical_plan(payload_bytes)
                        else:
                            import_saved_plan_as_draft(payload_bytes)
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))


def _render_bill_target_result(bundle, *, diagnostic: bool = False) -> None:
    result = bundle.bill_target
    if result is None or result.target_metric is None:
        return
    title = (
        "Closest-alternative bill-target diagnosis"
        if diagnostic
        else "Bill target check"
    )
    st.markdown(f"#### {title}")
    if diagnostic:
        st.caption(
            "Comparison only — these values describe the closest non-compliant "
            "alternative and are not a recommendation."
        )
    st.caption(
        f"Evidence role: {result.evaluation_role} · exact configuration "
        f"{result.evaluation_configuration_hash[:12]}"
    )
    rows: list[dict[str, str]] = []
    if result.target_average_bill_pkr is not None:
        rows.append(
            {
                "Bill check": "Average monthly bill",
                "Target limit": format_pkr(result.target_average_bill_pkr),
                "Evaluated result": format_pkr(result.actual_average_bill_pkr),
                "Gap above target": format_pkr(result.average_gap_pkr),
                "Status": "MET" if result.average_target_met else "NOT MET",
                "Evidence period": "First-year monthly average",
            }
        )
    if result.target_peak_bill_pkr is not None:
        rows.append(
            {
                "Bill check": "Peak-month bill",
                "Target limit": format_pkr(result.target_peak_bill_pkr),
                "Evaluated result": format_pkr(result.actual_peak_bill_pkr),
                "Gap above target": format_pkr(result.peak_gap_pkr),
                "Status": "MET" if result.peak_target_met else "NOT MET",
                "Evidence period": result.peak_month or "Unavailable",
            }
        )
    st.table(pd.DataFrame(rows))
    rule = (
        "Mandatory: every active bill check must pass."
        if result.requirement_mode == BillTargetRequirementMode.MANDATORY
        else "Preference: bill checks influence ranking but do not override mandatory rules."
    )
    st.caption(rule)


def _render_result(bundle) -> None:
    st.markdown('<div id="calculated-result"></div>', unsafe_allow_html=True)
    if st.session_state.pop("scroll_to_calculated_result", False):
        st.iframe(
            """
            <script>
            const target = window.parent.document.getElementById("calculated-result");
            if (target) {
              target.scrollIntoView({behavior: "instant", block: "start"});
            }
            </script>
            """,
            height=1,
            tab_index=-1,
        )
    saved_name = st.session_state.get("active_saved_plan_name")
    section(
        "02 · Your result",
        (
            f"Saved exact plan · {saved_name}"
            if saved_name
            else "One decision for the calculated brief"
        ),
        "Alternatives and technical ledgers remain in Compare & Details.",
    )
    consumer_decision_banner(bundle.decision)

    plan = (
        bundle.selected_evaluation.plan
        if bundle.selected_evaluation is not None
        else None
    )
    if plan is None:
        st.error("NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS")
        if bundle.bill_target is not None:
            st.warning(bundle.bill_target.shortfall_message)
        for conflict in bundle.recommendations.conflict_messages[:3]:
            st.error(conflict)
        closest = bundle.plan_contract.closest_non_compliant_plan
        if closest is not None:
            st.markdown("#### Closest non-compliant alternative")
            st.caption(
                "Comparison only — this plan is not recommended and does not meet every mandatory requirement."
            )
            failed = (
                bundle.plan_contract.closest_non_compliant_evaluation.failed_mandatory_constraints
                if bundle.plan_contract.closest_non_compliant_evaluation is not None
                else ()
            )
            st.write(
                f"{closest.system_size_kw:g} kW solar + "
                f"{closest.battery_size_kwh:g} kWh battery · "
                f"failed: {', '.join(failed) or 'see detailed checks'}"
            )
            _render_bill_target_result(bundle, diagnostic=True)
        evidence_rows = []
        roles = (
            (
                "Lowest achievable first-year bill",
                bundle.recommendations.lowest_bill_plan,
            ),
            (
                "Lowest achievable peak-month bill",
                bundle.recommendations.lowest_peak_bill_plan,
            ),
            (
                "Cheapest plan meeting the bill target",
                bundle.recommendations.cheapest_bill_target_plan,
            ),
            (
                "Cheapest backup-compliant plan",
                bundle.recommendations.backup_compliant_plan,
            ),
            (
                "Best financial non-compliant alternative",
                bundle.recommendations.financial_plan,
            ),
        )
        for role, alternative in roles:
            if alternative is None:
                continue
            evidence_rows.append(
                {
                    "Comparison role": role,
                    "Equipment": (
                        f"{alternative.system_size_kw:g} kW solar + "
                        f"{alternative.battery_size_kwh:g} kWh battery"
                    ),
                    "Upfront cost": format_pkr(alternative.upfront_cost_pkr),
                    "Average bill": format_pkr(
                        alternative.first_year_bill_after_pkr / 12
                    ),
                    "NPV": format_pkr(alternative.cash_npv_pkr),
                }
            )
        if evidence_rows:
            st.dataframe(pd.DataFrame(evidence_rows), hide_index=True, width="stretch")
        additional = bundle.recommendations.additional_budget_required_pkr
        if additional is not None and additional > 0:
            st.warning(
                f"Additional budget required for the cheapest bill-target plan: {format_pkr(additional)}."
            )
    else:
        evaluation = bundle.selected_evaluation
        backup_requested = (
            bundle.config.backup_requirement_mode != RequirementMode.NOT_REQUIRED
        )
        backup_value = (
            f"{evaluation.backup.estimated_backup_hours:.1f} hours"
            if backup_requested and evaluation is not None
            else "Not requested"
        )
        metrics = (
            (
                "Estimated upfront cost",
                format_estimated_price(
                    plan.upfront_cost_pkr,
                    evaluation.price_confidence if evaluation is not None else "Low",
                ),
                (
                    f"{evaluation.price_source.value}; "
                    f"{evaluation.price_confidence.lower()} confidence"
                    if evaluation is not None
                    else "Price evidence unavailable"
                ),
                "info",
            ),
            (
                "Average bill before solar",
                format_pkr(plan.first_year_bill_before_pkr / 12),
                (
                    "Model-reconstructed baseline; entered actual: "
                    f"{format_pkr(bundle.config.current_average_monthly_bill_pkr)}"
                ),
                "info",
            ),
            (
                "Average bill after solar",
                format_pkr(plan.first_year_bill_after_pkr / 12),
                f"{plan.bill_offset_percent:.1f}% modelled bill reduction",
                "good",
            ),
            (
                "Annual grid purchases",
                format_energy(plan.first_year_grid_import_kwh),
                f"{plan.grid_dependence_percent:.1f}% of annual demand",
                "warning" if plan.grid_dependence_percent > 50 else "info",
            ),
            (
                "Simple payback",
                format_years(plan.simple_payback_years),
                "Discounted lifecycle evidence is in Details",
                "good" if plan.cash_npv_pkr >= 0 else "risk",
            ),
            (
                "Backup duration",
                backup_value,
                (
                    f"Target: {bundle.config.backup_hours_required:g} hours"
                    if backup_requested
                    else "Add a backup target in the My Decision form"
                ),
                "good"
                if backup_requested
                and evaluation is not None
                and evaluation.constraints.backup_hours_met
                else "warning"
                if backup_requested
                else "info",
            ),
            (
                "Cash NPV",
                format_pkr(plan.cash_npv_pkr),
                "Discounted lifecycle value",
                "good" if plan.cash_npv_pkr >= 0 else "risk",
            ),
            (
                "IRR",
                (
                    "Ambiguous"
                    if plan.irr_is_ambiguous
                    else f"{plan.irr_percent:.1f}%"
                    if plan.irr_percent is not None
                    else "Not available"
                ),
                (
                    "Use NPV as the primary metric"
                    if plan.irr_is_ambiguous
                    else "Lifecycle cash return estimate"
                ),
                "warning" if plan.irr_is_ambiguous else "info",
            ),
            (
                "Equipment identity",
                f"{plan.system_size_kw:g} kW + {plan.battery_size_kwh:g} kWh",
                (
                    f"{plan.system_architecture.value}; PV inverter "
                    f"{plan.pv_inverter_rating_kw:g} kW"
                ),
                "info",
            ),
        )
        columns = st.columns(3)
        for index, item in enumerate(metrics):
            with columns[index % 3]:
                metric_card(*item)
        _render_bill_target_result(bundle)
        if bundle.recommendations.preferences_active:
            if bundle.recommendations.preferences_met_by_primary:
                st.success("Preferences met by the primary recommendation.")
            elif bundle.recommendations.preference_tradeoff_required:
                st.warning(
                    "Trade-off required: no evaluated mandatory-compliant plan "
                    "meets every preference. Unmet preferences: "
                    + ", ".join(bundle.recommendations.unmet_primary_preferences)
                    + "."
                )
            financial_alternative = bundle.recommendations.financial_plan
            if financial_alternative is not None:
                impact = plan.cash_npv_pkr - financial_alternative.cash_npv_pkr
                st.caption(
                    "Financial impact of respecting the active preferences: "
                    f"{format_pkr(impact)} NPV versus the unconstrained financial option."
                )
        if plan.irr_is_ambiguous:
            st.warning(plan.irr_warning)

        if (
            bundle.config.estimate_mode == EstimateMode.DETAILED
            and bundle.load_profile_summary is not None
        ):
            appliance_count = len(bundle.config.appliance_entries)
            st.caption(
                f"Calculated from {appliance_count} applied "
                f"{'appliance' if appliance_count == 1 else 'appliances'} · "
                f"{bundle.load_profile_summary.annual_energy_kwh:,.0f} "
                "kWh/year current use · "
                "Detailed inventory is authoritative for this result."
            )

        if evaluation is not None and evaluation.price_evidence:
            pricing_labels = {
                "USER_QUOTATION": "Your quotation",
                "EXACT_REFERENCE": "Exact default reference",
                "INTERPOLATED_REFERENCE": "Interpolated default reference",
                "EXTRAPOLATED_REFERENCE": "Extrapolated market estimate",
                "MARKET_RATE": "Editable market rate",
                "DERIVED_REFERENCE": "Derived balance-of-system estimate",
                "COMMERCIAL_ESTIMATE": "Provisional default estimate",
                "UNPRICED": "Unpriced",
                "included_in_quotation": "Included in your quotation",
                "not_applicable": "Not applicable",
            }
            with st.expander("Price evidence for this plan"):
                st.caption(
                    "Low-confidence default estimates use a ±10% screening band. "
                    "This is not a statistical confidence interval."
                )
                for evidence in evaluation.price_evidence:
                    component = evidence.equipment_type.replace("_", " ").title()
                    basis = pricing_labels.get(
                        evidence.pricing_method,
                        evidence.pricing_method.replace("_", " ").title(),
                    )
                    displayed = (
                        format_estimated_price(
                            evidence.total_price_pkr,
                            evidence.confidence,
                        )
                        if evidence.total_price_pkr is not None
                        else "Unpriced"
                    )
                    date_label = (
                        evidence.effective_date.isoformat()
                        if evidence.effective_date is not None
                        else "Not applicable"
                    )
                    st.markdown(
                        f"**{component}:** {displayed} · {basis} · "
                        f"{evidence.confidence} confidence · {date_label}"
                    )

        bill_tab, energy_tab = st.tabs(("Monthly bills", "Energy balance"))
        with bill_tab:
            st.plotly_chart(
                monthly_bill_chart(plan),
                width="stretch",
                config={"displayModeBar": False, "responsive": True},
                key="decision_monthly_bill_chart",
            )
            chart_summary(
                f"The estimated annual grid bill changes from "
                f"{format_pkr(plan.first_year_bill_before_pkr)} to "
                f"{format_pkr(plan.first_year_bill_after_pkr)}."
            )
        with energy_tab:
            st.plotly_chart(
                selected_plan_energy_chart(plan),
                width="stretch",
                config={"displayModeBar": False, "responsive": True},
                key="decision_energy_chart",
            )
            chart_summary(
                f"The recommended plan supplies "
                f"{plan.solar_fraction_percent:.1f}% of annual demand; "
                f"{plan.first_year_grid_import_kwh:,.0f} kWh remains grid supplied."
            )

    section(
        "03 · Decision checks",
        "Plain-language verdicts for each part",
        "Every check states what it means, the evidence, what to do, and what could change it.",
    )
    verdicts = bundle.decision.individual_verdicts
    for start in range(0, len(verdicts), 2):
        columns = st.columns(2)
        for column, verdict in zip(columns, verdicts[start : start + 2], strict=False):
            with column:
                component_verdict_card(verdict)

    reasons_col, steps_col = st.columns(2)
    with reasons_col:
        st.markdown("#### Why this decision")
        for reason in bundle.decision.main_reasons:
            st.markdown(f"- {reason}")
    with steps_col:
        st.markdown("#### Next steps")
        for action in dict.fromkeys(
            bundle.decision.consumer_decision.next_steps
            if bundle.decision.consumer_decision is not None
            else [bundle.decision.recommended_action]
            + bundle.decision.recommended_actions
        ):
            st.markdown(f"- {action}")

    reconciliation = bundle.bill_reconciliation
    if reconciliation is not None:
        st.markdown("#### Bill baseline check")
        bill_columns = st.columns(3)
        bill_metrics = (
            (
                "Actual bill entered",
                format_pkr(reconciliation.actual_bill_entered_pkr),
                "Consumer-provided monthly benchmark",
            ),
            (
                "Model-reconstructed bill",
                format_pkr(reconciliation.model_reconstructed_bill_pkr),
                "Tariff-derived monthly baseline",
            ),
            (
                "Reconstruction difference",
                format_pkr(reconciliation.bill_reconstruction_gap_pkr),
                f"{reconciliation.bill_reconstruction_gap_percent:+.1f}% of entered bill",
            ),
        )
        for column, bill_item in zip(bill_columns, bill_metrics, strict=True):
            with column:
                metric_card(
                    *bill_item,
                    "warning" if reconciliation.material_gap else "good",
                )
        if reconciliation.material_gap:
            st.warning(reconciliation.warning, icon=":material/warning:")

    if plan is not None:
        with st.expander("Advanced result snapshot"):
            detail_cols = st.columns(4)
            details = (
                ("Cash NPV", format_pkr(plan.cash_npv_pkr), "Discounted value"),
                (
                    "Export share",
                    f"{plan.export_share_percent:.1f}%",
                    "Share of solar exported",
                ),
                (
                    "Grid dependence",
                    f"{plan.grid_dependence_percent:.1f}%",
                    "Share of load bought from grid",
                ),
                (
                    "Confidence",
                    bundle.decision.confidence_level,
                    "Limited by weakest evidence",
                ),
            )
            for column, detail in zip(detail_cols, details, strict=True):
                with column:
                    metric_card(*detail, "info")


def _render_imported_historical_plan(payload: dict) -> None:
    plan = dict(payload.get("exact_plan") or {})
    integrity_status = str(
        payload.get("integrity_status") or UNVERIFIED_HISTORICAL_RECORD
    )
    integrity_errors = tuple(payload.get("integrity_errors") or ())
    section(
        "Imported historical evidence",
        str(payload.get("name") or "Saved exact plan"),
        "Frozen values from the saved calculation; no current model, tariff, city, or catalogue data has been applied.",
    )
    if integrity_status == VERIFIED_FROZEN_CALCULATION:
        st.success(
            "Verified frozen calculation · stored hashes and internal energy, "
            "billing, and component-cost ledgers reconcile."
        )
        st.warning(
            "Historical result — preserved exactly. This is not a new recommendation."
        )
    else:
        st.error(UNVERIFIED_HISTORICAL_RECORD)
        st.caption(
            "The frozen values may be inspected or re-evaluated with current data, "
            "but they are not presented as a verified historical calculation."
        )
        for error in integrity_errors:
            st.write(f"- {error}")
    metrics = (
        ("Solar", f"{float(plan.get('system_size_kw', 0)):g} kW", "Saved equipment"),
        (
            "Battery",
            f"{float(plan.get('battery_size_kwh', 0)):g} kWh",
            "Saved equipment",
        ),
        (
            "Upfront cost",
            format_pkr(float(plan.get("upfront_cost_pkr", 0))),
            "Saved cost ledger",
        ),
        (
            "Average bill after solar",
            format_pkr(float(plan.get("first_year_bill_after_pkr", 0)) / 12),
            "Saved first-year result",
        ),
        (
            "Cash NPV",
            format_pkr(float(plan.get("cash_npv_pkr", 0))),
            "Saved financial result",
        ),
        (
            "Simple payback",
            format_years(float(plan.get("simple_payback_years", math.inf))),
            "Saved financial result",
        ),
    )
    columns = st.columns(3)
    for index, metric in enumerate(metrics):
        with columns[index % 3]:
            metric_card(*metric, "info")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Evidence": "Calculation identity",
                    "Saved value": payload.get("calculation_identity", ""),
                },
                {
                    "Evidence": "Calculated",
                    "Saved value": payload.get("calculation_timestamp", ""),
                },
                {
                    "Evidence": "Model version",
                    "Saved value": payload.get("model_version", ""),
                },
                {
                    "Evidence": "Catalogue hash",
                    "Saved value": payload.get("catalogue_file_sha256", ""),
                },
                {
                    "Evidence": "City-data hash",
                    "Saved value": payload.get("city_data_file_sha256", ""),
                },
                {
                    "Evidence": "Tariff",
                    "Saved value": payload.get("tariff_version", ""),
                },
                {
                    "Evidence": "Load-profile hash",
                    "Saved value": payload.get("load_profile_hash", ""),
                },
                {
                    "Evidence": "Result hash",
                    "Saved value": payload.get("result_hash", ""),
                },
                {
                    "Evidence": "Record integrity hash",
                    "Saved value": payload.get("record_integrity_hash", ""),
                },
                {
                    "Evidence": "Integrity status",
                    "Saved value": integrity_status,
                },
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    recheck_col, close_col = st.columns(2)
    with recheck_col:
        if st.button(
            "Re-evaluate this exact equipment with current data", width="stretch"
        ):
            import_saved_plan_as_draft(json.dumps(payload).encode("utf-8"))
            st.rerun()
    with close_col:
        if st.button("Close historical result", width="stretch"):
            st.session_state.imported_historical_plan = None
            st.rerun()


def render(bundle, city_data: pd.DataFrame, cost_data: CostCatalogue) -> None:
    imported_historical = st.session_state.get("imported_historical_plan")
    if imported_historical is not None:
        _render_imported_historical_plan(imported_historical)
        return
    if st.session_state.get("pending_saved_exact_reevaluation", False):
        config = st.session_state.draft_config
        section(
            "Current-data re-evaluation",
            "Exact saved equipment is locked",
            "The current catalogue, city profile, tariff, assumptions, and model will be applied without resizing or treating the saved costs as a new quotation.",
        )
        st.info(
            f"Locked equipment: {config.selected_system_size_kw:g} kW solar, "
            f"{config.battery_size_kwh:g} kWh battery, "
            f"{config.pv_inverter_rating_kw:g} kW PV inverter."
        )
        calculate_col, cancel_col = st.columns(2)
        with calculate_col:
            if st.button("Re-evaluate exact equipment now", width="stretch"):
                with st.spinner("Applying current evidence to the saved equipment…"):
                    calculate_draft(city_data, cost_data)
                st.rerun()
        with cancel_col:
            if st.button("Cancel re-evaluation", width="stretch"):
                st.session_state.pending_saved_exact_reevaluation = False
                st.session_state.draft_config = replace(
                    config,
                    decision_mode=DecisionMode.RECOMMEND_SYSTEM,
                    recommend_size=True,
                )
                st.rerun()
        return
    if (
        bundle is not None
        and bundle.plan_contract is not None
        and bundle.plan_contract.display_mode == "saved_reevaluation"
        and st.session_state.get("plan_submitted", False)
    ):
        section(
            "Saved exact-plan re-evaluation",
            "Current-data result for locked equipment",
            "The equipment identity was preserved; only current reference data and assumptions were recalculated.",
        )
        if st.button("Return to recommendation workspace", width="stretch"):
            st.session_state.draft_config = replace(
                bundle.config,
                decision_mode=DecisionMode.RECOMMEND_SYSTEM,
                recommend_size=True,
            )
            st.session_state.plan_submitted = False
            st.rerun()
        _render_result(bundle)
        return
    active_saved_name = st.session_state.get("active_saved_plan_name")
    if active_saved_name and bundle is not None:
        section(
            "Saved exact-plan view",
            active_saved_name,
            "This frozen result is shown without rerunning the optimizer or changing its equipment.",
        )
        edit_col, download_col = st.columns(2)
        with edit_col:
            if st.button("Create an editable draft from this plan", width="stretch"):
                st.session_state.active_saved_plan_name = None
                st.rerun()
        with download_col:
            st.download_button(
                "Download this exact plan (JSON)",
                export_saved_plan_json(active_saved_name).encode("utf-8"),
                f"{active_saved_name.strip().replace(' ', '_')}.json",
                "application/json",
                width="stretch",
            )
        _render_result(bundle)
        return
    draft = st.session_state.draft_config
    _render_input_studio(draft, city_data)
    _calculate_controls(city_data, cost_data)
    if bundle is None or not st.session_state.get("plan_submitted", False):
        empty_state(
            "Ready when you are",
            "Enter your electricity use and preferences, then calculate your decision.",
        )
        return
    _render_result(bundle)
