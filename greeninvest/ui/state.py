from __future__ import annotations

import gc
import hashlib
import json
from dataclasses import asdict, replace
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from greeninvest.config.model_version import (
    ASSUMPTION_SET_VERSION,
    COST_DATA_VERSION,
    COST_ESTIMATION_VERSION,
    MODEL_VERSION,
    SOLAR_RESOURCE_DATA_VERSION,
)
from greeninvest.core.identifiers import configuration_hash
from greeninvest.core.models import (
    AnalysisBundle,
    PlanConfig,
    PlanResult,
    SavedExactPlan,
    SavedPlanKind,
)
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.data_service import city_details, default_cost_for_size
from greeninvest.services.plan_contract_service import evaluation_for_plan
from greeninvest.services.plan_service import build_analysis_bundle
from greeninvest.services.profile_service import default_plan_config, seasonal_values
from greeninvest.services.saved_plan_service import (
    analysis_bundle_from_saved_plan,
    build_saved_exact_plan,
    imported_saved_plan_config,
    imported_saved_plan_payload,
    saved_plan_json,
)

MAX_SAVED_PLANS = 12

FIELD_LABELS = {
    "decision_mode": "Journey",
    "city": "City",
    "customer_type": "Customer type",
    "estimate_mode": "Consumption input",
    "monthly_consumption_kwh": "Electricity use",
    "load_profile": "Daytime-use profile",
    "primary_goal": "Primary objective",
    "current_average_monthly_bill_pkr": "Current bill",
    "bill_target_mode": "Bill-target approach",
    "bill_target_requirement_mode": "Bill-target priority",
    "target_average_monthly_bill_pkr": "Target average bill",
    "target_bill_reduction_percent": "Bill-reduction target",
    "maximum_peak_month_bill_pkr": "Peak-month bill target",
    "selected_system_size_kw": "Solar capacity",
    "solar_quote_pkr": "Solar quotation",
    "inverter_quote_pkr": "Inverter quotation",
    "budget_pkr": "Budget",
    "maximum_export_percent": "Export limit",
    "battery_purpose": "Battery purpose",
    "battery_size_kwh": "Battery capacity",
    "battery_total_cost_pkr": "Battery quotation",
    "backup_hours_required": "Backup duration",
    "critical_load_kw": "Critical running load",
    "critical_surge_load_kw": "Critical surge load",
    "inverter_rating_kw": "Inverter continuous output",
    "inverter_surge_rating_kw": "Inverter surge output",
    "import_tariff_pkr_kwh": "Import tariff",
    "export_rate_pkr_kwh": "Export rate",
    "financial_preset": "Financial preset",
    "analysis_years": "Analysis period",
    "discount_rate_percent": "Discount rate",
}


def _timestamp() -> str:
    return datetime.now(ZoneInfo("Asia/Karachi")).isoformat(timespec="seconds")


def analysis_cache_key(
    config: PlanConfig,
    cost_data: CostCatalogue | None = None,
) -> str:
    payload = {
        "configuration_hash": configuration_hash(config),
        "model": MODEL_VERSION,
        "tariff": config.tariff_version,
        "solar_data": SOLAR_RESOURCE_DATA_VERSION,
        "cost_data": COST_DATA_VERSION,
        "cost_estimator": COST_ESTIMATION_VERSION,
        "cost_catalogue_file_sha256": (
            cost_data.metadata.file_sha256 if cost_data is not None else ""
        ),
        "cost_catalogue_active_sha256": (
            cost_data.metadata.active_records_sha256 if cost_data is not None else ""
        ),
        "cost_catalogue_schema_version": (
            cost_data.metadata.schema_version if cost_data is not None else ""
        ),
        "cost_catalogue_latest_effective_date": (
            cost_data.metadata.latest_effective_date.isoformat()
            if cost_data is not None
            and cost_data.metadata.latest_effective_date is not None
            else ""
        ),
        "assumptions": ASSUMPTION_SET_VERSION,
    }
    encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _clear_input_widgets() -> None:
    for key in list(st.session_state):
        if isinstance(key, str) and key.startswith(
            ("draft_", "sidebar_", "plan_", "appliance_editor_")
        ):
            del st.session_state[key]


def _invalidate_secondary_analysis() -> None:
    for key in (
        "comparison_result",
        "comparison_hash",
        "saved_comparison_result",
        "simulation_result",
        "simulation_hash",
        "sensitivity_result",
        "sensitivity_hash",
        "quote_check_result",
        "backup_result",
    ):
        if key.endswith(("_result", "_hash")):
            st.session_state[key] = None
        else:
            st.session_state.pop(key, None)


