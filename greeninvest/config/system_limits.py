"""Published screening limits for large commercial and industrial systems."""

MAX_LARGE_SOLAR_KW = 4_000.0
MAX_LARGE_BATTERY_KWH = 100_000.0
MAX_LARGE_INVERTER_KW = 6_000.0
MAX_STANDARD_RECOMMENDATION_SOLAR_KW = 100.0

LARGE_SYSTEM_CUSTOMER_TYPES = frozenset(
    {
        "Commercial",
        "Industrial",
        "School",
        "Office",
        "Shop",
        "Clinic",
        "Small industry",
    }
)


__all__ = [
    "LARGE_SYSTEM_CUSTOMER_TYPES",
    "MAX_LARGE_BATTERY_KWH",
    "MAX_LARGE_INVERTER_KW",
    "MAX_LARGE_SOLAR_KW",
    "MAX_STANDARD_RECOMMENDATION_SOLAR_KW",
]
