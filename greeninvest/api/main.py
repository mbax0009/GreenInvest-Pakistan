from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import math
import os
import secrets
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import asdict, replace
from datetime import datetime
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.gzip import GZipMiddleware

from greeninvest.config.model_version import APPLICATION_VERSION, MODEL_VERSION
from greeninvest.config.tariffs import (
    COMMERCIAL_TARIFFS,
    INDUSTRIAL_TARIFFS,
    PAKISTAN_CONSUMPTION_SLAB_TARIFF,
    PAKISTAN_CONSUMPTION_SLABS,
    RESIDENTIAL_FIXED_CHARGES_PKR_MONTH,
)
from greeninvest.core.models import DecisionMode, PlanConfig, SavedPlanKind
from greeninvest.services.profile_service import seasonal_values
from greeninvest.services.runtime_optimization import enable_runtime_optimizations
from greeninvest.services.saved_plan_service import (
    build_saved_exact_plan,
    plan_config_from_mapping,
    saved_plan_json,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
FRONTEND_DIR = PROJECT_ROOT / "frontend" / "out"

_LEAN_MEMORY = os.getenv("GREENINVEST_MEMORY_PROFILE", "balanced").casefold() == "lean"
_MAX_COMPLETED_JOBS = max(
    1,
    int(os.getenv("GREENINVEST_MAX_COMPLETED_JOBS", "1" if _LEAN_MEMORY else "3")),
)
_MAX_RESULT_CACHE = max(
    1,
    int(os.getenv("GREENINVEST_MAX_RESULT_CACHE", "1" if _LEAN_MEMORY else "2")),
)
_JOB_TTL_SECONDS = max(300, int(os.getenv("GREENINVEST_JOB_TTL_SECONDS", "1800")))
_RESULT_TTL_SECONDS = max(
    _JOB_TTL_SECONDS,
    int(os.getenv("GREENINVEST_RESULT_TTL_SECONDS", "3600")),
)
_CALCULATION_WORKERS = max(
    1,
    min(2, int(os.getenv("GREENINVEST_CALCULATION_WORKERS", "1"))),
)
_MAX_ACTIVE_JOBS = max(
    _CALCULATION_WORKERS,
    min(16, int(os.getenv("GREENINVEST_MAX_ACTIVE_JOBS", "4"))),
)


def _api_documentation_urls(public_mode: bool) -> tuple[str | None, str | None]:
    """Return documentation endpoints without exposing a public schema."""

    if public_mode:
        return None, None
    return "/api/docs", "/openapi.json"


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_json_value(item) for item in value]
    return value


def _default_config_mapping() -> dict[str, Any]:
    return _json_value(asdict(PlanConfig()))


class CalculationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config: dict[str, Any] = Field(default_factory=dict)


class ImpactAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis_id: str = Field(min_length=16, max_length=128)
    session_id: str = Field(min_length=16, max_length=128)
    city: str = Field(min_length=1, max_length=80)
    customer_type: str = Field(min_length=1, max_length=80)
    journey: str = Field(pattern="^(recommend|quote)$")
    verdict: str = Field(min_length=1, max_length=120)
    selected_solar_kw: float = Field(default=0, ge=0, le=4_000)
    selected_battery_kwh: float = Field(default=0, ge=0, le=100_000)
    system_value_pkr: float = Field(default=0, ge=0, le=100_000_000_000)
    solar_sizes_evaluated: int = Field(default=0, ge=0, le=1_000_000)
    battery_sizes_evaluated: int = Field(default=0, ge=0, le=1_000_000)
    configurations_evaluated: int = Field(default=0, ge=0, le=100_000_000)


class ImpactFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis_id: str = Field(min_length=16, max_length=128)
    usefulness: str = Field(pattern="^(yes|partly|no)$")
    considering_solar: str = Field(pattern="^(yes|exploring|no)$")
    improved_understanding: str = Field(pattern="^(yes|partly|no)$")
    different_system_intent: str = Field(pattern="^(yes|maybe|no)$")
    comments: str = Field(default="", max_length=1_500)
    consent_anonymous_evaluation: bool
    analysis: ImpactAnalysisRequest | None = None


class SavedPlanInspectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payload: dict[str, Any]


class SensitivityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config: dict[str, Any]


class UncertaintyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config: dict[str, Any]
    simulations: int = Field(default=300, ge=100, le=5_000)
    random_seed: int = Field(default=12345, ge=0, le=2_147_483_647)


class JobRecord:
    __slots__ = (
        "created_at",
        "elapsed_seconds",
        "error",
        "finished_at",
        "job_id",
        "progress_detail",
        "result",
        "stage",
        "started_at",
        "status",
        "was_cached",
    )

    def __init__(self, job_id: str, *, was_cached: bool = False) -> None:
        self.job_id = job_id
        self.status = "complete" if was_cached else "queued"
        self.stage = "Returning a recent matching result" if was_cached else "Queued"
        self.progress_detail = ""
        self.created_at = time.monotonic()
        self.started_at: float | None = None
        self.finished_at: float | None = self.created_at if was_cached else None
        self.elapsed_seconds = 0.0
        self.result: dict[str, Any] | None = None
        self.error: str | None = None
        self.was_cached = was_cached

    def public(self) -> dict[str, Any]:
        now = time.monotonic()
        elapsed = self.elapsed_seconds
        if self.started_at is not None and self.finished_at is None:
            elapsed = now - self.started_at
        payload: dict[str, Any] = {
            "job_id": self.job_id,
            "status": self.status,
            "stage": self.stage,
            "progress_detail": self.progress_detail,
            "elapsed_seconds": round(elapsed, 1),
            "cached": self.was_cached,
        }
        if self.error:
            payload["error"] = self.error
        if self.status == "complete":
            payload["result"] = self.result
        return payload


_executor = ThreadPoolExecutor(
    max_workers=_CALCULATION_WORKERS,
    thread_name_prefix="greeninvest-calc",
)
_lock = threading.RLock()
_synchronous_calculation_lock = threading.Lock()
_advanced_analysis_lock = threading.Lock()
_jobs: OrderedDict[str, JobRecord] = OrderedDict()
_result_cache: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
_active_requests: dict[str, str] = {}
_pending_tasks: set[asyncio.Future[Any]] = set()


def _prune_locked() -> None:
    now = time.monotonic()
    expired_jobs = [
        job_id
        for job_id, job in _jobs.items()
        if job.status in {"complete", "failed"}
        and job.finished_at is not None
        and now - job.finished_at > _JOB_TTL_SECONDS
    ]
    for job_id in expired_jobs:
        _jobs.pop(job_id, None)

    completed = [
        job_id for job_id, job in _jobs.items() if job.status in {"complete", "failed"}
    ]
    while len(completed) > _MAX_COMPLETED_JOBS:
        _jobs.pop(completed.pop(0), None)

    expired_results = [
        key
        for key, (created_at, _) in _result_cache.items()
        if now - created_at > _RESULT_TTL_SECONDS
    ]
    for key in expired_results:
        _result_cache.pop(key, None)
    while len(_result_cache) > _MAX_RESULT_CACHE:
        _result_cache.popitem(last=False)


def _release_previous_results_for_lean_run_locked() -> None:
    """Drop an old result before a different lean-profile calculation starts."""

    if not _LEAN_MEMORY:
        return
    _result_cache.clear()
    completed = [
        job_id for job_id, job in _jobs.items() if job.status in {"complete", "failed"}
    ]
    for job_id in completed:
        _jobs.pop(job_id, None)


@lru_cache(maxsize=1)
def _reference_fingerprints() -> tuple[str, str]:
    city_bytes = (DATA_DIR / "city_pvout.csv").read_bytes()
    costs_bytes = (DATA_DIR / "default_costs.csv").read_bytes()
    return (
        hashlib.sha256(city_bytes).hexdigest(),
        hashlib.sha256(costs_bytes).hexdigest(),
    )