def release_analysis_result() -> None:
    """Drop every session-owned reference to a calculated analysis."""
    st.session_state.last_calculated_bundle = None
    st.session_state.analysis_hash = None
    st.session_state.calculated_catalogue_hash = None
    st.session_state.calculated_catalogue_file_hash = None
    st.session_state.calculated_city_data_hash = None
    st.session_state.result_stale_due_to_pricing = False
    st.session_state.result_stale_due_to_city_data = False
    st.session_state.plan_submitted = False
    st.session_state.calculation_timestamp = None
    st.session_state.active_saved_plan_name = None
    st.session_state.pending_saved_exact_reevaluation = False
    _invalidate_secondary_analysis()
    gc.collect()


def catalogue_result_is_stale(
    *,
    has_calculated_result: bool,
    calculated_active_hash: str | None,
    calculated_file_hash: str | None,
    current_active_hash: str,
    current_file_hash: str,
) -> bool:
    """Return whether a displayed result predates the active pricing catalogue."""
    return bool(
        has_calculated_result
        and calculated_active_hash is not None
        and (
            calculated_active_hash != current_active_hash
            or calculated_file_hash != current_file_hash
        )
    )


def initialise_state(city_data: pd.DataFrame, cost_data: CostCatalogue) -> None:
    default = default_plan_config(city_data, cost_data)
    calculated = st.session_state.get("last_calculated_config", default)
    st.session_state.setdefault("last_calculated_config", calculated)
    st.session_state.setdefault("draft_config", calculated)
    st.session_state.setdefault("last_calculated_bundle", None)
    st.session_state.setdefault("analysis_hash", None)
    st.session_state.setdefault("calculated_catalogue_hash", None)
    st.session_state.setdefault("calculated_catalogue_file_hash", None)
    st.session_state.setdefault("result_stale_due_to_pricing", False)
    st.session_state.setdefault("calculated_city_data_hash", None)
    st.session_state.setdefault("result_stale_due_to_city_data", False)
    st.session_state.setdefault("comparison_result", None)
    st.session_state.setdefault("comparison_hash", None)
    st.session_state.setdefault("saved_comparison_result", None)
    st.session_state.setdefault("simulation_result", None)
    st.session_state.setdefault("simulation_hash", None)
    st.session_state.setdefault("sensitivity_result", None)
    st.session_state.setdefault("sensitivity_hash", None)
    st.session_state.setdefault("plan_submitted", False)
    st.session_state.setdefault("calculation_timestamp", None)
    st.session_state.setdefault("saved_plans", {})
    st.session_state.setdefault("saved_plan_metadata", {})
    st.session_state.setdefault("active_saved_plan_name", None)
    st.session_state.setdefault("imported_historical_plan", None)
    st.session_state.setdefault("pending_saved_exact_reevaluation", False)
    st.session_state.setdefault("reset_confirmation_pending", False)
    st.session_state.setdefault("restore_confirmation_pending", False)
    calculated_catalogue_hash = st.session_state.calculated_catalogue_hash
    calculated_catalogue_file_hash = st.session_state.calculated_catalogue_file_hash
    current_catalogue_hash = cost_data.metadata.active_records_sha256
    current_catalogue_file_hash = cost_data.metadata.file_sha256
    st.session_state.result_stale_due_to_pricing = catalogue_result_is_stale(
        has_calculated_result=st.session_state.last_calculated_bundle is not None,
        calculated_active_hash=calculated_catalogue_hash,
        calculated_file_hash=calculated_catalogue_file_hash,
        current_active_hash=current_catalogue_hash,
        current_file_hash=current_catalogue_file_hash,
    )
    current_city_hash = str(city_data.attrs.get("file_sha256", ""))
    calculated_city_hash = st.session_state.calculated_city_data_hash
    st.session_state.result_stale_due_to_city_data = bool(
        st.session_state.last_calculated_bundle is not None
        and calculated_city_hash != current_city_hash
    )
    refresh_unsaved_state()


def has_unsaved_changes() -> bool:
    draft: PlanConfig = st.session_state.draft_config
    calculated: PlanConfig = st.session_state.last_calculated_config
    return bool(
        configuration_hash(draft) != configuration_hash(calculated)
        or st.session_state.get("appliance_editor_dirty", False)
    )


def refresh_unsaved_state() -> bool:
    unsaved = has_unsaved_changes()
    st.session_state.unsaved_changes = unsaved
    return unsaved


