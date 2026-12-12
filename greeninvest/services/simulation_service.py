from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from greeninvest.core.identifiers import configuration_hash
from greeninvest.core.models import EstimateMode, PlanConfig
from greeninvest.core.solar_model import calculate_screening_plan


@dataclass(frozen=True)
class SimulationResult:
    runs: pd.DataFrame
    assumptions: pd.DataFrame
    valid_runs: int
    failed_runs: int
    random_seed: int
    estimated_positive_npv_frequency_percent: float
    standard_error_percentage_points: float
    confidence_interval_low_percent: float
    confidence_interval_high_percent: float
    convergence_indicator: str
    requested_runs: int = 0
    payback_within_target_frequency_percent: float = math.nan
    npv_p10_pkr: float = math.nan
    npv_median_pkr: float = math.nan
    npv_p90_pkr: float = math.nan
    annual_bill_p10_pkr: float = math.nan
    annual_bill_median_pkr: float = math.nan
    annual_bill_p90_pkr: float = math.nan
    leading_drivers: tuple[str, ...] = ()
    driver_correlations: tuple[tuple[str, float], ...] = ()
    warning: str = "Uncertainty analysis is a screening range, not a prediction."


def assumption_table() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Variable": "Solar resource",
                "Distribution": "Triangular multiplier",
                "Lower": 0.90,
                "Central": 1.00,
                "Upper": 1.10,
                "Rationale": "Screening allowance for annual resource variability.",
                "Correlation group": "Solar performance",
            },
            {
                "Variable": "System availability and shading",
                "Distribution": "Correlated triangular loss",
                "Lower": -2.0,
                "Central": 0.0,
                "Upper": 6.0,
                "Rationale": "Unmeasured downtime and shading uncertainty.",
                "Correlation group": "Solar performance",
            },
            {
                "Variable": "Annual consumption",
                "Distribution": "Triangular multiplier",
                "Lower": 0.90,
                "Central": 1.00,
                "Upper": 1.15,
                "Rationale": "Bill variability and demand growth uncertainty.",
                "Correlation group": "Demand",
            },
            {
                "Variable": "Grid tariff and escalation",
                "Distribution": "Shared triangular outlook factor",
                "Lower": 0.80,
                "Central": 1.00,
                "Upper": 1.30,
                "Rationale": "Tariff level and escalation are positively correlated.",
                "Correlation group": "Tariff outlook",
            },
            {
                "Variable": "Export value",
                "Distribution": "Triangular multiplier",
                "Lower": 0.00,
                "Central": 1.00,
                "Upper": 1.20,
                "Rationale": "Includes a zero-export-compensation stress case.",
                "Correlation group": "Export rules",
            },
            {
                "Variable": "Installation cost overrun",
                "Distribution": "Triangular multiplier",
                "Lower": 1.00,
                "Central": 1.03,
                "Upper": 1.15,
                "Rationale": "Allowance for quote exclusions and project overrun.",
                "Correlation group": "Equipment cost",
            },
            {
                "Variable": "Battery and replacement cost",
                "Distribution": "Shared triangular multiplier",
                "Lower": 0.80,
                "Central": 1.00,
                "Upper": 1.30,
                "Rationale": "Battery purchase and replacement costs are correlated.",
                "Correlation group": "Equipment cost",
            },
            {
                "Variable": "Battery degradation",
                "Distribution": "Triangular annual percentage multiplier",
                "Lower": 0.70,
                "Central": 1.00,
                "Upper": 1.50,
                "Rationale": "Cell ageing, temperature, and dispatch are uncertain in a monthly model.",
                "Correlation group": "Battery ageing",
            },
            {
                "Variable": "Replacement timing",
                "Distribution": "Discrete year shift",
                "Lower": -2,
                "Central": 0,
                "Upper": 2,
                "Rationale": "Technical end-of-life is not the same as warranty expiry.",
                "Correlation group": "Battery ageing",
            },
            {
                "Variable": "Financing rate",
                "Distribution": "Triangular percentage multiplier",
                "Lower": 0.80,
                "Central": 1.00,
                "Upper": 1.25,
                "Rationale": "Financing terms may change before purchase.",
                "Correlation group": "Financing",
            },
        ]
    )


