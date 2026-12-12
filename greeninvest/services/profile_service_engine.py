from __future__ import annotations

from pathlib import Path

import pandas as pd

from greeninvest.config.defaults import (
    CUSTOMER_MONTHLY_MULTIPLIERS,
    CUSTOMER_PROFILE_DEFAULT,
    FINANCIAL_PRESETS,
)
from greeninvest.config.tariffs import ILLUSTRATIVE_TARIFF
from greeninvest.core.models import BatteryPurpose, CustomerType, PlanConfig
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.data_service import city_details, default_cost_for_size


def seasonal_values(customer_type: str, average_monthly: float) -> tuple[float, ...]:
    """Build a 12-month profile without importing the Streamlit UI layer."""
    multipliers = CUSTOMER_MONTHLY_MULTIPLIERS[customer_type]
    mean = sum(multipliers) / len(multipliers)
    return tuple(average_monthly * value / mean for value in multipliers)


def default_plan_config(
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
) -> PlanConfig:
    """Return the consumer and research default configuration."""
    city = (
        "Lahore"
        if "Lahore" in city_data["city"].tolist()
        else str(city_data.iloc[0]["city"])
    )
    details = city_details(city_data, city)
    customer = CustomerType.HOUSEHOLD
    preset = FINANCIAL_PRESETS["Base"]
    monthly_profile = seasonal_values(customer.value, 600)
    try:
        default_quote = default_cost_for_size(cost_data, 5.0)
    except ValueError:
        default_quote = 0.0
    assumptions_path = Path(__file__).resolve().parents[2] / "data" / "assumptions.csv"
    assumptions = pd.read_csv(assumptions_path)
    carbon = assumptions.loc[assumptions["name"].astype(str) == "grid_emissions_factor"]
    if len(carbon) != 1:
        raise ValueError(
            "The versioned assumptions file must contain one grid emissions factor."
        )
    carbon_row = carbon.iloc[0]
    return PlanConfig(
        city=city,
        province=str(details["province"]),
        customer_type=customer,
        monthly_consumption_kwh=monthly_profile,
        quick_monthly_consumption_kwh=monthly_profile,
        load_profile=CUSTOMER_PROFILE_DEFAULT[customer.value],
        selected_system_size_kw=5.0,
        solar_quote_pkr=default_quote,
        import_tariff_pkr_kwh=ILLUSTRATIVE_TARIFF.import_tariff_pkr_kwh,
        export_rate_pkr_kwh=ILLUSTRATIVE_TARIFF.export_rate_pkr_kwh,
        tariff_version=ILLUSTRATIVE_TARIFF.version,
        tariff_customer_category=ILLUSTRATIVE_TARIFF.customer_category,
        tariff_utility_area=ILLUSTRATIVE_TARIFF.utility_area,
        tariff_effective_date=ILLUSTRATIVE_TARIFF.effective_date,
        tariff_source_label=ILLUSTRATIVE_TARIFF.source_name,
        tariff_source_reference=(
            ILLUSTRATIVE_TARIFF.source_url
            or "GreenInvest tariff reference for the 2026 calculation"
        ),
        tariff_last_updated_date=ILLUSTRATIVE_TARIFF.last_updated,
        tariff_confidence=ILLUSTRATIVE_TARIFF.confidence_level,
        fixed_monthly_charge_pkr=0.0,
        discount_rate_percent=preset.discount_rate_percent,
        tariff_escalation_percent=preset.tariff_escalation_percent,
        export_rate_escalation_percent=preset.export_rate_escalation_percent,
        maintenance_escalation_percent=preset.maintenance_escalation_percent,
        battery_required=False,
        battery_purpose=BatteryPurpose.NONE,
        monthly_pv_shares=details["monthly_pv_shares"],
        city_pvout_kwh_per_kw_year=details["pvout_kwh_per_kw_year"],
        city_data_file_sha256=details["city_data_file_sha256"],
        city_profile_source=details["monthly_profile_source"],
        city_profile_effective_date=details["monthly_profile_effective_date"],
        city_monthly_profile_confidence=details["monthly_profile_confidence"],
        grid_emissions_factor_kg_co2e_per_kwh=float(carbon_row["value"]),
        grid_emissions_factor_source=str(carbon_row["source"]),
        grid_emissions_factor_effective_date=str(carbon_row["effective_date"]),
        grid_emissions_factor_confidence=str(carbon_row["confidence"]),
    )


__all__ = ["default_plan_config", "seasonal_values"]