def changed_field_names() -> list[str]:
    draft = asdict(st.session_state.draft_config)
    calculated = asdict(st.session_state.last_calculated_config)
    labels: list[str] = []
    if st.session_state.get("appliance_editor_dirty", False):
        labels.append("Unapplied appliance edits")
    for field, draft_value in draft.items():
        if draft_value != calculated[field]:
            labels.append(FIELD_LABELS.get(field, field.replace("_", " ").title()))
    return labels


def set_draft_config(config: PlanConfig, *, clear_widgets: bool = False) -> None:
    if clear_widgets:
        _clear_input_widgets()
    st.session_state.draft_config = config
    st.session_state.imported_historical_plan = None
    refresh_unsaved_state()


def commit_calculated_config(
    config: PlanConfig,
    bundle: AnalysisBundle,
    cost_data: CostCatalogue,
) -> None:
    _invalidate_secondary_analysis()
    st.session_state.last_calculated_bundle = None
    st.session_state.last_calculated_config = config
    st.session_state.draft_config = config
    st.session_state.last_calculated_bundle = bundle
    metadata = bundle.cost_catalogue_metadata
    st.session_state.analysis_hash = analysis_cache_key(
        config,
        cost_data,
    )
    st.session_state.calculated_catalogue_hash = (
        metadata.active_records_sha256 if metadata is not None else None
    )
    st.session_state.calculated_catalogue_file_hash = (
        metadata.file_sha256 if metadata is not None else None
    )
    st.session_state.result_stale_due_to_pricing = False
    st.session_state.calculated_city_data_hash = bundle.config.city_data_file_sha256
    st.session_state.result_stale_due_to_city_data = False
    st.session_state.calculation_timestamp = _timestamp()
    st.session_state.plan_submitted = True
    st.session_state.active_saved_plan_name = None
    st.session_state.imported_historical_plan = None
    st.session_state.pending_saved_exact_reevaluation = False
    st.session_state.restore_confirmation_pending = False
    st.session_state.reset_confirmation_pending = False
    refresh_unsaved_state()


def calculate_draft(
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
    *,
    progress: Any | None = None,
) -> AnalysisBundle:
    if st.session_state.get("appliance_editor_dirty", False):
        raise ValueError(
            "Apply or correct the visible appliance changes before calculating."
        )
    config: PlanConfig = st.session_state.draft_config
    bundle = build_analysis_bundle(
        config,
        city_data,
        cost_data,
        progress=progress,
    )
    commit_calculated_config(bundle.config, bundle, cost_data)
    return bundle


def ensure_analysis(
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
) -> AnalysisBundle | None:
    if not st.session_state.get("plan_submitted", False):
        return None
    config: PlanConfig = st.session_state.last_calculated_config
    current_key = analysis_cache_key(config, cost_data)
    if st.session_state.last_calculated_bundle is None:
        bundle = build_analysis_bundle(config, city_data, cost_data)
        st.session_state.last_calculated_bundle = bundle
        st.session_state.analysis_hash = current_key
        st.session_state.calculated_catalogue_hash = (
            cost_data.metadata.active_records_sha256
        )
        st.session_state.calculated_catalogue_file_hash = cost_data.metadata.file_sha256
        st.session_state.result_stale_due_to_pricing = False
        st.session_state.calculated_city_data_hash = bundle.config.city_data_file_sha256
        st.session_state.result_stale_due_to_city_data = False
        if st.session_state.calculation_timestamp is None:
            st.session_state.calculation_timestamp = _timestamp()
    return st.session_state.last_calculated_bundle


def result_sync_state() -> str:
    if st.session_state.get("appliance_editor_dirty", False):
        return "unapplied_appliance_edits"
    if st.session_state.get("result_stale_due_to_pricing", False):
        return "pricing_stale"
    if st.session_state.get("result_stale_due_to_city_data", False):
        return "city_data_stale"
    if has_unsaved_changes():
        return "draft_awaiting_calculation"
    if st.session_state.get(
        "imported_historical_plan"
    ) is not None or st.session_state.get("active_saved_plan_name"):
        return "historical_result"
    if st.session_state.get("plan_submitted", False):
        bundle = st.session_state.get("last_calculated_bundle")
        if bundle is not None and bundle.selected_evaluation is None:
            return "result_no_feasible"
        return "result_current"
    return "not_calculated"


def restore_last_calculated() -> None:
    set_draft_config(
        st.session_state.last_calculated_config,
        clear_widgets=True,
    )
    st.session_state.restore_confirmation_pending = False