def run_uncertainty(
    config: PlanConfig,
    pvout_kwh_per_kw_year: float,
    simulations: int = 300,
    random_seed: int | None = None,
) -> SimulationResult:
    seed = (
        random_seed
        if random_seed is not None
        else int(configuration_hash(config)[:8], 16)
    )
    rng = np.random.default_rng(seed)
    rows: list[dict[str, float | int | str]] = []
    sampled_columns = (
        "run",
        "solar_resource_multiplier",
        "additional_performance_loss_points",
        "consumption_multiplier",
        "detailed_schedule_multiplier",
        "tariff_outlook_multiplier",
        "export_value_multiplier",
        "installation_cost_multiplier",
        "equipment_cost_multiplier",
        "battery_degradation_multiplier",
        "replacement_year_shift",
        "financing_rate_multiplier",
    )
    failed = 0

    for run in range(1, simulations + 1):
        solar_factor = rng.triangular(0.90, 1.0, 1.10)
        performance_outlook = rng.triangular(-2.0, 0.0, 6.0)
        demand_factor = rng.triangular(0.90, 1.0, 1.15)
        detailed_schedule_factor = (
            rng.triangular(0.90, 1.0, 1.10)
            if config.estimate_mode == EstimateMode.DETAILED
            else 1.0
        )
        tariff_outlook = rng.triangular(0.80, 1.0, 1.30)
        export_factor = rng.triangular(0.0, 1.0, 1.20)
        installation_factor = rng.triangular(1.0, 1.03, 1.15)
        equipment_cost_factor = rng.triangular(0.80, 1.0, 1.30)
        degradation_factor = rng.triangular(0.70, 1.0, 1.50)
        replacement_year_shift = int(rng.integers(-2, 3))
        financing_rate_factor = rng.triangular(0.80, 1.0, 1.25)

        trial_losses = replace(
            config.losses,
            shading_percent=max(0, config.losses.shading_percent + performance_outlook),
            availability_percent=max(
                0, config.losses.availability_percent + performance_outlook / 2
            ),
        )
        trial_replacements = replace(
            config.replacements,
            inverter_replacement_cost_pkr=(
                config.replacements.inverter_replacement_cost_pkr
                * equipment_cost_factor
            ),
            battery_replacement_cost_pkr=(
                config.replacements.battery_replacement_cost_pkr * equipment_cost_factor
            ),
            battery_replacement_year=max(
                1,
                config.replacements.battery_replacement_year + replacement_year_shift,
            ),
        )
        trial = replace(
            config,
            monthly_consumption_kwh=tuple(
                value * demand_factor * detailed_schedule_factor
                for value in config.monthly_consumption_kwh
            ),
            solar_quote_pkr=config.solar_quote_pkr * installation_factor,
            battery_total_cost_pkr=(
                config.battery_total_cost_pkr * equipment_cost_factor
            ),
            battery_degradation_percent=(
                config.battery_degradation_percent * degradation_factor
            ),
            import_tariff_pkr_kwh=(config.import_tariff_pkr_kwh * tariff_outlook),
            tariff_escalation_percent=max(
                -99,
                config.tariff_escalation_percent + (tariff_outlook - 1) * 20,
            ),
            export_rate_pkr_kwh=(config.export_rate_pkr_kwh * export_factor),
            losses=trial_losses,
            replacements=trial_replacements,
            financing=replace(
                config.financing,
                annual_rate_percent=(
                    config.financing.annual_rate_percent * financing_rate_factor
                ),
            ),
        )
        sampled = {
            "run": run,
            "solar_resource_multiplier": solar_factor,
            "additional_performance_loss_points": performance_outlook,
            "consumption_multiplier": demand_factor,
            "detailed_schedule_multiplier": detailed_schedule_factor,
            "tariff_outlook_multiplier": tariff_outlook,
            "export_value_multiplier": export_factor,
            "installation_cost_multiplier": installation_factor,
            "equipment_cost_multiplier": equipment_cost_factor,
            "battery_degradation_multiplier": degradation_factor,
            "replacement_year_shift": replacement_year_shift,
            "financing_rate_multiplier": financing_rate_factor,
        }
        try:
            result = calculate_screening_plan(
                trial,
                pvout_kwh_per_kw_year * solar_factor,
                solar_cost_pkr=trial.solar_quote_pkr,
                battery_size_kwh=(
                    trial.battery_size_kwh if trial.battery_required else 0
                ),
                battery_cost_pkr=(
                    trial.battery_total_cost_pkr if trial.battery_required else 0
                ),
            )
            solar_only = calculate_screening_plan(
                replace(trial, battery_required=False),
                pvout_kwh_per_kw_year * solar_factor,
                solar_cost_pkr=trial.solar_quote_pkr,
                battery_size_kwh=0,
                battery_cost_pkr=0,
            )
            rows.append(
                {
                    **sampled,
                    "npv_pkr": result.cash_npv_pkr,
                    "simple_payback_years": result.simple_payback_years,
                    "discounted_payback_years": result.discounted_payback_years,
                    "export_share_percent": result.export_share_percent,
                    "incremental_battery_npv_pkr": (
                        result.cash_npv_pkr - solar_only.cash_npv_pkr
                    ),
                    "annual_bill_after_solar_pkr": result.first_year_bill_after_pkr,
                    "upfront_cost_pkr": result.upfront_cost_pkr,
                    "configuration_hash": result.identifiers.configuration_hash,
                }
            )
        except (ValueError, ArithmeticError, OverflowError) as error:
            failed += 1
            rows.append(
                {
                    **sampled,
                    "error": f"{type(error).__name__}: {error}",
                }
            )

    frame = pd.DataFrame(rows)
    if "npv_pkr" in frame.columns:
        valid = frame[frame["npv_pkr"].notna()].copy()
        assumptions = valid.reindex(columns=sampled_columns).reset_index(drop=True)
    else:
        valid = pd.DataFrame(columns=["npv_pkr"])
        assumptions = pd.DataFrame(columns=sampled_columns)
    valid_count = len(valid)
    if valid_count:
        frequency = float((valid["npv_pkr"] > 0).mean())
        standard_error = math.sqrt(frequency * (1 - frequency) / valid_count)
        margin = 1.96 * standard_error
        low = max(0, frequency - margin)
        high = min(1, frequency + margin)
        payback_frequency = float(
            (valid["simple_payback_years"] <= config.maximum_payback_years).mean()
        )
        npv_quantiles = valid["npv_pkr"].quantile([0.1, 0.5, 0.9])
        bill_quantiles = valid["annual_bill_after_solar_pkr"].quantile([0.1, 0.5, 0.9])
        numeric_drivers = [
            column
            for column in (
                "solar_resource_multiplier",
                "additional_performance_loss_points",
                "consumption_multiplier",
                "detailed_schedule_multiplier",
                "tariff_outlook_multiplier",
                "export_value_multiplier",
                "installation_cost_multiplier",
                "equipment_cost_multiplier",
                "battery_degradation_multiplier",
                "replacement_year_shift",
                "financing_rate_multiplier",
            )
            if column in valid
        ]
        varying_drivers = [
            column
            for column in numeric_drivers
            if valid[column].nunique(dropna=True) > 1
        ]
        if valid["npv_pkr"].nunique(dropna=True) > 1 and varying_drivers:
            correlations = valid[varying_drivers].corrwith(valid["npv_pkr"]).dropna()
            correlation_order = correlations.abs().sort_values(ascending=False).index
            driver_correlations = tuple(
                (str(name), float(correlations.loc[name])) for name in correlation_order
            )
            leading_drivers = tuple(name for name, _ in driver_correlations[:4])
        else:
            leading_drivers = ()
            driver_correlations = ()
    else:
        frequency = standard_error = low = high = math.nan
        payback_frequency = math.nan
        npv_quantiles = pd.Series({0.1: math.nan, 0.5: math.nan, 0.9: math.nan})
        bill_quantiles = pd.Series({0.1: math.nan, 0.5: math.nan, 0.9: math.nan})
        leading_drivers = ()
        driver_correlations = ()
    if valid_count < 100:
        convergence = "Too few valid runs"
    elif standard_error <= 0.03:
        convergence = "Screening frequency is reasonably stable"
    else:
        convergence = "More runs are recommended"
    return SimulationResult(
        runs=frame,
        assumptions=assumptions,
        valid_runs=valid_count,
        failed_runs=failed,
        random_seed=seed,
        estimated_positive_npv_frequency_percent=frequency * 100,
        standard_error_percentage_points=standard_error * 100,
        confidence_interval_low_percent=low * 100,
        confidence_interval_high_percent=high * 100,
        convergence_indicator=convergence,
        requested_runs=simulations,
        payback_within_target_frequency_percent=payback_frequency * 100,
        npv_p10_pkr=float(npv_quantiles.loc[0.1]),
        npv_median_pkr=float(npv_quantiles.loc[0.5]),
        npv_p90_pkr=float(npv_quantiles.loc[0.9]),
        annual_bill_p10_pkr=float(bill_quantiles.loc[0.1]),
        annual_bill_median_pkr=float(bill_quantiles.loc[0.5]),
        annual_bill_p90_pkr=float(bill_quantiles.loc[0.9]),
        leading_drivers=leading_drivers,
        driver_correlations=driver_correlations,
        warning=(
            "Uncertainty analysis varies detailed appliance schedules and "
            "financial assumptions; it is a screening range, not a prediction."
            if config.estimate_mode == EstimateMode.DETAILED
            else "Uncertainty analysis is a screening range, not a prediction."
        ),
    )


