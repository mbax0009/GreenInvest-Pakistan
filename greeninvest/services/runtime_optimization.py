"""Bounded interactive caches for GreenInvest's immutable price catalogue."""

from __future__ import annotations

import inspect
import os
import sys
from collections import OrderedDict
from collections.abc import Callable
from functools import lru_cache
from threading import RLock
from typing import Any, cast

_ENABLED = False
_LOCK = RLock()
_LEAN_MEMORY = os.getenv("GREENINVEST_MEMORY_PROFILE", "balanced").casefold() == "lean"
_MAX_CATALOGUES = 1 if _LEAN_MEMORY else 2
_MAX_MATCHING_RESULTS = 64 if _LEAN_MEMORY else 128
_MAX_PRICE_RESULTS = 512 if _LEAN_MEMORY else 1024
_MAX_COMPONENT_RESULTS = 256 if _LEAN_MEMORY else 512
_catalogues: OrderedDict[tuple[int, str, str], Any] = OrderedDict()


def _catalogue_token(catalogue: Any) -> tuple[int, str, str]:
    return (
        id(catalogue),
        str(catalogue.metadata.active_records_sha256),
        str(catalogue.metadata.file_sha256),
    )


def _register_catalogue(catalogue: Any) -> tuple[int, str, str]:
    token = _catalogue_token(catalogue)
    with _LOCK:
        _catalogues[token] = catalogue
        _catalogues.move_to_end(token)
        while len(_catalogues) > _MAX_CATALOGUES:
            _catalogues.popitem(last=False)
    return token


def _catalogue_for(token: tuple[int, str, str]) -> Any:
    with _LOCK:
        catalogue = _catalogues.get(token)
    if catalogue is None:
        raise RuntimeError("The active price catalogue cache was refreshed.")
    return catalogue