def reset_to_defaults(
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
) -> None:
    release_analysis_result()
    set_draft_config(
        default_plan_config(city_data, cost_data),
        clear_widgets=True,
    )
    st.session_state.reset_confirmation_pending = False


def save_named_plan(
    name: str,
    *,
    kind: SavedPlanKind | None = None,
    plan: PlanResult | None = None,
) -> None:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Enter a plan name.")
    saved = dict(st.session_state.saved_plans)
    if any(existing.casefold() == clean_name.casefold() for existing in saved):
        raise ValueError("A saved plan with this name already exists.")
    if len(saved) >= MAX_SAVED_PLANS:
        raise ValueError(
            f"You can keep up to {MAX_SAVED_PLANS} saved plans. Delete one before saving another."
        )
    bundle: AnalysisBundle | None = st.session_state.last_calculated_bundle
    if bundle is None or bundle.plan_contract is None:
        raise ValueError("Calculate a result before saving an exact plan.")
    if kind == SavedPlanKind.INSTALLER_QUOTATION and plan is None:
        exact_plan = bundle.plan_contract.exact_quote_plan
    else:
        exact_plan = plan or (
            bundle.selected_evaluation.plan
            if bundle.selected_evaluation is not None
            else None
        )
    if exact_plan is None:
        raise ValueError(
            "No mandatory-compliant primary recommendation is available to save. "
            "Save a clearly labelled comparison alternative instead."
        )
    if kind is None:
        kind = SavedPlanKind.RECOMMENDED_PLAN
    saved_evaluation = evaluation_for_plan(
        exact_plan,
        bundle.retained_evaluations,
    )
    if saved_evaluation is None:
        raise ValueError(
            "The exact plan has no retained evaluation evidence and cannot be saved."
        )
    record = build_saved_exact_plan(
        name=clean_name,
        kind=kind,
        bundle=bundle,
        plan=exact_plan,
        saved_at=_timestamp(),
        calculation_timestamp=st.session_state.calculation_timestamp or _timestamp(),
    )
    saved[clean_name] = record
    metadata = dict(st.session_state.saved_plan_metadata)
    metadata[clean_name] = {
        "saved_at": _timestamp(),
        "summary": (
            f"{record.exact_configuration.city} · {exact_plan.system_size_kw:g} kW solar · "
            f"{exact_plan.battery_size_kwh:g} kWh battery"
            if exact_plan.battery_size_kwh > 0
            else f"{record.exact_configuration.city} · {exact_plan.system_size_kw:g} kW solar only"
        ),
        "kind": kind.value,
        "configuration_hash": record.calculation_identity,
        "model_version": MODEL_VERSION,
        "cost_catalogue_hash": getattr(
            record,
            "catalogue_file_sha256",
            "",
        ),
        "active_record_hash": getattr(
            record,
            "catalogue_active_records_sha256",
            "",
        ),
        "calculation_timestamp": st.session_state.calculation_timestamp,
        "load_input_mode": record.exact_configuration.estimate_mode.value,
        "load_profile_source": record.exact_configuration.load_data_source,
        "pricing_methods_used": (
            [evidence.pricing_method for evidence in saved_evaluation.price_evidence]
            if saved_evaluation is not None
            else []
        ),
        "price_confidence": (
            saved_evaluation.price_confidence
            if saved_evaluation is not None
            else "Unavailable"
        ),
    }
    st.session_state.saved_plans = saved
    st.session_state.saved_plan_metadata = metadata


def load_saved_plan_as_draft(name: str) -> None:
    if name not in st.session_state.saved_plans:
        raise ValueError("The saved plan no longer exists.")
    record: SavedExactPlan = st.session_state.saved_plans[name]
    _clear_input_widgets()
    st.session_state.last_calculated_config = record.exact_configuration
    st.session_state.draft_config = record.exact_configuration
    st.session_state.last_calculated_bundle = analysis_bundle_from_saved_plan(record)
    st.session_state.analysis_hash = None
    st.session_state.calculated_catalogue_hash = record.catalogue_active_records_sha256
    st.session_state.calculated_catalogue_file_hash = record.catalogue_file_sha256
    st.session_state.calculation_timestamp = record.calculation_timestamp
    st.session_state.plan_submitted = True
    st.session_state.active_saved_plan_name = name
    st.session_state.result_stale_due_to_pricing = False
    st.session_state.calculated_city_data_hash = (
        record.exact_configuration.city_data_file_sha256
    )
    st.session_state.result_stale_due_to_city_data = False
    refresh_unsaved_state()