def run_sensitivity(config: PlanConfig, pvout_kwh_per_kw_year: float) -> pd.DataFrame:
    base = calculate_screening_plan(
        config,
        pvout_kwh_per_kw_year,
        battery_size_kwh=(config.battery_size_kwh if config.battery_required else 0),
        battery_cost_pkr=(
            config.battery_total_cost_pkr if config.battery_required else 0
        ),
    )
    tests = [
        ("Grid tariff", "import_tariff_pkr_kwh", 0.80, 1.20, "PKR/kWh"),
        ("Export value", "export_rate_pkr_kwh", 0.0, 1.20, "PKR/kWh"),
        ("Solar quotation", "solar_quote_pkr", 0.85, 1.15, "PKR"),
        ("Annual demand", "demand", 0.90, 1.15, "kWh/year"),
        ("Solar resource", "pvout", 0.90, 1.10, "kWh/kW/year"),
        ("Shading loss", "shading", 0.50, 1.75, "%"),
    ]
    if config.battery_required:
        tests.append(("Battery cost", "battery_total_cost_pkr", 0.75, 1.25, "PKR"))
    rows = []
    for label, field, low_factor, high_factor, unit in tests:
        if field == "demand":
            base_input = config.annual_consumption_kwh
        elif field == "pvout":
            base_input = pvout_kwh_per_kw_year
        elif field == "shading":
            base_input = config.losses.shading_percent
        else:
            base_input = float(getattr(config, field))
        values = []
        for case, factor in (("Lower case", low_factor), ("Upper case", high_factor)):
            trial = config
            pvout = pvout_kwh_per_kw_year
            if field == "demand":
                trial = replace(
                    trial,
                    monthly_consumption_kwh=tuple(
                        value * factor for value in config.monthly_consumption_kwh
                    ),
                )
            elif field == "pvout":
                pvout *= factor
            elif field == "shading":
                trial = replace(
                    trial,
                    losses=replace(
                        config.losses,
                        shading_percent=config.losses.shading_percent * factor,
                    ),
                )
            else:
                trial = replace(
                    trial,
                    **{field: getattr(config, field) * factor},
                )
            result = calculate_screening_plan(
                trial,
                pvout,
                solar_cost_pkr=trial.solar_quote_pkr,
                battery_size_kwh=(
                    trial.battery_size_kwh if trial.battery_required else 0
                ),
                battery_cost_pkr=(
                    trial.battery_total_cost_pkr if trial.battery_required else 0
                ),
            )
            values.append((case, factor, base_input * factor, result.cash_npv_pkr))
        rows.append(
            {
                "Driver": label,
                "Input unit": unit,
                "Base input": base_input,
                "Lower input": values[0][2],
                "Upper input": values[1][2],
                "Lower multiplier": values[0][1],
                "Upper multiplier": values[1][1],
                "Lower-case NPV": values[0][3],
                "Base NPV": base.cash_npv_pkr,
                "Upper-case NPV": values[1][3],
                "Lower NPV change": values[0][3] - base.cash_npv_pkr,
                "Upper NPV change": values[1][3] - base.cash_npv_pkr,
                "NPV swing": abs(values[1][3] - values[0][3]),
            }
        )
    return pd.DataFrame(rows).sort_values("NPV swing", ascending=False)