def _request_key(config: PlanConfig) -> str:
    city_sha, costs_sha = _reference_fingerprints()
    payload = {
        "model": MODEL_VERSION,
        "config": _json_value(asdict(config)),
        "city_sha": city_sha,
        "cost_sha": costs_sha,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _reference_data() -> tuple[Any, Any]:
    from greeninvest.services.cost_catalogue_service import (
        refresh_default_catalogue,
        unavailable_catalogue,
    )
    from greeninvest.services.data_service import load_city_data

    city_data = load_city_data(DATA_DIR / "city_pvout.csv")
    refresh = refresh_default_catalogue(DATA_DIR / "default_costs.csv")
    catalogue = refresh.catalogue or unavailable_catalogue(
        DATA_DIR / "default_costs.csv",
        errors=refresh.errors,
        observed_file_sha256=refresh.observed_file_sha256,
    )
    return city_data, catalogue


def _build_config(overrides: dict[str, Any]) -> PlanConfig:
    values = _default_config_mapping()
    values.update(overrides)
    try:
        config = plan_config_from_mapping(values)
        from greeninvest.services.market_pricing_service import (
            validate_market_selection,
        )

        validate_market_selection(config)
        if (
            config.equipment_pricing_mode != "catalogue"
            and not config.market_snapshot_id
        ):
            from greeninvest.services.market_pricing_service import market_catalogue

            config = replace(
                config, market_snapshot_id=market_catalogue()["snapshot_id"]
            )
        return config
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def _safe_json_value(value: Any) -> Any:
    """Convert dataframe/numpy values into strict JSON values."""
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (TypeError, ValueError):
            pass
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return _json_value(value)


def _frame_records(frame: Any, *, limit: int | None = None) -> list[dict[str, Any]]:
    selected = frame.head(limit) if limit is not None else frame
    return [
        {str(key): _safe_json_value(value) for key, value in row.items()}
        for row in selected.to_dict(orient="records")
    ]


def _analysis_pvout(config: PlanConfig) -> float:
    from greeninvest.services.data_service import city_details

    city_data, _ = _reference_data()
    return float(city_details(city_data, config.city)["pvout_kwh_per_kw_year"])


def _calculate(job_id: str, config: PlanConfig, request_key: str) -> None:
    from greeninvest.services.report_service import (
        concise_report_markdown,
        configuration_json,
        report_payload,
        summary_csv,
    )
    from greeninvest.services.scenario_service import build_analysis_bundle

    with _lock:
        job = _jobs.get(job_id)
        if job is None:
            return
        job.status = "running"
        job.stage = "Preparing calculation data"
        job.started_at = time.monotonic()

    def progress(stage: str) -> None:
        with _lock:
            active = _jobs.get(job_id)
            if active is not None:
                active.stage = stage
                active.progress_detail = (
                    "Using measured engine stages; no estimated wait time."
                )

    try:
        enable_runtime_optimizations()
        city_data, cost_data = _reference_data()
        bundle = build_analysis_bundle(
            config,
            city_data,
            cost_data,
            progress=progress,
        )
        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        report = report_payload(bundle, timestamp)
        primary = (
            bundle.plan_contract.primary_display_plan
            if bundle.plan_contract is not None
            else bundle.selected
        )
        saved_exact: str | None = None
        if primary is not None:
            kind = (
                SavedPlanKind.INSTALLER_QUOTATION
                if config.decision_mode == DecisionMode.CHECK_INSTALLER_QUOTE
                else SavedPlanKind.RECOMMENDED_PLAN
            )
            saved = build_saved_exact_plan(
                name="My GreenInvest decision",
                kind=kind,
                bundle=bundle,
                plan=primary,
                saved_at=timestamp,
                calculation_timestamp=timestamp,
            )
            saved_exact = saved_plan_json(saved)
        result = {
            "report": report,
            "downloads": {
                "configuration_json": configuration_json(bundle),
                "summary_csv": summary_csv(bundle),
                "concise_report_markdown": concise_report_markdown(bundle, timestamp),
                "saved_exact_plan_json": saved_exact,
            },
        }
    # The worker boundary must always turn an unexpected model failure into a
    # terminal job state; otherwise a consumer could poll a permanent spinner.
    except Exception as error:
        with _lock:
            failed = _jobs.get(job_id)
            if failed is not None:
                failed.status = "failed"
                failed.stage = "Calculation could not be completed"
                failed.error = str(error)
                failed.finished_at = time.monotonic()
                if failed.started_at is not None:
                    failed.elapsed_seconds = failed.finished_at - failed.started_at
                if _active_requests.get(request_key) == job_id:
                    _active_requests.pop(request_key, None)
                _prune_locked()
        return

    with _lock:
        complete = _jobs.get(job_id)
        if complete is None:
            return
        complete.status = "complete"
        complete.stage = "Decision ready"
        complete.progress_detail = ""
        complete.result = result
        complete.finished_at = time.monotonic()
        if complete.started_at is not None:
            complete.elapsed_seconds = complete.finished_at - complete.started_at
        if _active_requests.get(request_key) == job_id:
            _active_requests.pop(request_key, None)
        _result_cache[request_key] = (time.monotonic(), result)
        _result_cache.move_to_end(request_key)
        _prune_locked()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    _executor.shutdown(wait=False, cancel_futures=True)


_docs_url, _openapi_url = _api_documentation_urls(
    os.getenv("GREENINVEST_PUBLIC_MODE") == "1"
)
app = FastAPI(
    title="GreenInvest Pakistan",
    version=APPLICATION_VERSION,
    docs_url=_docs_url,
    openapi_url=_openapi_url,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-GreenInvest-Owner-Token"],
)
app.add_middleware(GZipMiddleware, minimum_size=900, compresslevel=5)


@app.middleware("http")
async def public_response_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif path.startswith("/_next/static/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path == "/" or path.endswith("/") or path.endswith(".html"):
        response.headers["Cache-Control"] = "no-cache"
    else:
        response.headers["Cache-Control"] = "public, max-age=86400"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "application_version": APPLICATION_VERSION,
        "model_version": MODEL_VERSION,
    }


@app.get("/api/pricing")
def equipment_pricing(summary: bool = False) -> dict[str, Any]:
    from greeninvest.services.market_pricing_service import market_catalogue

    data = market_catalogue()
    if summary:
        return {key: data[key] for key in ("snapshot_id", "observed_at", "tiers")}
    return data


@app.get("/api/meta")
def metadata() -> dict[str, Any]:
    cities: list[dict[str, str]] = []
    with (DATA_DIR / "city_pvout.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            cities.append({"city": row["city"], "province": row["province"]})
    tariff_rows = []
    lower = 0
    for slab in PAKISTAN_CONSUMPTION_SLABS:
        upper = (
            None if slab.upper_bound_kwh == float("inf") else int(slab.upper_bound_kwh)
        )
        tariff_rows.append(
            {
                "lower_kwh": lower,
                "upper_kwh": upper,
                "label": slab.label,
                "base_rate_pkr_kwh": slab.base_rate_pkr_kwh,
            }
        )
        if upper is not None:
            lower = upper + 1

    def load_rows(rows: tuple[Any, ...]) -> list[dict[str, Any]]:
        return [
            {
                "label": row.label,
                "upper_load_kw": (
                    None if row.upper_load_kw == float("inf") else row.upper_load_kw
                ),
                "regular_rate_pkr_kwh": row.regular_rate_pkr_kwh,
                "peak_rate_pkr_kwh": row.peak_rate_pkr_kwh,
                "offpeak_rate_pkr_kwh": row.offpeak_rate_pkr_kwh,
                "fixed_charge_pkr_kw_month": row.fixed_charge_pkr_kw_month,
            }
            for row in rows
        ]

    return {
        "application_version": APPLICATION_VERSION,
        "model_version": MODEL_VERSION,
        "calculation_mode": (
            "synchronous"
            if os.getenv("GREENINVEST_SERVERLESS") == "1"
            else "background"
        ),
        "cities": sorted(cities, key=lambda item: (item["province"], item["city"])),
        "defaults": _default_config_mapping(),
        "seasonal_profiles": {
            customer_type: list(seasonal_values(customer_type, 1.0))
            for customer_type in (
                "Household",
                "Commercial",
                "Industrial",
                "School",
                "Office",
                "Shop",
                "Clinic",
                "Small industry",
                "Custom profile",
            )
        },
        "tariff": {
            "version": PAKISTAN_CONSUMPTION_SLAB_TARIFF.version,
            "official": PAKISTAN_CONSUMPTION_SLAB_TARIFF.official,
            "effective_date": PAKISTAN_CONSUMPTION_SLAB_TARIFF.effective_date,
            "residential": {
                "calculation": "Progressive bands",
                "bands": tariff_rows,
                "fixed_charges_pkr_month": RESIDENTIAL_FIXED_CHARGES_PKR_MONTH,
            },
            "commercial": load_rows(COMMERCIAL_TARIFFS),
            "industrial": load_rows(INDUSTRIAL_TARIFFS),
            "additional_charges_notice": (
                "Actual bills may also include taxes, fuel price adjustments, quarterly "
                "tariff adjustments, duties, surcharges, meter or service charges, "
                "arrears, and other utility or regulatory items. These are excluded "
                "unless entered manually."
            ),
        },
    }


def _require_owner(request: Request) -> None:
    configured = os.getenv("GREENINVEST_IMPACT_OWNER_TOKEN", "").strip()
    if not configured:
        raise HTTPException(
            status_code=503,
            detail="The owner impact dashboard is not configured.",
        )
    provided = request.headers.get("X-GreenInvest-Owner-Token", "")
    if not provided or not secrets.compare_digest(provided, configured):
        raise HTTPException(status_code=401, detail="Owner access was not accepted.")


def _csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


@app.post("/api/impact/analyses", status_code=202)
def create_impact_analysis(request: ImpactAnalysisRequest) -> dict[str, Any]:
    from greeninvest.services import impact_delivery_service, impact_supabase_service
    from greeninvest.services.impact_service import record_analysis, storage_status
    from greeninvest.services.impact_supabase_service import ImpactStorageError

    payload = request.model_dump()
    try:
        central_recorded = record_analysis(**payload)
    except ImpactStorageError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    status = storage_status()
    if impact_supabase_service.configured():
        return {
            **status,
            "recorded": central_recorded,
            "owner_received": central_recorded,
            "delivery": "central",
        }
    if impact_delivery_service.configured():
        try:
            delivered = impact_delivery_service.deliver("/api/impact/analyses", payload)
            owner_received = bool(delivered.get("owner_received"))
        except impact_delivery_service.ImpactDeliveryError:
            owner_received = False
        return {
            **status,
            "recorded": central_recorded or owner_received,
            "owner_received": owner_received,
            "delivery": "central" if owner_received else "local",
            "message": (
                "Anonymous analysis activity reached the central project store."
                if owner_received
                else "Anonymous analysis activity is available on this device only."
            ),
        }
    if central_recorded:
        return {
            **status,
            "recorded": True,
            "owner_received": False,
            "delivery": "local",
        }
    return {**status, "recorded": False}


@app.post("/api/impact/feedback")
def create_impact_feedback(request: ImpactFeedbackRequest) -> dict[str, Any]:
    from greeninvest.services import impact_delivery_service, impact_supabase_service
    from greeninvest.services.impact_service import (
        record_analysis,
        record_feedback,
        storage_status,
    )
    from greeninvest.services.impact_supabase_service import ImpactStorageError

    feedback_payload = request.model_dump(exclude={"analysis"})
    analysis_payload = (
        request.analysis.model_dump() if request.analysis is not None else None
    )
    try:
        if analysis_payload is not None:
            record_analysis(**analysis_payload)
        local_recorded = record_feedback(**feedback_payload)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ImpactStorageError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    status = storage_status()
    if impact_supabase_service.configured():
        return {
            **status,
            "recorded": local_recorded,
            "owner_received": local_recorded,
            "delivery": "central",
        }
    if impact_delivery_service.configured():
        try:
            if analysis_payload is not None:
                impact_delivery_service.deliver(
                    "/api/impact/analyses", analysis_payload
                )
            delivered = impact_delivery_service.deliver(
                "/api/impact/feedback", feedback_payload
            )
            owner_received = bool(delivered.get("owner_received"))
        except impact_delivery_service.ImpactDeliveryError:
            owner_received = False
        return {
            **status,
            "recorded": local_recorded or owner_received,
            "owner_received": owner_received,
            "delivery": "central" if owner_received else "local",
            "message": (
                "Your anonymous feedback reached the GreenInvest project owner."
                if owner_received
                else "Your feedback is saved on this device but has not reached the project owner. Reconnect and submit again."
            ),
        }
    return {
        **status,
        "recorded": local_recorded,
        "owner_received": False,
        "delivery": "local" if local_recorded else "unavailable",
        "message": (
            "Your feedback is saved on this device, but no central owner receiver is configured."
            if local_recorded
            else "Anonymous feedback collection is unavailable here."
        ),
    }


@app.get("/api/impact/summary")
def get_impact_summary() -> dict[str, Any]:
    from greeninvest.services.impact_service import public_impact_summary
    from greeninvest.services.impact_supabase_service import ImpactStorageError

    try:
        return public_impact_summary()
    except ImpactStorageError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.get("/api/owner/impact")
def get_owner_impact(
    request: Request,
    city: str | None = None,
    verdict: str | None = None,
    usefulness: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    from greeninvest.services.impact_service import impact_summary, owner_feedback
    from greeninvest.services.impact_supabase_service import ImpactStorageError

    _require_owner(request)
    try:
        return {
            "summary": impact_summary(),
            "feedback": owner_feedback(
                city=city,
                verdict=verdict,
                usefulness=usefulness,
                limit=limit,
                offset=offset,
            ),
        }
    except ImpactStorageError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.get("/api/owner/impact/export.csv")
def export_owner_impact(
    request: Request,
    city: str | None = None,
    verdict: str | None = None,
    usefulness: str | None = None,
) -> Response:
    from greeninvest.services.impact_service import owner_feedback
    from greeninvest.services.impact_supabase_service import ImpactStorageError

    _require_owner(request)
    try:
        payload = owner_feedback(
            city=city,
            verdict=verdict,
            usefulness=usefulness,
            limit=5_000,
        )
    except ImpactStorageError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    fieldnames = [
        "submitted_at",
        "city",
        "customer_segment",
        "journey",
        "verdict",
        "selected_solar_kw",
        "selected_battery_kwh",
        "system_value_pkr",
        "usefulness",
        "considering_solar",
        "improved_understanding",
        "different_system_intent",
        "comments",
    ]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for record in payload["records"]:
        writer.writerow({key: _csv_cell(record.get(key, "")) for key in fieldnames})
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": "attachment; filename=greeninvest-anonymous-feedback.csv",
        },
    )


@app.post("/api/calculations", status_code=202)
async def create_calculation(request: CalculationRequest) -> dict[str, Any]:
    config = _build_config(request.config)
    request_key = _request_key(config)
    job_id = secrets.token_urlsafe(12)
    with _lock:
        _prune_locked()
        cached = _result_cache.get(request_key)
        if cached is not None:
            record = JobRecord(job_id, was_cached=True)
            record.result = cached[1]
            _jobs[job_id] = record
            _result_cache.move_to_end(request_key)
            return record.public()
        _release_previous_results_for_lean_run_locked()
        active_job_id = _active_requests.get(request_key)
        if active_job_id is not None:
            active = _jobs.get(active_job_id)
            if active is not None and active.status in {"queued", "running"}:
                return active.public()
            _active_requests.pop(request_key, None)
        active_count = sum(
            job.status in {"queued", "running"} for job in _jobs.values()
        )
        if active_count >= _MAX_ACTIVE_JOBS:
            raise HTTPException(
                status_code=429,
                detail="The calculation queue is full. Please try again shortly.",
                headers={"Retry-After": "5"},
            )
        record = JobRecord(job_id)
        _jobs[job_id] = record
        _active_requests[request_key] = job_id

    loop = asyncio.get_running_loop()
    future = loop.run_in_executor(_executor, _calculate, job_id, config, request_key)
    _pending_tasks.add(future)
    future.add_done_callback(_pending_tasks.discard)
    return record.public()


@app.post("/api/calculations/sync")
def create_synchronous_calculation(
    request: CalculationRequest,
) -> dict[str, Any]:
    """Run one calculation inside the request for stateless serverless hosts."""

    config = _build_config(request.config)
    request_key = _request_key(config)
    job_id = secrets.token_urlsafe(12)
    if not _synchronous_calculation_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail="Another calculation is finishing. Please try again shortly.",
            headers={"Retry-After": "5"},
        )

    try:
        with _lock:
            _prune_locked()
            cached = _result_cache.get(request_key)
            if cached is not None:
                record = JobRecord(job_id, was_cached=True)
                record.result = cached[1]
                _jobs[job_id] = record
                _result_cache.move_to_end(request_key)
                return record.public()

            _release_previous_results_for_lean_run_locked()

            active_job_id = _active_requests.get(request_key)
            if active_job_id is not None:
                active = _jobs.get(active_job_id)
                if active is not None and active.status in {"queued", "running"}:
                    raise HTTPException(
                        status_code=429,
                        detail=(
                            "This calculation is already running. "
                            "Please try again shortly."
                        ),
                        headers={"Retry-After": "5"},
                    )
                _active_requests.pop(request_key, None)

            record = JobRecord(job_id)
            _jobs[job_id] = record
            _active_requests[request_key] = job_id

        _calculate(job_id, config, request_key)
        with _lock:
            completed = _jobs.get(job_id)
            if completed is None:
                raise HTTPException(
                    status_code=500,
                    detail="The calculation result could not be retained.",
                )
            return completed.public()
    finally:
        _synchronous_calculation_lock.release()


