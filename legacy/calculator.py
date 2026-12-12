from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class SelfConsumptionCase(StrEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    MAXIMUM = "Max"


SELF_CONSUMPTION_MAP = {
    case.value: value
    for case, value in (
        (SelfConsumptionCase.LOW, 0.45),
        (SelfConsumptionCase.MEDIUM, 0.60),
        (SelfConsumptionCase.HIGH, 0.80),
        (SelfConsumptionCase.MAXIMUM, 0.90),
    )
}
SELF_CONSUMPTION_CASES = tuple(SELF_CONSUMPTION_MAP)


DEFAULT_MONTHLY_CONSUMPTION = {
    1: 120,
    2: 240,
    3: 350,
    4: 480,
    5: 600,
    6: 720,
    7: 850,
    8: 960,
    10: 1200,
    15: 1800,
    20: 2400,
}


DEFAULT_INSTALLATION_COST_PER_KW = {
    1: 150000,
    2: 125000,
    3: 116666.6667,
    4: 100000,
    5: 110000,
    6: 108333.3333,
    7: 121428.5714,
    8: 112500,
    10: 120000,
    15: 93333.33333,
    20: 90000,
}
DEFAULT_TOTAL_INSTALLATION_COST = {
    1: 150000,
    2: 250000,
    3: 350000,
    4: 400000,
    5: 550000,
    6: 650000,
    7: 850000,
    8: 900000,
    10: 1200000,
    15: 1400000,
    20: 1800000,
}


def get_default_total_installation_cost(system_size_kw: float) -> float:
    if system_size_kw in DEFAULT_TOTAL_INSTALLATION_COST:
        return DEFAULT_TOTAL_INSTALLATION_COST[system_size_kw]
    return get_default_installation_cost_per_kw(system_size_kw) * system_size_kw


@dataclass
class SolarProjectInput:
    city: str
    province: str
    system_size_kw: float
    pvout_kwh_per_kw_year: float
    customer_type: str = "Household"
    self_consumption_case: str = "Medium"
    monthly_consumption_kwh: float | None = None
    installation_cost_pkr_per_kw: float | None = None
    total_installation_cost_pkr: float | None = None
    import_tariff_pkr_kwh: float = 55
    export_rate_pkr_kwh: float = 11
    maintenance_percent_per_year: float = 1
    panel_degradation_percent: float = 0.5
    carbon_factor_kgco2_kwh: float = 0.5
    project_lifetime_years: int = 10
    tariff_escalation_percent: float = 0
    export_rate_escalation_percent: float = 0
    maintenance_escalation_percent: float = 0
    discount_rate_percent: float = 0
    battery_enabled: bool = False
    battery_size_kwh: float = 0
    battery_total_cost_pkr: float | None = None
    battery_cost_pkr_per_kwh: float | None = None
    battery_round_trip_efficiency_percent: float = 90
    battery_depth_of_discharge_percent: float = 80
    battery_cycles_per_year: float = 300
    battery_degradation_percent_per_year: float = 2


@dataclass
class SolarProjectResult:
    city: str
    scenario_id: str
    province: str
    customer_type: str
    system_size_kw: float
    system_size_label: str
    pvout_kwh_per_kw_year: float
    monthly_consumption_kwh: float
    annual_consumption_kwh: float
    self_consumption_case: str
    self_consumption_percent: float
    target_monthly_self_consumed_kwh: float
    self_consumption_feasible: str
    required_monthly_consumption_for_target_self_use_kwh: float
    monthly_consumption_gap_for_target_self_use_kwh: float
    self_consumption_feasibility_ratio: float
    load_limited_extra_export_kwh_year: float
    installation_cost_pkr_per_kw: float
    total_installation_cost_pkr: float
    first_year_generation_kwh: float
    first_year_self_consumed_kwh: float
    first_year_exported_kwh: float
    first_year_export_share: float
    first_year_self_consumption_savings_pkr: float
    first_year_export_credit_pkr: float
    first_year_gross_benefit_pkr: float
    first_year_maintenance_cost_pkr: float
    first_year_net_benefit_pkr: float
    first_year_direct_self_consumed_kwh: float
    first_year_battery_discharge_to_load_kwh: float
    first_year_solar_used_to_charge_battery_kwh: float
    first_year_battery_losses_kwh: float
    first_year_exported_without_battery_kwh: float
    payback_years: float
    lifetime_gross_benefit_pkr: float
    lifetime_maintenance_cost_pkr: float
    lifetime_net_benefit_before_installation_pkr: float
    lifetime_net_savings_after_installation_pkr: float
    battery_enabled: bool
    battery_size_kwh: float
    battery_total_cost_pkr: float
    battery_cost_pkr_per_kwh: float
    battery_usable_capacity_kwh: float
    battery_round_trip_efficiency_percent: float
    battery_depth_of_discharge_percent: float
    battery_cycles_per_year: float
    battery_degradation_percent_per_year: float
    total_project_cost_pkr: float
    roi_percent: float
    npv_pkr: float
    irr_percent: float | None
    discounted_payback_years: float
    lcoe_pkr_kwh: float
    benefit_cost_ratio: float
    lifetime_generation_kwh: float
    lifetime_self_consumed_kwh: float
    lifetime_exported_kwh: float
    lifetime_carbon_avoided_kgco2: float
    annual_carbon_avoided_tonnes_first_year: float
    lifetime_carbon_avoided_tonnes: float
    best_use_case: str
    risk_flags: list[str]
    scenario_interpretation: str
    policy_risk: str
    payback_score: int
    savings_score: int
    roi_score: int
    affordability_score: int
    npv_score: int
    investment_grade: str
    recommendation: str
    carbon_score: int
    feasibility_score: int
    policy_risk_score: int
    final_viability_score: int
    viability_rating: str
    model_result_check: str
    profitability_status: str
    assumptions_used: dict[str, float]
    annual_cashflows: list[dict[str, float]]


def clamp(value: float, lower: float = 0, upper: float = 100) -> float:
    return max(lower, min(upper, value))


def percentage_to_decimal(value: float) -> float:
    return value / 100


def get_default_monthly_consumption(system_size_kw: float) -> float:
    if system_size_kw in DEFAULT_MONTHLY_CONSUMPTION:
        return DEFAULT_MONTHLY_CONSUMPTION[system_size_kw]
    return system_size_kw * 120


def get_default_installation_cost_per_kw(system_size_kw: float) -> float:
    if system_size_kw in DEFAULT_INSTALLATION_COST_PER_KW:
        return DEFAULT_INSTALLATION_COST_PER_KW[system_size_kw]
    if system_size_kw < 5:
        return 183333
    if system_size_kw < 10:
        return 170000
    if system_size_kw < 15:
        return 155000
    if system_size_kw < 20:
        return 150000
    return 145000


def get_policy_risk(actual_export_share: float) -> str:
    if actual_export_share <= 0.10:
        return "Low"
    if actual_export_share <= 0.20:
        return "Medium Low"
    if actual_export_share <= 0.40:
        return "Medium High"
    return "High"


def payback_score(payback_years: float) -> int:
    if payback_years == math.inf or payback_years <= 0:
        return 0
    if payback_years <= 1:
        return 100
    if payback_years <= 2:
        return 85
    if payback_years <= 3:
        return 70
    if payback_years <= 4:
        return 55
    if payback_years <= 5:
        return 40
    if payback_years <= 7:
        return 20
    return 0


def savings_score(lifetime_net_savings_pkr: float) -> int:
    if lifetime_net_savings_pkr <= 0:
        return 0
    if lifetime_net_savings_pkr >= 9_000_000:
        return 100
    if lifetime_net_savings_pkr >= 7_000_000:
        return 90
    if lifetime_net_savings_pkr >= 5_000_000:
        return 80
    if lifetime_net_savings_pkr >= 4_000_000:
        return 70
    if lifetime_net_savings_pkr >= 3_000_000:
        return 60
    if lifetime_net_savings_pkr >= 2_000_000:
        return 50
    if lifetime_net_savings_pkr >= 1_000_000:
        return 40
    if lifetime_net_savings_pkr >= 500_000:
        return 20
    return 5


def roi_score(roi_percent: float) -> int:
    if roi_percent < 0:
        return 0
    if roi_percent >= 350:
        return 100
    if roi_percent >= 300:
        return 80
    if roi_percent >= 250:
        return 70
    if roi_percent >= 200:
        return 60
    if roi_percent >= 150:
        return 40
    if roi_percent >= 100:
        return 20
    if roi_percent >= 50:
        return 10
    return 0


def carbon_score(annual_carbon_avoided_tonnes: float) -> int:
    if annual_carbon_avoided_tonnes >= 15:
        return 100
    if annual_carbon_avoided_tonnes >= 10:
        return 80
    if annual_carbon_avoided_tonnes >= 5:
        return 60
    if annual_carbon_avoided_tonnes >= 2:
        return 40
    return 20


def feasibility_score(
    annual_consumption_kwh: float,
    annual_generation_kwh: float,
    self_consumption_percent: float,
) -> int:
    target_self_consumed_kwh_year = annual_generation_kwh * self_consumption_percent
    if target_self_consumed_kwh_year <= 0:
        return 0
    if annual_consumption_kwh >= target_self_consumed_kwh_year:
        return 100
    return round((annual_consumption_kwh / target_self_consumed_kwh_year) * 60)


def policy_risk_score(actual_export_share: float) -> int:
    return round(clamp(100 - actual_export_share * 100))


def final_viability_score(
    payback_score_value: int,
    savings_score_value: int,
    roi_score_value: int,
    npv_score_value: int,
    carbon_score_value: int,
    feasibility_score_value: int,
    policy_risk_score_value: int,
    affordability_score_value: int,
) -> int:
    raw_score = (
        0.20 * payback_score_value
        + 0.15 * savings_score_value
        + 0.15 * roi_score_value
        + 0.10 * npv_score_value
        + 0.10 * carbon_score_value
        + 0.10 * feasibility_score_value
        + 0.10 * policy_risk_score_value
        + 0.10 * affordability_score_value
    )

    if feasibility_score_value < 70:
        raw_score = min(75, raw_score)

    return round(clamp(raw_score))


def viability_rating(score: int) -> str:
    if score >= 90:
        return "Excellent"
    if score >= 80:
        return "Very Good"
    if score >= 70:
        return "Good"
    if score >= 60:
        return "Poor"
    if score >= 50:
        return "Risky"
    if score >= 40:
        return "Extremely risky"
    return "Not viable"


def model_result_check(
    rating: str,
    feasibility_score_value: int,
    policy_risk_score_value: int,
    payback_years: float,
    final_score: int,
) -> str:
    if rating == "Excellent" and feasibility_score_value < 70:
        return "Check: excellent but weak feasibility"
    if rating == "Excellent" and policy_risk_score_value < 50:
        return "Check: excellent but high export risk"
    if payback_years > 7 and final_score > 75:
        return "Check: high score despite long payback"
    return "OK"


def validate_inputs(project: SolarProjectInput) -> None:
    if not project.city.strip():
        raise ValueError("City is required.")
    if not project.province.strip():
        raise ValueError("Province is required.")
    if project.system_size_kw <= 0:
        raise ValueError("System size must be greater than 0.")
    if project.pvout_kwh_per_kw_year <= 0:
        raise ValueError("PVOUT must be greater than 0.")
    if project.self_consumption_case not in SELF_CONSUMPTION_MAP:
        raise ValueError(
            f"Self-consumption case must be one of {list(SELF_CONSUMPTION_MAP)}."
        )
    if (
        project.monthly_consumption_kwh is not None
        and project.monthly_consumption_kwh <= 0
    ):
        raise ValueError("Monthly consumption must be greater than 0.")
    if (
        project.installation_cost_pkr_per_kw is not None
        and project.installation_cost_pkr_per_kw <= 0
    ):
        raise ValueError("Installation cost per kW must be greater than 0.")
    if (
        project.total_installation_cost_pkr is not None
        and project.total_installation_cost_pkr <= 0
    ):
        raise ValueError("Total installation cost must be greater than 0.")
    if project.import_tariff_pkr_kwh < 0:
        raise ValueError("Import tariff cannot be negative.")
    if project.export_rate_pkr_kwh < 0:
        raise ValueError("Export rate cannot be negative.")
    if project.maintenance_percent_per_year < 0:
        raise ValueError("Maintenance percentage cannot be negative.")
    if (
        project.panel_degradation_percent < 0
        or project.panel_degradation_percent >= 100
    ):
        raise ValueError("Panel degradation must be between 0 and 100.")
    if project.carbon_factor_kgco2_kwh < 0:
        raise ValueError("Carbon factor cannot be negative.")
    if project.project_lifetime_years <= 0:
        raise ValueError("Project lifetime must be greater than 0.")
    if project.discount_rate_percent < 0:
        raise ValueError("Discount rate cannot be negative.")
    if project.tariff_escalation_percent <= -100:
        raise ValueError("Tariff escalation must be greater than -100%.")
    if project.export_rate_escalation_percent <= -100:
        raise ValueError("Export-rate escalation must be greater than -100%.")
    if project.maintenance_escalation_percent <= -100:
        raise ValueError("Maintenance escalation must be greater than -100%.")
    if project.battery_size_kwh < 0:
        raise ValueError("Battery size cannot be negative.")
    if not 0 < project.battery_round_trip_efficiency_percent <= 100:
        raise ValueError("Battery efficiency must be above 0 and at most 100%.")
    if not 0 < project.battery_depth_of_discharge_percent <= 100:
        raise ValueError("Battery depth of discharge must be above 0 and at most 100%.")
    if project.battery_cycles_per_year < 0:
        raise ValueError("Battery cycles cannot be negative.")
    if not 0 <= project.battery_degradation_percent_per_year < 100:
        raise ValueError("Battery degradation must be between 0 and 100%.")
    if (
        project.battery_total_cost_pkr is not None
        and project.battery_total_cost_pkr < 0
    ):
        raise ValueError("Battery total cost cannot be negative.")
    if (
        project.battery_cost_pkr_per_kwh is not None
        and project.battery_cost_pkr_per_kwh < 0
    ):
        raise ValueError("Battery cost per kWh cannot be negative.")
    if (
        project.battery_enabled
        and project.battery_total_cost_pkr is not None
        and project.battery_cost_pkr_per_kwh is not None
    ):
        expected_total = project.battery_size_kwh * project.battery_cost_pkr_per_kwh
        tolerance = max(1.0, expected_total * 0.01)
        if abs(project.battery_total_cost_pkr - expected_total) > tolerance:
            raise ValueError(
                "Battery total cost and battery cost per kWh do not reconcile."
            )


def calculate_annual_cashflows(
    annual_generation_kwh: float,
    annual_consumption_kwh: float,
    self_consumption_percent: float,
    import_tariff_pkr_kwh: float,
    export_rate_pkr_kwh: float,
    total_installation_cost_pkr: float,
    maintenance_percent_per_year: float,
    panel_degradation_percent: float,
    tariff_escalation_percent: float,
    export_rate_escalation_percent: float,
    maintenance_escalation_percent: float,
    carbon_factor_kgco2_kwh: float,
    project_lifetime_years: int,
    battery_enabled: bool,
    battery_size_kwh: float,
    battery_round_trip_efficiency_percent: float,
    battery_depth_of_discharge_percent: float,
    battery_cycles_per_year: float,
    battery_degradation_percent_per_year: float,
) -> list[dict[str, float]]:
    cashflows = []
    degradation = percentage_to_decimal(panel_degradation_percent)
    maintenance_percent = percentage_to_decimal(maintenance_percent_per_year)
    tariff_growth = percentage_to_decimal(tariff_escalation_percent)
    export_growth = percentage_to_decimal(export_rate_escalation_percent)
    maintenance_growth = percentage_to_decimal(maintenance_escalation_percent)

    for year in range(1, project_lifetime_years + 1):
        generation = annual_generation_kwh * ((1 - degradation) ** (year - 1))
        tariff = import_tariff_pkr_kwh * ((1 + tariff_growth) ** (year - 1))
        export_rate = export_rate_pkr_kwh * ((1 + export_growth) ** (year - 1))
        maintenance = (
            total_installation_cost_pkr
            * maintenance_percent
            * ((1 + maintenance_growth) ** (year - 1))
        )
        target_self_consumed = generation * self_consumption_percent

        direct_self_consumed = min(
            target_self_consumed,
            annual_consumption_kwh,
        )

        exported_without_battery = generation - direct_self_consumed

        remaining_load_after_direct_solar = max(
            0,
            annual_consumption_kwh - direct_self_consumed,
        )

        battery = calculate_battery_dispatch(
            exported_without_battery_kwh=exported_without_battery,
            remaining_load_after_direct_solar_kwh=remaining_load_after_direct_solar,
            battery_enabled=battery_enabled,
            battery_size_kwh=battery_size_kwh,
            battery_round_trip_efficiency_percent=battery_round_trip_efficiency_percent,
            battery_depth_of_discharge_percent=battery_depth_of_discharge_percent,
            battery_cycles_per_year=battery_cycles_per_year,
            battery_degradation_percent_per_year=battery_degradation_percent_per_year,
            year=year,
        )

        battery_discharge_to_load = battery["battery_discharge_to_load_kwh"]
        exported = battery["exported_after_battery_kwh"]

        total_self_consumed = direct_self_consumed + battery_discharge_to_load

        self_savings = total_self_consumed * tariff
        export_credit = exported * export_rate
        export_share = exported / generation if generation > 0 else 0
        gross_benefit = self_savings + export_credit
        net_benefit = gross_benefit - maintenance
        carbon_kg = generation * carbon_factor_kgco2_kwh

        cashflows.append(
            {
                "year": year,
                "generation_kwh": generation,
                "self_consumed_kwh": total_self_consumed,
                "exported_kwh": exported,
                "export_share": export_share,
                "import_tariff_pkr_kwh": tariff,
                "export_rate_pkr_kwh": export_rate,
                "self_consumption_savings_pkr": self_savings,
                "export_credit_pkr": export_credit,
                "gross_benefit_pkr": gross_benefit,
                "maintenance_cost_pkr": maintenance,
                "net_benefit_pkr": net_benefit,
                "carbon_avoided_kgco2": carbon_kg,
                "direct_self_consumed_kwh": direct_self_consumed,
                "battery_discharge_to_load_kwh": battery[
                    "battery_discharge_to_load_kwh"
                ],
                "solar_used_to_charge_battery_kwh": battery[
                    "solar_used_to_charge_battery_kwh"
                ],
                "battery_losses_kwh": battery["battery_losses_kwh"],
                "exported_without_battery_kwh": exported_without_battery,
                "total_self_consumed_kwh": total_self_consumed,
                "battery_usable_capacity_kwh": battery["battery_usable_capacity_kwh"],
                "battery_utilization_percent": battery["battery_utilization_percent"],
            }
        )

    return cashflows


def calculate_discounted_npv(
    cashflows: list[dict[str, float]],
    total_installation_cost_pkr: float,
    discount_rate_percent: float,
) -> float:
    discount_rate = percentage_to_decimal(discount_rate_percent)
    discounted_benefits = sum(
        row["net_benefit_pkr"] / ((1 + discount_rate) ** row["year"])
        for row in cashflows
    )
    return discounted_benefits - total_installation_cost_pkr


def calculate_irr(
    cashflows: list[float], lower: float = -0.99, upper: float = 5.0
) -> float | None:
    def npv_at_rate(rate: float) -> float:
        return sum(
            cashflow / ((1 + rate) ** year) for year, cashflow in enumerate(cashflows)
        )

    low_value = npv_at_rate(lower)
    high_value = npv_at_rate(upper)

    if low_value * high_value > 0:
        return None

    for _ in range(100):
        mid = (lower + upper) / 2
        mid_value = npv_at_rate(mid)

        if abs(mid_value) < 1e-6:
            return mid

        if low_value * mid_value < 0:
            upper = mid
            high_value = mid_value
        else:
            lower = mid
            low_value = mid_value

    return (lower + upper) / 2


def calculate_payback_years(
    cashflows: list[dict[str, float]],
    total_installation_cost_pkr: float,
) -> float:
    cumulative = 0
    for row in cashflows:
        previous = cumulative
        cumulative += row["net_benefit_pkr"]
        if cumulative >= total_installation_cost_pkr:
            benefit_this_year = row["net_benefit_pkr"]
            if benefit_this_year <= 0:
                return math.inf
            remaining_at_start = total_installation_cost_pkr - previous
            return (row["year"] - 1) + (remaining_at_start / benefit_this_year)
    return math.inf


def make_scenario_id(
    city: str,
    system_size_kw: float,
    self_consumption_case: str,
    battery_size_kwh: float = 0,
) -> str:
    city_clean = city.replace(" ", "_").replace("/", "_")
    size_clean = str(system_size_kw).replace(".0", "")
    battery_clean = (
        "NO_BATTERY"
        if battery_size_kwh <= 0
        else f"BAT_{str(battery_size_kwh).replace('.', '_')}KWH"
    )
    return f"{city_clean}_{size_clean}KW_{self_consumption_case}_{battery_clean}"


def get_system_size_label(system_size_kw: float) -> str:
    if system_size_kw <= 2:
        return "Small backup system"
    if system_size_kw <= 4:
        return "Small home"
    if system_size_kw <= 6:
        return "Medium home"
    if system_size_kw <= 8:
        return "Large home"
    if system_size_kw <= 10:
        return "Very large home"
    if system_size_kw <= 15:
        return "High-consumption home"
    return "High-consumption home / semi-commercial"


def affordability_score(total_installation_cost_pkr: float) -> int:
    if total_installation_cost_pkr <= 300_000:
        return 100
    if total_installation_cost_pkr <= 600_000:
        return 85
    if total_installation_cost_pkr <= 1_000_000:
        return 70
    if total_installation_cost_pkr <= 1_500_000:
        return 55
    if total_installation_cost_pkr <= 2_000_000:
        return 40
    if total_installation_cost_pkr <= 3_000_000:
        return 25
    return 10


def npv_score(npv_pkr: float) -> int:
    if npv_pkr <= 0:
        return 0
    if npv_pkr >= 5_000_000:
        return 100
    if npv_pkr >= 3_000_000:
        return 85
    if npv_pkr >= 2_000_000:
        return 70
    if npv_pkr >= 1_000_000:
        return 55
    if npv_pkr >= 500_000:
        return 35
    return 15


def calculate_discounted_payback_years(
    cashflows: list[dict[str, float]],
    total_installation_cost_pkr: float,
    discount_rate_percent: float,
) -> float:
    discount_rate = percentage_to_decimal(discount_rate_percent)
    cumulative = 0

    for row in cashflows:
        discounted_benefit = row["net_benefit_pkr"] / (
            (1 + discount_rate) ** row["year"]
        )
        previous = cumulative
        cumulative += discounted_benefit

        if cumulative >= total_installation_cost_pkr:
            if discounted_benefit <= 0:
                return math.inf
            remaining = total_installation_cost_pkr - previous
            return (row["year"] - 1) + (remaining / discounted_benefit)

    return math.inf


def calculate_lcoe_pkr_kwh(
    cashflows: list[dict[str, float]],
    total_installation_cost_pkr: float,
    discount_rate_percent: float,
) -> float:
    discount_rate = percentage_to_decimal(discount_rate_percent)

    discounted_costs = total_installation_cost_pkr + sum(
        row["maintenance_cost_pkr"] / ((1 + discount_rate) ** row["year"])
        for row in cashflows
    )

    discounted_generation = sum(
        row["generation_kwh"] / ((1 + discount_rate) ** row["year"])
        for row in cashflows
    )

    if discounted_generation <= 0:
        return math.inf

    return discounted_costs / discounted_generation


def calculate_benefit_cost_ratio(
    cashflows: list[dict[str, float]],
    total_installation_cost_pkr: float,
    discount_rate_percent: float,
) -> float:
    discount_rate = percentage_to_decimal(discount_rate_percent)

    discounted_benefits = sum(
        row["gross_benefit_pkr"] / ((1 + discount_rate) ** row["year"])
        for row in cashflows
    )

    discounted_costs = total_installation_cost_pkr + sum(
        row["maintenance_cost_pkr"] / ((1 + discount_rate) ** row["year"])
        for row in cashflows
    )

    if discounted_costs <= 0:
        return math.inf

    return discounted_benefits / discounted_costs


def investment_grade(final_score: int, payback_years: float, npv_pkr: float) -> str:
    if final_score >= 85 and payback_years <= 3 and npv_pkr > 0:
        return "Strong investment case"
    if final_score >= 70 and payback_years <= 5 and npv_pkr > 0:
        return "Good investment case"
    if final_score >= 55 and npv_pkr > 0:
        return "Moderate investment case"
    if npv_pkr > 0:
        return "Positive but weak investment case"
    return "Financially unattractive"


def recommendation_text(
    final_score: int,
    feasibility_score_value: int,
    policy_risk_score_value: int,
    affordability_score_value: int,
    payback_years: float,
) -> str:
    if final_score >= 80 and feasibility_score_value >= 80:
        return "Recommended under current assumptions."
    if affordability_score_value < 40:
        return "Financial return may be strong, but upfront cost is a major barrier."
    if feasibility_score_value < 70:
        return (
            "Improve daytime usage or consider battery/load shifting before investing."
        )
    if policy_risk_score_value < 60:
        return "Project depends heavily on exports; policy changes may affect returns."
    if payback_years > 7:
        return "Payback is long; consider a smaller system or higher self-consumption."
    return "Viable with caution; review assumptions before investment."


def scenario_interpretation(
    final_score: int,
    payback_years: float,
    policy_risk: str,
    self_consumption_feasible: str,
    affordability_score_value: int,
) -> str:
    if self_consumption_feasible == "No":
        return "Scenario depends on unrealistic daytime usage unless battery storage or load shifting is added."
    if final_score >= 80 and payback_years <= 3:
        return "Strong solar investment case with fast payback."
    if policy_risk == "High":
        return "Export dependence is high, so policy changes may affect returns."
    if affordability_score_value < 40:
        return "Returns may be attractive, but upfront cost is a barrier."
    if payback_years > 7:
        return "Solar may still save money, but recovery is slow."
    return "Scenario is viable under the selected assumptions."


def best_use_case(
    system_size_kw: float, self_consumption_case: str, affordability_score_value: int
) -> str:
    if system_size_kw <= 2:
        return "Backup or low-consumption household"
    if system_size_kw <= 5:
        return "Typical household"
    if system_size_kw <= 8:
        return "Medium-to-large household"
    if system_size_kw <= 10:
        return "Large household with daytime usage"
    if system_size_kw <= 15:
        return "High-consumption home, small school, or small business"
    if affordability_score_value < 50:
        return "High-consumption user with strong upfront capital"
    return "Semi-commercial or very high-consumption residential user"


def generate_risk_flags(
    self_consumption_feasible: str,
    policy_risk: str,
    affordability_score_value: int,
    payback_years: float,
    npv_pkr: float,
    lcoe_pkr_kwh: float,
    import_tariff_pkr_kwh: float,
) -> list[str]:
    flags = []

    if self_consumption_feasible == "No":
        flags.append("Self-consumption assumption may be unrealistic.")

    if policy_risk in ["Medium High", "High"]:
        flags.append("High export dependence creates policy risk.")

    if affordability_score_value < 40:
        flags.append("High upfront cost may limit affordability.")

    if payback_years > 7:
        flags.append("Payback period is long.")

    if npv_pkr < 0:
        flags.append("NPV is negative under current assumptions.")

    if lcoe_pkr_kwh > import_tariff_pkr_kwh:
        flags.append("Solar LCOE is higher than the grid import tariff.")

    if not flags:
        flags.append("No major risk flags under current assumptions.")

    return flags


def profitability_status(
    npv_pkr: float, roi_percent: float, payback_years: float
) -> str:
    if npv_pkr > 0 and roi_percent > 100 and payback_years <= 5:
        return "Profitable and fast recovery"
    if npv_pkr > 0 and roi_percent > 0:
        return "Profitable but slower recovery"
    if npv_pkr > 0:
        return "Marginally profitable"
    return "Not profitable under current assumptions"


DEFAULT_BATTERY_COST_PKR_PER_KWH = 75000


def resolve_battery_cost(
    battery_enabled: bool,
    battery_size_kwh: float,
    battery_total_cost_pkr: float | None,
    battery_cost_pkr_per_kwh: float | None,
) -> tuple[float, float]:
    if not battery_enabled or battery_size_kwh <= 0:
        return 0, 0

    if battery_total_cost_pkr is None and battery_cost_pkr_per_kwh is None:
        battery_cost_pkr_per_kwh = DEFAULT_BATTERY_COST_PKR_PER_KWH

    if battery_total_cost_pkr is None:
        battery_total_cost_pkr = battery_size_kwh * battery_cost_pkr_per_kwh

    if battery_cost_pkr_per_kwh is None:
        battery_cost_pkr_per_kwh = battery_total_cost_pkr / battery_size_kwh

    return battery_total_cost_pkr, battery_cost_pkr_per_kwh


def calculate_battery_dispatch(
    exported_without_battery_kwh: float,
    remaining_load_after_direct_solar_kwh: float,
    battery_enabled: bool,
    battery_size_kwh: float,
    battery_round_trip_efficiency_percent: float,
    battery_depth_of_discharge_percent: float,
    battery_cycles_per_year: float,
    battery_degradation_percent_per_year: float,
    year: int,
) -> dict[str, float]:
    if not battery_enabled or battery_size_kwh <= 0:
        return {
            "battery_usable_capacity_kwh": 0,
            "battery_discharge_to_load_kwh": 0,
            "solar_used_to_charge_battery_kwh": 0,
            "battery_losses_kwh": 0,
            "exported_after_battery_kwh": exported_without_battery_kwh,
            "battery_utilization_percent": 0,
        }

    round_trip_efficiency = battery_round_trip_efficiency_percent / 100
    depth_of_discharge = battery_depth_of_discharge_percent / 100
    battery_degradation = battery_degradation_percent_per_year / 100

    degraded_battery_size = battery_size_kwh * ((1 - battery_degradation) ** (year - 1))
    usable_capacity_kwh = degraded_battery_size * depth_of_discharge

    annual_discharge_limit_kwh = usable_capacity_kwh * battery_cycles_per_year

    max_deliverable_from_surplus_kwh = (
        exported_without_battery_kwh * round_trip_efficiency
    )

    battery_discharge_to_load_kwh = min(
        remaining_load_after_direct_solar_kwh,
        annual_discharge_limit_kwh,
        max_deliverable_from_surplus_kwh,
    )

    if round_trip_efficiency > 0:
        solar_used_to_charge_battery_kwh = (
            battery_discharge_to_load_kwh / round_trip_efficiency
        )
    else:
        solar_used_to_charge_battery_kwh = 0

    battery_losses_kwh = (
        solar_used_to_charge_battery_kwh - battery_discharge_to_load_kwh
    )

    exported_after_battery_kwh = max(
        0,
        exported_without_battery_kwh - solar_used_to_charge_battery_kwh,
    )

    if annual_discharge_limit_kwh > 0:
        battery_utilization_percent = (
            battery_discharge_to_load_kwh / annual_discharge_limit_kwh * 100
        )
    else:
        battery_utilization_percent = 0

    return {
        "battery_usable_capacity_kwh": usable_capacity_kwh,
        "battery_discharge_to_load_kwh": battery_discharge_to_load_kwh,
        "solar_used_to_charge_battery_kwh": solar_used_to_charge_battery_kwh,
        "battery_losses_kwh": battery_losses_kwh,
        "exported_after_battery_kwh": exported_after_battery_kwh,
        "battery_utilization_percent": battery_utilization_percent,
    }


def calculate_solar_project(project: SolarProjectInput) -> SolarProjectResult:
    validate_inputs(project)

    self_consumption_percent = SELF_CONSUMPTION_MAP[project.self_consumption_case]
    monthly_consumption_kwh = (
        project.monthly_consumption_kwh
        or get_default_monthly_consumption(project.system_size_kw)
    )
    annual_consumption_kwh = monthly_consumption_kwh * 12
    installation_cost_pkr_per_kw = (
        project.installation_cost_pkr_per_kw
        or get_default_installation_cost_per_kw(project.system_size_kw)
    )
    total_installation_cost_pkr = (
        project.total_installation_cost_pkr
        or get_default_total_installation_cost(project.system_size_kw)
    )
    battery_total_cost_pkr, battery_cost_pkr_per_kwh = resolve_battery_cost(
        project.battery_enabled,
        project.battery_size_kwh,
        project.battery_total_cost_pkr,
        project.battery_cost_pkr_per_kwh,
    )

    total_project_cost_pkr = total_installation_cost_pkr + battery_total_cost_pkr
    installation_cost_pkr_per_kw = total_installation_cost_pkr / project.system_size_kw
    first_year_generation_kwh = project.system_size_kw * project.pvout_kwh_per_kw_year

    target_self_consumed_kwh_year = first_year_generation_kwh * self_consumption_percent

    target_monthly_self_consumed_kwh = target_self_consumed_kwh_year / 12

    required_monthly_consumption_for_target_self_use_kwh = (
        target_monthly_self_consumed_kwh
    )

    monthly_consumption_gap_for_target_self_use_kwh = max(
        0,
        required_monthly_consumption_for_target_self_use_kwh - monthly_consumption_kwh,
    )

    self_consumption_feasibility_ratio = (
        min(
            1,
            monthly_consumption_kwh
            / required_monthly_consumption_for_target_self_use_kwh,
        )
        if required_monthly_consumption_for_target_self_use_kwh > 0
        else 0
    )

    load_limited_extra_export_kwh_year = max(
        0,
        target_self_consumed_kwh_year - annual_consumption_kwh,
    )

    self_consumption_feasible = (
        "Yes" if annual_consumption_kwh >= target_self_consumed_kwh_year else "No"
    )

    annual_cashflows = calculate_annual_cashflows(
        annual_generation_kwh=first_year_generation_kwh,
        annual_consumption_kwh=annual_consumption_kwh,
        self_consumption_percent=self_consumption_percent,
        import_tariff_pkr_kwh=project.import_tariff_pkr_kwh,
        export_rate_pkr_kwh=project.export_rate_pkr_kwh,
        total_installation_cost_pkr=total_installation_cost_pkr,
        maintenance_percent_per_year=project.maintenance_percent_per_year,
        panel_degradation_percent=project.panel_degradation_percent,
        tariff_escalation_percent=project.tariff_escalation_percent,
        export_rate_escalation_percent=project.export_rate_escalation_percent,
        maintenance_escalation_percent=project.maintenance_escalation_percent,
        carbon_factor_kgco2_kwh=project.carbon_factor_kgco2_kwh,
        project_lifetime_years=project.project_lifetime_years,
        battery_enabled=project.battery_enabled,
        battery_size_kwh=project.battery_size_kwh,
        battery_round_trip_efficiency_percent=project.battery_round_trip_efficiency_percent,
        battery_depth_of_discharge_percent=project.battery_depth_of_discharge_percent,
        battery_cycles_per_year=project.battery_cycles_per_year,
        battery_degradation_percent_per_year=project.battery_degradation_percent_per_year,
    )

    first_year = annual_cashflows[0]
    lifetime_gross_benefit_pkr = sum(
        row["gross_benefit_pkr"] for row in annual_cashflows
    )
    lifetime_maintenance_cost_pkr = sum(
        row["maintenance_cost_pkr"] for row in annual_cashflows
    )
    lifetime_net_benefit_before_installation_pkr = sum(
        row["net_benefit_pkr"] for row in annual_cashflows
    )
    lifetime_net_savings_after_installation_pkr = (
        lifetime_net_benefit_before_installation_pkr - total_project_cost_pkr
    )

    roi_percent = (
        lifetime_net_savings_after_installation_pkr / total_project_cost_pkr * 100
    )
    lifetime_generation_kwh = sum(row["generation_kwh"] for row in annual_cashflows)
    lifetime_self_consumed_kwh = sum(
        row["self_consumed_kwh"] for row in annual_cashflows
    )
    lifetime_exported_kwh = sum(row["exported_kwh"] for row in annual_cashflows)
    lifetime_carbon_avoided_kgco2 = sum(
        row["carbon_avoided_kgco2"] for row in annual_cashflows
    )
    lifetime_carbon_avoided_tonnes = lifetime_carbon_avoided_kgco2 / 1000
    annual_carbon_avoided_tonnes_first_year = first_year["carbon_avoided_kgco2"] / 1000
    first_year_export_share = first_year["export_share"]
    policy_risk = get_policy_risk(first_year_export_share)
    payback = calculate_payback_years(annual_cashflows, total_project_cost_pkr)

    discounted_payback = calculate_discounted_payback_years(
        annual_cashflows,
        total_project_cost_pkr,
        project.discount_rate_percent,
    )

    npv = calculate_discounted_npv(
        annual_cashflows,
        total_project_cost_pkr,
        project.discount_rate_percent,
    )

    profit_status = profitability_status(npv, roi_percent, payback)

    irr_cashflows = [-total_project_cost_pkr] + [
        row["net_benefit_pkr"] for row in annual_cashflows
    ]

    irr_value = calculate_irr(irr_cashflows)
    irr_percent = irr_value * 100 if irr_value is not None else None

    lcoe = calculate_lcoe_pkr_kwh(
        annual_cashflows,
        total_project_cost_pkr,
        project.discount_rate_percent,
    )

    benefit_cost = calculate_benefit_cost_ratio(
        annual_cashflows,
        total_project_cost_pkr,
        project.discount_rate_percent,
    )

    p_score = payback_score(payback)
    s_score = savings_score(lifetime_net_savings_after_installation_pkr)
    r_score = roi_score(roi_percent)
    c_score = carbon_score(annual_carbon_avoided_tonnes_first_year)
    f_score = feasibility_score(
        annual_consumption_kwh, first_year_generation_kwh, self_consumption_percent
    )
    pr_score = policy_risk_score(first_year_export_share)
    a_score = affordability_score(total_project_cost_pkr)
    n_score = npv_score(npv)
    use_case = best_use_case(
        project.system_size_kw,
        project.self_consumption_case,
        a_score,
    )

    final_score = final_viability_score(
        p_score,
        s_score,
        r_score,
        n_score,
        c_score,
        f_score,
        pr_score,
        a_score,
    )
    rating = viability_rating(final_score)
    grade = investment_grade(final_score, payback, npv)

    recommendation = recommendation_text(
        final_score,
        f_score,
        pr_score,
        a_score,
        payback,
    )

    check = model_result_check(rating, f_score, pr_score, payback, final_score)
    size_label_value = get_system_size_label(project.system_size_kw)
    scenario_id_value = make_scenario_id(
        project.city,
        project.system_size_kw,
        project.self_consumption_case,
        project.battery_size_kwh,
    )

    interpretation = scenario_interpretation(
        final_score,
        payback,
        policy_risk,
        self_consumption_feasible,
        a_score,
    )

    flags = generate_risk_flags(
        self_consumption_feasible,
        policy_risk,
        a_score,
        payback,
        npv,
        lcoe,
        project.import_tariff_pkr_kwh,
    )

    return SolarProjectResult(
        scenario_id=scenario_id_value,
        city=project.city,
        province=project.province,
        customer_type=project.customer_type,
        system_size_kw=project.system_size_kw,
        system_size_label=size_label_value,
        pvout_kwh_per_kw_year=project.pvout_kwh_per_kw_year,
        monthly_consumption_kwh=monthly_consumption_kwh,
        annual_consumption_kwh=annual_consumption_kwh,
        self_consumption_case=project.self_consumption_case,
        self_consumption_percent=self_consumption_percent,
        target_monthly_self_consumed_kwh=target_monthly_self_consumed_kwh,
        required_monthly_consumption_for_target_self_use_kwh=required_monthly_consumption_for_target_self_use_kwh,
        monthly_consumption_gap_for_target_self_use_kwh=monthly_consumption_gap_for_target_self_use_kwh,
        self_consumption_feasibility_ratio=self_consumption_feasibility_ratio,
        load_limited_extra_export_kwh_year=load_limited_extra_export_kwh_year,
        self_consumption_feasible=self_consumption_feasible,
        installation_cost_pkr_per_kw=installation_cost_pkr_per_kw,
        total_installation_cost_pkr=total_installation_cost_pkr,
        first_year_generation_kwh=first_year_generation_kwh,
        first_year_self_consumed_kwh=first_year["self_consumed_kwh"],
        first_year_exported_kwh=first_year["exported_kwh"],
        first_year_export_share=first_year_export_share,
        first_year_self_consumption_savings_pkr=first_year[
            "self_consumption_savings_pkr"
        ],
        first_year_export_credit_pkr=first_year["export_credit_pkr"],
        first_year_gross_benefit_pkr=first_year["gross_benefit_pkr"],
        first_year_maintenance_cost_pkr=first_year["maintenance_cost_pkr"],
        first_year_net_benefit_pkr=first_year["net_benefit_pkr"],
        first_year_direct_self_consumed_kwh=first_year["direct_self_consumed_kwh"],
        first_year_battery_discharge_to_load_kwh=first_year[
            "battery_discharge_to_load_kwh"
        ],
        first_year_solar_used_to_charge_battery_kwh=first_year[
            "solar_used_to_charge_battery_kwh"
        ],
        first_year_battery_losses_kwh=first_year["battery_losses_kwh"],
        first_year_exported_without_battery_kwh=first_year[
            "exported_without_battery_kwh"
        ],
        payback_years=payback,
        lifetime_gross_benefit_pkr=lifetime_gross_benefit_pkr,
        lifetime_maintenance_cost_pkr=lifetime_maintenance_cost_pkr,
        lifetime_net_benefit_before_installation_pkr=lifetime_net_benefit_before_installation_pkr,
        lifetime_net_savings_after_installation_pkr=lifetime_net_savings_after_installation_pkr,
        irr_percent=irr_percent,
        discounted_payback_years=discounted_payback,
        lcoe_pkr_kwh=lcoe,
        benefit_cost_ratio=benefit_cost,
        battery_enabled=project.battery_enabled,
        battery_size_kwh=project.battery_size_kwh,
        battery_total_cost_pkr=battery_total_cost_pkr,
        battery_cost_pkr_per_kwh=battery_cost_pkr_per_kwh,
        battery_usable_capacity_kwh=(
            project.battery_size_kwh
            * (project.battery_depth_of_discharge_percent / 100)
            if project.battery_enabled
            else 0
        ),
        battery_round_trip_efficiency_percent=project.battery_round_trip_efficiency_percent,
        battery_depth_of_discharge_percent=project.battery_depth_of_discharge_percent,
        battery_cycles_per_year=project.battery_cycles_per_year,
        battery_degradation_percent_per_year=project.battery_degradation_percent_per_year,
        total_project_cost_pkr=total_project_cost_pkr,
        roi_percent=roi_percent,
        npv_pkr=npv,
        best_use_case=use_case,
        lifetime_generation_kwh=lifetime_generation_kwh,
        lifetime_self_consumed_kwh=lifetime_self_consumed_kwh,
        lifetime_exported_kwh=lifetime_exported_kwh,
        lifetime_carbon_avoided_kgco2=lifetime_carbon_avoided_kgco2,
        annual_carbon_avoided_tonnes_first_year=annual_carbon_avoided_tonnes_first_year,
        lifetime_carbon_avoided_tonnes=lifetime_carbon_avoided_tonnes,
        policy_risk=policy_risk,
        payback_score=p_score,
        savings_score=s_score,
        roi_score=r_score,
        carbon_score=c_score,
        feasibility_score=f_score,
        policy_risk_score=pr_score,
        affordability_score=a_score,
        npv_score=n_score,
        investment_grade=grade,
        recommendation=recommendation,
        scenario_interpretation=interpretation,
        risk_flags=flags,
        final_viability_score=final_score,
        viability_rating=rating,
        model_result_check=check,
        profitability_status=profit_status,
        annual_cashflows=annual_cashflows,
        assumptions_used={
            "import_tariff_pkr_kwh": project.import_tariff_pkr_kwh,
            "export_rate_pkr_kwh": project.export_rate_pkr_kwh,
            "maintenance_percent_per_year": project.maintenance_percent_per_year,
            "panel_degradation_percent": project.panel_degradation_percent,
            "carbon_factor_kgco2_kwh": project.carbon_factor_kgco2_kwh,
            "project_lifetime_years": project.project_lifetime_years,
            "tariff_escalation_percent": project.tariff_escalation_percent,
            "export_rate_escalation_percent": project.export_rate_escalation_percent,
            "maintenance_escalation_percent": project.maintenance_escalation_percent,
            "discount_rate_percent": project.discount_rate_percent,
            "battery_enabled": project.battery_enabled,
            "battery_size_kwh": project.battery_size_kwh,
            "battery_total_cost_pkr": battery_total_cost_pkr,
            "battery_cost_pkr_per_kwh": battery_cost_pkr_per_kwh,
            "battery_round_trip_efficiency_percent": project.battery_round_trip_efficiency_percent,
            "battery_depth_of_discharge_percent": project.battery_depth_of_discharge_percent,
            "battery_cycles_per_year": project.battery_cycles_per_year,
            "battery_degradation_percent_per_year": project.battery_degradation_percent_per_year,
        },
    )


def result_to_dict(result: SolarProjectResult) -> dict[str, Any]:
    data = asdict(result)

    assumptions = data.pop("assumptions_used", {})

    for key, value in assumptions.items():
        data[key] = value

    return data


def calculate_many(projects: list[SolarProjectInput]) -> list[SolarProjectResult]:
    return [calculate_solar_project(project) for project in projects]


def generate_projects_from_grid(
    city: str,
    province: str,
    pvout_kwh_per_kw_year: float,
    system_sizes_kw: list[float],
    self_consumption_cases: list[str],
    monthly_consumption_by_size: dict[float, float] | None = None,
    installation_cost_per_kw_by_size: dict[float, float] | None = None,
    total_installation_cost_by_size: dict[float, float] | None = None,
    import_tariff_pkr_kwh: float = 55,
    export_rate_pkr_kwh: float = 11,
    maintenance_percent_per_year: float = 1,
    panel_degradation_percent: float = 0.5,
    carbon_factor_kgco2_kwh: float = 0.5,
    project_lifetime_years: int = 10,
    tariff_escalation_percent: float = 0,
    export_rate_escalation_percent: float = 0,
    maintenance_escalation_percent: float = 0,
    discount_rate_percent: float = 0,
    battery_sizes_kwh: list[float] | None = None,
    battery_cost_pkr_per_kwh: float = 75000,
    battery_round_trip_efficiency_percent: float = 90,
    battery_depth_of_discharge_percent: float = 80,
    battery_cycles_per_year: float = 300,
    battery_degradation_percent_per_year: float = 2,
) -> list[SolarProjectInput]:
    projects = []

    if battery_sizes_kwh is None:
        battery_sizes_kwh = [0]

    for size in system_sizes_kw:
        for case in self_consumption_cases:
            for battery_size in battery_sizes_kwh:
                monthly_consumption = None
                installation_cost_per_kw = None
                total_installation_cost = None

                if monthly_consumption_by_size and size in monthly_consumption_by_size:
                    monthly_consumption = monthly_consumption_by_size[size]

                if (
                    installation_cost_per_kw_by_size
                    and size in installation_cost_per_kw_by_size
                ):
                    installation_cost_per_kw = installation_cost_per_kw_by_size[size]

                if (
                    total_installation_cost_by_size
                    and size in total_installation_cost_by_size
                ):
                    total_installation_cost = total_installation_cost_by_size[size]

                battery_enabled = battery_size > 0

                projects.append(
                    SolarProjectInput(
                        city=city,
                        province=province,
                        system_size_kw=size,
                        pvout_kwh_per_kw_year=pvout_kwh_per_kw_year,
                        self_consumption_case=case,
                        monthly_consumption_kwh=monthly_consumption,
                        installation_cost_pkr_per_kw=installation_cost_per_kw,
                        total_installation_cost_pkr=total_installation_cost,
                        import_tariff_pkr_kwh=import_tariff_pkr_kwh,
                        export_rate_pkr_kwh=export_rate_pkr_kwh,
                        maintenance_percent_per_year=maintenance_percent_per_year,
                        panel_degradation_percent=panel_degradation_percent,
                        carbon_factor_kgco2_kwh=carbon_factor_kgco2_kwh,
                        project_lifetime_years=project_lifetime_years,
                        tariff_escalation_percent=tariff_escalation_percent,
                        export_rate_escalation_percent=export_rate_escalation_percent,
                        maintenance_escalation_percent=maintenance_escalation_percent,
                        discount_rate_percent=discount_rate_percent,
                        battery_enabled=battery_enabled,
                        battery_size_kwh=battery_size,
                        battery_cost_pkr_per_kwh=(
                            battery_cost_pkr_per_kwh if battery_enabled else None
                        ),
                        battery_round_trip_efficiency_percent=battery_round_trip_efficiency_percent,
                        battery_depth_of_discharge_percent=battery_depth_of_discharge_percent,
                        battery_cycles_per_year=battery_cycles_per_year,
                        battery_degradation_percent_per_year=battery_degradation_percent_per_year,
                    )
                )

    return projects


if __name__ == "__main__":
    print("TEST BLOCK STARTED")

    project = SolarProjectInput(
        city="Abbottabad",
        province="Khyber Pakhtunkhwa",
        system_size_kw=5,
        pvout_kwh_per_kw_year=1562.2,
        self_consumption_case="Medium",
    )

    result = calculate_solar_project(project)
    result_dict = result_to_dict(result)

    print("GreenInvest calculation test")
    print("City:", result_dict["city"])
    print(
        "Annual generation:", round(result_dict["first_year_generation_kwh"], 2), "kWh"
    )
    print("Payback:", round(result_dict["payback_years"], 2), "years")
    print("ROI:", round(result_dict["roi_percent"], 2), "%")
    print("Final score:", result_dict["final_viability_score"])
    print("Rating:", result_dict["viability_rating"])
