from __future__ import annotations

from dataclasses import dataclass

MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

DAYS_IN_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

# Screening distribution only. A detailed model must replace these shares with
# site-specific generation data.
SOLAR_MONTHLY_SHARES = (
    0.070,
    0.073,
    0.086,
    0.096,
    0.105,
    0.107,
    0.103,
    0.098,
    0.085,
    0.075,
    0.064,
    0.038,
)


@dataclass(frozen=True)
class ProfileAssumption:
    direct_use_fraction: float
    explanation: str


PROFILE_ASSUMPTIONS = {
    "Mostly evening and night use": ProfileAssumption(
        0.40,
        "Screening assumption: about 40% of monthly solar generation can be used directly.",
    ),
    "Mixed daytime and evening use": ProfileAssumption(
        0.60,
        "Screening assumption: about 60% of monthly solar generation can be used directly.",
    ),
    "Mostly daytime use": ProfileAssumption(
        0.78,
        "Screening assumption: about 78% of monthly solar generation can be used directly.",
    ),
    "Custom screening percentage": ProfileAssumption(
        0.60,
        "User-entered screening assumption; it is not measured self-consumption.",
    ),
}

CUSTOMER_PROFILE_DEFAULT = {
    "Household": "Mixed daytime and evening use",
    "Commercial": "Mostly daytime use",
    "Industrial": "Mostly daytime use",
    "School": "Mostly daytime use",
    "Office": "Mostly daytime use",
    "Shop": "Mixed daytime and evening use",
    "Clinic": "Mixed daytime and evening use",
    "Small industry": "Mostly daytime use",
    "Custom profile": "Custom screening percentage",
}

# Multipliers are normalised by the input service so their mean is 1.
CUSTOMER_MONTHLY_MULTIPLIERS = {
    "Household": (
        0.74,
        0.74,
        0.80,
        0.92,
        1.12,
        1.35,
        1.42,
        1.36,
        1.16,
        0.94,
        0.78,
        0.67,
    ),
    "Commercial": (
        0.89,
        0.91,
        0.96,
        1.02,
        1.11,
        1.18,
        1.20,
        1.18,
        1.08,
        0.98,
        0.88,
        0.81,
    ),
    "Industrial": (
        0.91,
        0.92,
        0.96,
        1.02,
        1.10,
        1.16,
        1.18,
        1.15,
        1.07,
        0.98,
        0.88,
        0.77,
    ),
    "School": (0.91, 0.95, 1.00, 1.04, 1.08, 0.72, 0.68, 0.82, 1.12, 1.11, 1.00, 0.88),
    "Office": (0.90, 0.92, 0.97, 1.02, 1.12, 1.18, 1.20, 1.18, 1.08, 0.96, 0.86, 0.81),
    "Shop": (0.87, 0.89, 0.94, 1.00, 1.10, 1.18, 1.20, 1.18, 1.08, 0.99, 0.90, 0.87),
    "Clinic": (0.94, 0.94, 0.97, 1.00, 1.06, 1.10, 1.11, 1.10, 1.05, 0.99, 0.92, 0.82),
    "Small industry": (
        0.91,
        0.92,
        0.96,
        1.02,
        1.10,
        1.16,
        1.18,
        1.15,
        1.07,
        0.98,
        0.88,
        0.77,
    ),
    "Custom profile": (1.0,) * 12,
}


@dataclass(frozen=True)
class FinancialPresetValues:
    discount_rate_percent: float
    tariff_escalation_percent: float
    export_rate_escalation_percent: float
    maintenance_escalation_percent: float
    description: str


FINANCIAL_PRESETS = {
    "Conservative": FinancialPresetValues(
        15.0,
        2.0,
        -3.0,
        7.0,
        "Higher discount rate, slow tariff growth, and declining export value.",
    ),
    "Base": FinancialPresetValues(
        10.0,
        5.0,
        0.0,
        5.0,
        "Illustrative central screening assumptions; not a forecast.",
    ),
    "Optimistic": FinancialPresetValues(
        8.0,
        8.0,
        2.0,
        5.0,
        "Lower discount rate and stronger tariff growth.",
    ),
    "Custom": FinancialPresetValues(
        10.0,
        5.0,
        0.0,
        5.0,
        "User-entered assumptions.",
    ),
}

SYSTEM_SIZE_OPTIONS_KW = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 10.0, 15.0, 20.0)
BATTERY_SIZE_OPTIONS_KWH = (2.5, 5.0, 7.5, 10.0, 12.5, 15.0, 20.0, 30.0)
PANEL_AREA_M2_PER_KW = 5.5
