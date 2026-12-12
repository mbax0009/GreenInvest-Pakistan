from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import fields, is_dataclass
from enum import Enum
from typing import Any

from greeninvest.core.models import BatteryPurpose, PlanConfig, PlanIdentifiers


def _normalise(value: Any) -> Any:
    if type(value) in (str, int, bool) or value is None:
        return value
    if is_dataclass(value) and not isinstance(value, type):
        # json.dumps sorts the keys. Avoid a deep copy of every appliance per plan.
        return {f.name: _normalise(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {
            str(key): _normalise(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, list | tuple):
        return [_normalise(item) for item in value]
    if isinstance(value, float):
        rounded = round(value, 8)
        return int(rounded) if rounded.is_integer() else rounded
    return value


def configuration_hash(config: PlanConfig | dict[str, Any], **overrides: Any) -> str:
    payload = _normalise(config)
    payload.update({key: _normalise(value) for key, value in overrides.items()})
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def plan_family_id(city: str, system_size_kw: float, battery_size_kwh: float) -> str:
    city_slug = "".join(
        character.lower() if character.isalnum() else "-" for character in city.strip()
    ).strip("-")
    family = f"{city_slug}|solar={system_size_kw:.3f}|battery={battery_size_kwh:.3f}"
    digest = hashlib.sha256(family.encode("utf-8")).hexdigest()[:12]
    return f"plan-{digest}"


def parent_plan_id(config: PlanConfig, system_size_kw: float) -> str:
    digest = configuration_hash(
        config,
        selected_system_size_kw=system_size_kw,
        battery_required=False,
        battery_purpose=BatteryPurpose.NONE,
        battery_size_kwh=0.0,
        battery_total_cost_pkr=0.0,
    )[:16]
    return f"parent-{digest}"


def build_identifiers(
    config: PlanConfig, system_size_kw: float, battery_size_kwh: float
) -> PlanIdentifiers:
    return PlanIdentifiers(
        configuration_hash=configuration_hash(
            config,
            evaluated_system_size_kw=system_size_kw,
            evaluated_battery_size_kwh=battery_size_kwh,
        ),
        plan_family_id=plan_family_id(config.city, system_size_kw, battery_size_kwh),
        run_id=f"run-{uuid.uuid4()}",
        parent_plan_id=parent_plan_id(config, system_size_kw),
    )
