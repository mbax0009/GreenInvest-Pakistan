from __future__ import annotations

import io
from dataclasses import dataclass

import pandas as pd

from greeninvest.config.defaults import MONTH_NAMES

MAX_MONTHLY_FILE_BYTES = 2_000_000
OPTIONAL_COLUMNS = {
    "unit",
    "date",
    "meter_reading",
    "peak_kwh",
    "off_peak_kwh",
    "notes",
}


@dataclass(frozen=True)
class MonthlyDataValidation:
    valid: bool
    values_kwh: tuple[float, ...] | None
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    preview: pd.DataFrame
    total_kwh: float | None = None
    average_monthly_kwh: float | None = None


def monthly_template_csv() -> bytes:
    frame = pd.DataFrame(
        {
            "month": MONTH_NAMES,
            "consumption_kwh": ["" for _ in MONTH_NAMES],
            "unit": ["kWh" for _ in MONTH_NAMES],
        }
    )
    return frame.to_csv(index=False).encode("utf-8")


def validate_monthly_csv(payload: bytes) -> MonthlyDataValidation:
    errors: list[str] = []
    warnings: list[str] = []
    if len(payload) > MAX_MONTHLY_FILE_BYTES:
        errors.append(f"File is larger than {MAX_MONTHLY_FILE_BYTES // 1_000_000} MB.")
        return MonthlyDataValidation(False, None, tuple(errors), (), pd.DataFrame())
    try:
        frame = pd.read_csv(io.BytesIO(payload))
    except (UnicodeDecodeError, pd.errors.ParserError, ValueError) as error:
        errors.append(f"CSV could not be parsed: {error}.")
        return MonthlyDataValidation(False, None, tuple(errors), (), pd.DataFrame())

    normalised = {str(column).strip().lower(): column for column in frame.columns}
    required = {"month", "consumption_kwh"}
    missing = required - set(normalised)
    if missing:
        errors.append("Required columns are month and consumption_kwh.")
        return MonthlyDataValidation(False, None, tuple(errors), (), frame.head(12))
    frame = frame.rename(
        columns={
            normalised["month"]: "month",
            normalised["consumption_kwh"]: "consumption_kwh",
            **({normalised["unit"]: "unit"} if "unit" in normalised else {}),
        }
    )
    if len(frame) != 12:
        errors.append("Monthly mode requires exactly 12 rows.")
    frame["month"] = frame["month"].astype(str).str.strip()
    if frame["month"].duplicated().any():
        errors.append("Month labels must not be duplicated.")
    unknown = sorted(set(frame["month"]) - set(MONTH_NAMES))
    missing_months = sorted(set(MONTH_NAMES) - set(frame["month"]))
    if unknown:
        errors.append("Unrecognised month labels: " + ", ".join(unknown) + ".")
    if missing_months:
        errors.append("Missing months: " + ", ".join(missing_months) + ".")
    if len(frame) == 12 and frame["month"].tolist() != list(MONTH_NAMES):
        errors.append("Rows must be in January-to-December order.")
    ignored = sorted(set(normalised) - required - OPTIONAL_COLUMNS)
    if ignored:
        warnings.append("Extra columns were ignored: " + ", ".join(ignored) + ".")
    if "unit" in frame:
        units = {
            str(value).strip().lower() for value in frame["unit"].dropna().tolist()
        }
        if units - {"kwh"}:
            errors.append("The unit column must contain kWh.")
    else:
        warnings.append(
            "No unit column was supplied; consumption is interpreted as kWh."
        )
    values = pd.to_numeric(frame["consumption_kwh"], errors="coerce")
    if values.isna().any():
        errors.append("Consumption values must use valid decimal numbers.")
    if values.dropna().lt(0).any():
        errors.append("Consumption cannot be negative.")
    if values.dropna().gt(10_000_000).any():
        errors.append("At least one monthly value is outside the screening range.")

    ordered_values: tuple[float, ...] | None = None
    total_kwh: float | None = None
    average_monthly_kwh: float | None = None
    if not errors:
        ordered_values = tuple(float(value) for value in values)
        total_kwh = sum(ordered_values)
        average_monthly_kwh = total_kwh / 12
    preview_columns = [
        column for column in ("month", "consumption_kwh", "unit") if column in frame
    ]
    return MonthlyDataValidation(
        valid=not errors,
        values_kwh=ordered_values,
        errors=tuple(errors),
        warnings=tuple(warnings),
        preview=frame[preview_columns].head(12),
        total_kwh=total_kwh,
        average_monthly_kwh=average_monthly_kwh,
    )
