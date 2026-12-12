from __future__ import annotations

import argparse
import csv
from collections.abc import Sequence
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = PROJECT_ROOT / "data" / "city_pvout.csv"
MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)

# Screening climate-zone distributions. They preserve each row's annual PVOUT
# and are explicitly labelled as derived profiles rather than measured data.
PROFILES = {
    "south_dry": (
        0.079,
        0.078,
        0.088,
        0.092,
        0.096,
        0.095,
        0.084,
        0.079,
        0.081,
        0.085,
        0.075,
        0.068,
    ),
    "monsoon_plain": (
        0.064,
        0.071,
        0.087,
        0.098,
        0.107,
        0.104,
        0.088,
        0.080,
        0.086,
        0.084,
        0.070,
        0.061,
    ),
    "north_mountain": (
        0.045,
        0.058,
        0.082,
        0.101,
        0.113,
        0.119,
        0.112,
        0.101,
        0.091,
        0.080,
        0.055,
        0.043,
    ),
    "inland_dry": (
        0.067,
        0.073,
        0.089,
        0.099,
        0.108,
        0.107,
        0.099,
        0.091,
        0.087,
        0.080,
        0.059,
        0.041,
    ),
}


def profile_for(province: str) -> tuple[float, ...]:
    lowered = province.casefold()
    if "sindh" in lowered or "balochistan" in lowered:
        return PROFILES["south_dry"]
    if "gilgit" in lowered or "azad" in lowered:
        return PROFILES["north_mountain"]
    if "punjab" in lowered or "ict" in lowered:
        return PROFILES["monsoon_plain"]
    return PROFILES["inland_dry"]


def city_profile(city: str, province: str) -> tuple[float, ...]:
    del city
    return profile_for(province)


def migrate(path: Path, *, effective_date: str = "2026-07-27") -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    if not rows:
        raise ValueError(f"City data file contains no rows: {path}")

    generated_fields = [f"pvout_{month}_kwh_per_kw" for month in MONTHS]
    generated_fields.extend(
        [
            "monthly_profile_source",
            "monthly_profile_effective_date",
            "monthly_profile_confidence",
        ]
    )
    fieldnames = [field for field in rows[0] if field not in generated_fields]
    fieldnames.extend(generated_fields)

    for row in rows:
        annual = float(row["pvout_kwh_per_kw_year"])
        shares = city_profile(row["city"], row["province"])
        monthly = [round(annual * share, 6) for share in shares]
        monthly[-1] = round(annual - sum(monthly[:-1]), 6)
        for month, value in zip(MONTHS, monthly, strict=True):
            row[f"pvout_{month}_kwh_per_kw"] = f"{value:.6f}"
        row["monthly_profile_source"] = (
            "GreenInvest climate-zone screening distribution derived from annual "
            "PVOUT; not measured monthly data"
        )
        row["monthly_profile_effective_date"] = effective_date
        row["monthly_profile_confidence"] = "Low"

    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        description="Regenerate derived monthly city PVOUT profiles in place."
    )
    command.add_argument("--path", type=Path, default=DEFAULT_PATH)
    command.add_argument("--effective-date", default="2026-07-27")
    return command


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        count = migrate(args.path, effective_date=args.effective_date)
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"City-profile migration failed: {error}")
        return 2
    print(f"Updated {count} city records: {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