def enable_runtime_optimizations() -> None:
    """Remove repeated catalogue scans while keeping memory strictly bounded."""

    global _ENABLED
    if _ENABLED:
        return
    with _LOCK:
        if _ENABLED:
            return

        from greeninvest.services import cost_catalogue_service as catalogue_service
        from greeninvest.services import cost_service

        active_records_descriptor = inspect.getattr_static(
            catalogue_service.CostCatalogue,
            "active_records",
        )
        if not isinstance(active_records_descriptor, property):
            raise RuntimeError("CostCatalogue.active_records is unavailable.")
        original_active_records = cast(
            Callable[[Any], tuple[Any, ...]],
            active_records_descriptor.fget,
        )
        if original_active_records is None:
            raise RuntimeError("CostCatalogue.active_records is unavailable.")

        original_matching_records = cast(
            Callable[..., tuple[Any, ...]],
            catalogue_service._matching_records,
        )
        original_find_price = cast(
            Callable[..., Any],
            catalogue_service.find_price,
        )
        original_panel_rate = cast(
            Callable[[Any], float],
            cost_service.panel_price_pkr_per_watt,
        )
        original_panel_cost = cast(
            Callable[[Any, float], Any],
            cost_service.estimate_panel_cost,
        )
        original_balance_of_system = cast(
            Callable[[Any, float], Any],
            cost_service.estimate_balance_of_system_cost,
        )
        original_battery_cost = cast(
            Callable[..., Any],
            cost_service.estimate_battery_cost,
        )
        component_cache: OrderedDict[tuple[Any, ...], Any] = OrderedDict()

        def component_result(key: tuple[Any, ...], factory: Callable[[], Any]) -> Any:
            with _LOCK:
                cached = component_cache.get(key)
                if cached is not None:
                    component_cache.move_to_end(key)
                    return cached
            result = factory()
            with _LOCK:
                component_cache[key] = result
                component_cache.move_to_end(key)
                while len(component_cache) > _MAX_COMPONENT_RESULTS:
                    component_cache.popitem(last=False)
            return result

        def active_records(catalogue: Any) -> tuple[Any, ...]:
            token = _register_catalogue(catalogue)
            cached = getattr(catalogue, "_gi_active_records", None)
            if cached is not None:
                return cast(tuple[Any, ...], cached)
            return _active_records_for(token)

        @lru_cache(maxsize=_MAX_CATALOGUES)
        def _active_records_for(token: tuple[int, str, str]) -> tuple[Any, ...]:
            return original_active_records(_catalogue_for(token))

        @lru_cache(maxsize=_MAX_MATCHING_RESULTS)
        def _matching_records_for(
            token: tuple[int, str, str],
            equipment_type: str,
            technology: str,
            size_unit: str,
            region: str,
        ) -> tuple[Any, ...]:
            return original_matching_records(
                _catalogue_for(token),
                equipment_type=equipment_type,
                technology=technology,
                size_unit=size_unit,
                region=region,
            )

        def matching_records(
            catalogue: Any,
            *,
            equipment_type: str,
            technology: str,
            size_unit: str,
            region: str,
        ) -> tuple[Any, ...]:
            token = _register_catalogue(catalogue)
            return _matching_records_for(
                token,
                equipment_type,
                technology,
                size_unit,
                region,
            )

        @lru_cache(maxsize=_MAX_PRICE_RESULTS)
        def _find_price_for(
            token: tuple[int, str, str],
            equipment_type: str,
            requested_size: float,
            size_unit: str,
            technology: str,
            region: str,
        ) -> Any:
            return original_find_price(
                _catalogue_for(token),
                equipment_type=equipment_type,
                requested_size=requested_size,
                size_unit=size_unit,
                technology=technology,
                region=region,
            )

        def find_price(
            catalogue: Any,
            *,
            equipment_type: str,
            requested_size: float,
            size_unit: str,
            technology: str,
            region: str = "Pakistan",
        ) -> Any:
            token = _register_catalogue(catalogue)
            return _find_price_for(
                token,
                equipment_type,
                requested_size,
                size_unit,
                technology,
                region,
            )

        def panel_rate(catalogue: Any) -> float:
            token = _register_catalogue(catalogue)
            return cast(
                float,
                component_result(
                    ("panel-rate", token),
                    lambda: original_panel_rate(catalogue),
                ),
            )

        def panel_cost(catalogue: Any, solar_capacity_kw: float) -> Any:
            token = _register_catalogue(catalogue)
            return component_result(
                ("panel-cost", token, float(solar_capacity_kw)),
                lambda: original_panel_cost(catalogue, solar_capacity_kw),
            )

        def balance_of_system(catalogue: Any, solar_capacity_kw: float) -> Any:
            token = _register_catalogue(catalogue)
            return component_result(
                ("balance-of-system", token, float(solar_capacity_kw)),
                lambda: original_balance_of_system(catalogue, solar_capacity_kw),
            )

        def battery_cost(
            config: Any,
            catalogue: Any,
            size_kwh: float,
            *,
            selected: bool = False,
        ) -> Any:
            if selected:
                return original_battery_cost(
                    config,
                    catalogue,
                    size_kwh,
                    selected=selected,
                )
            token = _register_catalogue(catalogue)
            technology = config.quote_battery_chemistry.strip() or "LiFePO4"
            pricing_key = (
                config.equipment_pricing_mode,
                config.equipment_price_tier,
                config.market_snapshot_id,
                config.market_battery_id,
                config.manual_battery_rate,
            )
            return component_result(
                (
                    "battery-cost",
                    token,
                    float(size_kwh),
                    technology.casefold(),
                    pricing_key,
                ),
                lambda: original_battery_cost(
                    config,
                    catalogue,
                    size_kwh,
                    selected=False,
                ),
            )

        catalogue_class = cast(Any, catalogue_service.CostCatalogue)
        catalogue_module = cast(Any, catalogue_service)
        cost_module = cast(Any, cost_service)
        catalogue_class.active_records = property(active_records)
        catalogue_module._matching_records = matching_records
        catalogue_module.find_price = find_price
        cost_module.find_price = find_price
        cost_module.panel_price_pkr_per_watt = panel_rate
        cost_module.estimate_panel_cost = panel_cost
        cost_module.estimate_balance_of_system_cost = balance_of_system
        cost_module.estimate_battery_cost = battery_cost

        data_service = sys.modules.get("greeninvest.services.data_service")
        if data_service is not None:
            data_module = cast(Any, data_service)
            data_module.find_price = find_price

        _ENABLED = True


__all__ = ["enable_runtime_optimizations"]