def delete_saved_plan(name: str) -> None:
    if name not in st.session_state.saved_plans:
        raise ValueError("The saved plan no longer exists.")
    saved = dict(st.session_state.saved_plans)
    metadata = dict(st.session_state.saved_plan_metadata)
    del saved[name]
    metadata.pop(name, None)
    st.session_state.saved_plans = saved
    st.session_state.saved_plan_metadata = metadata


def duplicate_saved_plan(source_name: str, new_name: str) -> None:
    if source_name not in st.session_state.saved_plans:
        raise ValueError("The source plan no longer exists.")
    clean_name = new_name.strip()
    if not clean_name:
        raise ValueError("Enter a plan name.")
    if any(
        existing.casefold() == clean_name.casefold()
        for existing in st.session_state.saved_plans
    ):
        raise ValueError("A saved plan with this name already exists.")
    if len(st.session_state.saved_plans) >= MAX_SAVED_PLANS:
        raise ValueError(
            f"You can keep up to {MAX_SAVED_PLANS} saved plans. Delete one before duplicating another."
        )
    source: SavedExactPlan = st.session_state.saved_plans[source_name]
    saved = dict(st.session_state.saved_plans)
    saved[clean_name] = replace(source, name=clean_name, saved_at=_timestamp())
    st.session_state.saved_plans = saved


def export_saved_plan_json(name: str) -> str:
    if name not in st.session_state.saved_plans:
        raise ValueError("The saved plan no longer exists.")
    return saved_plan_json(st.session_state.saved_plans[name])


def import_saved_plan_as_draft(payload: bytes) -> tuple[str, SavedPlanKind]:
    name, kind, config = imported_saved_plan_config(payload)
    set_draft_config(config, clear_widgets=True)
    st.session_state.active_saved_plan_name = None
    st.session_state.imported_historical_plan = None
    st.session_state.pending_saved_exact_reevaluation = True
    return name, kind


def open_imported_historical_plan(payload: bytes) -> tuple[str, SavedPlanKind]:
    decoded = imported_saved_plan_payload(payload)
    name = str(decoded.get("name") or "Imported exact plan").strip()
    kind = SavedPlanKind(decoded.get("kind", SavedPlanKind.RECOMMENDED_PLAN.value))
    st.session_state.imported_historical_plan = decoded
    st.session_state.active_saved_plan_name = None
    st.session_state.pending_saved_exact_reevaluation = False
    return name, kind


def quick_update(
    *,
    city: str,
    average_monthly: float,
    selected_size: float,
    battery_required: bool,
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
) -> None:
    """Update only the canonical draft; retained for backwards compatibility."""
    current: PlanConfig = st.session_state.draft_config
    details = city_details(city_data, city)
    if abs(selected_size - current.selected_system_size_kw) < 0.001:
        new_cost = current.solar_quote_pkr
    else:
        try:
            new_cost = default_cost_for_size(cost_data, selected_size)
        except ValueError:
            new_cost = 0.0
    updated = replace(
        current,
        city=city,
        province=str(details["province"]),
        monthly_pv_shares=details["monthly_pv_shares"],
        city_pvout_kwh_per_kw_year=details["pvout_kwh_per_kw_year"],
        city_data_file_sha256=details["city_data_file_sha256"],
        city_profile_source=details["monthly_profile_source"],
        city_profile_effective_date=details["monthly_profile_effective_date"],
        city_monthly_profile_confidence=details["monthly_profile_confidence"],
        monthly_consumption_kwh=seasonal_values(
            current.customer_type.value,
            average_monthly,
        ),
        load_data_source="Average monthly estimate",
        selected_system_size_kw=selected_size,
        solar_quote_pkr=new_cost,
        battery_required=battery_required,
    )
    set_draft_config(updated)


__all__ = [
    "analysis_cache_key",
    "calculate_draft",
    "catalogue_result_is_stale",
    "changed_field_names",
    "commit_calculated_config",
    "default_plan_config",
    "delete_saved_plan",
    "duplicate_saved_plan",
    "ensure_analysis",
    "export_saved_plan_json",
    "has_unsaved_changes",
    "initialise_state",
    "import_saved_plan_as_draft",
    "open_imported_historical_plan",
    "load_saved_plan_as_draft",
    "quick_update",
    "reset_to_defaults",
    "restore_last_calculated",
    "result_sync_state",
    "save_named_plan",
    "seasonal_values",
    "set_draft_config",
]