@app.post("/api/analysis/sensitivity")
def create_sensitivity_analysis(request: SensitivityRequest) -> dict[str, Any]:
    """Run the existing one-driver-at-a-time analysis only when requested."""
    if not _advanced_analysis_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail="Another advanced analysis is finishing. Please try again shortly.",
            headers={"Retry-After": "5"},
        )
    try:
        from greeninvest.services.simulation_service import run_sensitivity

        config = _build_config(request.config)
        frame = run_sensitivity(config, _analysis_pvout(config))
        records = _frame_records(frame)
        return {
            "rows": records,
            "top_driver": records[0] if records else None,
            "base_npv_pkr": (
                _safe_json_value(records[0].get("Base NPV")) if records else None
            ),
            "download_csv": frame.to_csv(index=False),
            "warning": (
                "Sensitivity changes one documented input at a time around the exact "
                "selected plan. It is a screening test, not a forecast."
            ),
        }
    except HTTPException:
        raise
    except (TypeError, ValueError, ArithmeticError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _advanced_analysis_lock.release()


@app.post("/api/analysis/uncertainty")
def create_uncertainty_analysis(request: UncertaintyRequest) -> dict[str, Any]:
    """Run the preserved Monte Carlo model with explicit, bounded inputs."""
    if not _advanced_analysis_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=429,
            detail="Another advanced analysis is finishing. Please try again shortly.",
            headers={"Retry-After": "5"},
        )
    try:
        from greeninvest.services.simulation_service import (
            assumption_table,
            run_uncertainty,
        )

        config = _build_config(request.config)
        simulation = run_uncertainty(
            config,
            _analysis_pvout(config),
            simulations=request.simulations,
            random_seed=request.random_seed,
        )
        valid = (
            simulation.runs[simulation.runs["npv_pkr"].notna()]
            if "npv_pkr" in simulation.runs
            else simulation.runs.iloc[0:0]
        )
        battery_quantiles: dict[str, Any] | None = None
        if config.battery_required and "incremental_battery_npv_pkr" in valid:
            battery_values = valid["incremental_battery_npv_pkr"].dropna()
            if len(battery_values):
                battery_quantiles = {
                    "p10_pkr": _safe_json_value(battery_values.quantile(0.10)),
                    "median_pkr": _safe_json_value(battery_values.median()),
                    "p90_pkr": _safe_json_value(battery_values.quantile(0.90)),
                }
        return {
            "summary": {
                "requested_runs": simulation.requested_runs,
                "valid_runs": simulation.valid_runs,
                "failed_runs": simulation.failed_runs,
                "random_seed": simulation.random_seed,
                "positive_npv_frequency_percent": _safe_json_value(
                    simulation.estimated_positive_npv_frequency_percent
                ),
                "standard_error_percentage_points": _safe_json_value(
                    simulation.standard_error_percentage_points
                ),
                "confidence_interval_low_percent": _safe_json_value(
                    simulation.confidence_interval_low_percent
                ),
                "confidence_interval_high_percent": _safe_json_value(
                    simulation.confidence_interval_high_percent
                ),
                "convergence_indicator": simulation.convergence_indicator,
                "payback_within_target_frequency_percent": _safe_json_value(
                    simulation.payback_within_target_frequency_percent
                ),
                "npv_p10_pkr": _safe_json_value(simulation.npv_p10_pkr),
                "npv_median_pkr": _safe_json_value(simulation.npv_median_pkr),
                "npv_p90_pkr": _safe_json_value(simulation.npv_p90_pkr),
                "annual_bill_p10_pkr": _safe_json_value(simulation.annual_bill_p10_pkr),
                "annual_bill_median_pkr": _safe_json_value(
                    simulation.annual_bill_median_pkr
                ),
                "annual_bill_p90_pkr": _safe_json_value(simulation.annual_bill_p90_pkr),
                "leading_drivers": list(simulation.leading_drivers),
                "driver_correlations": [
                    {
                        "driver": driver,
                        "correlation": _safe_json_value(correlation),
                        "direction": (
                            "Higher sampled values increased NPV"
                            if correlation > 0
                            else "Higher sampled values reduced NPV"
                        ),
                    }
                    for driver, correlation in simulation.driver_correlations
                ],
                "battery_npv": battery_quantiles,
                "warning": simulation.warning,
            },
            "npv_values": [
                _safe_json_value(value) for value in valid.get("npv_pkr", [])
            ],
            # The interface renders 20 preview rows. The complete reproducible
            # run and sampled-input tables remain available in the CSV downloads.
            "runs_preview": _frame_records(simulation.runs, limit=20),
            "assumption_definitions": _frame_records(assumption_table()),
            "downloads": {
                "runs_csv": simulation.runs.to_csv(index=False),
                "sampled_inputs_csv": simulation.assumptions.to_csv(index=False),
            },
        }
    except HTTPException:
        raise
    except (TypeError, ValueError, ArithmeticError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    finally:
        _advanced_analysis_lock.release()


@app.get("/api/calculations/{job_id}")
def calculation_status(job_id: str) -> dict[str, Any]:
    with _lock:
        _prune_locked()
        record = _jobs.get(job_id)
        if record is None:
            raise HTTPException(
                status_code=404, detail="Calculation not found or expired."
            )
        return record.public()


@app.post("/api/saved-plans/inspect")
def inspect_saved_plan(request: SavedPlanInspectRequest) -> dict[str, Any]:
    from greeninvest.services.saved_plan_service import imported_saved_plan_payload

    try:
        return imported_saved_plan_payload(
            json.dumps(request.payload, ensure_ascii=False).encode("utf-8")
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


if (FRONTEND_DIR / "index.html").is_file():
    app.mount(
        "/",
        StaticFiles(directory=FRONTEND_DIR, html=True),
        name="frontend",
    )
else:

    @app.get("/", include_in_schema=False, response_model=None)
    def frontend_not_built() -> HTMLResponse:
        return HTMLResponse(_frontend_not_built_html(), status_code=503)


def _frontend_not_built_html() -> str:
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GreenInvest needs its web interface</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#061f19;color:#f5f0df;font:16px/1.6 system-ui,sans-serif;padding:24px}.card{width:min(680px,100%);padding:clamp(28px,6vw,64px);border:1px solid #356b59;border-radius:28px;background:#0b2d24;box-shadow:0 28px 80px #0008}.eyebrow{color:#b8ed54;font-size:12px;font-weight:800;letter-spacing:.18em;text-transform:uppercase}h1{font-size:clamp(36px,8vw,68px);line-height:.98;letter-spacing:-.05em;margin:18px 0}p{color:#d5dfd7}code{display:block;padding:15px 18px;margin:24px 0;border-radius:12px;background:#041612;color:#dfff9c;overflow:auto}a{display:inline-block;padding:13px 18px;border-radius:999px;background:#c7f36b;color:#092119;font-weight:800;text-decoration:none}
</style></head><body><main class="card"><span class="eyebrow">GreenInvest Pakistan</span><h1>The calculation service is running, but this copy has no web interface.</h1><p>Start the complete application from the current repository. It will build the interface when needed, choose an available local port, and open the site automatically.</p><code>python -m greeninvest</code><p>If this is an old downloaded copy, update or replace it with the current repository first.</p><a href="https://greeninvest-pakistan.vercel.app/">Open the public website</a></main></body></html>"""


__all__ = ["app"]
