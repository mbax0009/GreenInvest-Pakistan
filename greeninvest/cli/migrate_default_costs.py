from __future__ import annotations

import argparse
import csv
import os
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from greeninvest.services.cost_catalogue_service import (
    COST_CATALOGUE_COLUMNS,
    CatalogueValidationError,
    load_cost_catalogue,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = PROJECT_ROOT / "data" / "default_costs.csv"
DEFAULT_BACKUP = PROJECT_ROOT / "data" / "archive" / "default_costs_legacy_backup.csv"
MIGRATION_DATE = "2026-07-19"
LEGACY_COLUMNS = {
    "system_size_kw",
    "total_installation_cost_pkr",
    "installation_cost_pkr_per_kw",
}


def _number_text(value: float) -> str:
    return f"{value:g}"


def _legacy_solar_rows(path: Path) -> list[tuple[float, float]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            columns = set(reader.fieldnames or ())
            missing = LEGACY_COLUMNS - columns
            if missing:
                raise ValueError(
                    f"Legacy default-cost schema is missing: {sorted(missing)}"
                )
            rows: list[tuple[float, float]] = []
            for row_number, row in enumerate(reader, start=2):
                try:
                    size = float(row["system_size_kw"])
                    total = float(row["total_installation_cost_pkr"])
                    per_kw = float(row["installation_cost_pkr_per_kw"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"Legacy row {row_number} contains an invalid number."
                    ) from exc
                if size <= 0 or total < 0 or per_kw < 0:
                    raise ValueError(
                        f"Legacy row {row_number} contains a negative price "
                        "or non-positive size."
                    )
                rows.append((size, total))
    except OSError as exc:
        raise ValueError(f"Could not read the legacy default-cost file: {exc}") from exc
    if not rows:
        raise ValueError("The legacy default-cost file contains no solar records.")
    if len({size for size, _ in rows}) != len(rows):
        raise ValueError("Legacy solar sizes must be unique.")
    return sorted(rows)


def _row(
    record_id: str,
    equipment_type: str,
    pricing_mode: str,
    technology: str,
    *,
    size_exact: str = "",
    size_min: str = "",
    size_max: str = "",
    size_unit: str,
    fixed_cost_pkr: str = "0",
    cost_per_unit_pkr: str = "0",
    total_cost_pkr: str = "",
    architecture_premium_pkr: str = "0",
    source: str,
    confidence: str,
    notes: str,
    included_components: str = "",
) -> dict[str, str]:
    return {
        "record_id": record_id,
        "equipment_type": equipment_type,
        "pricing_mode": pricing_mode,
        "technology": technology,
        "size_exact": size_exact,
        "size_min": size_min,
        "size_max": size_max,
        "size_unit": size_unit,
        "fixed_cost_pkr": fixed_cost_pkr,
        "cost_per_unit_pkr": cost_per_unit_pkr,
        "total_cost_pkr": total_cost_pkr,
        "architecture_premium_pkr": architecture_premium_pkr,
        "effective_date": MIGRATION_DATE,
        "source": source,
        "confidence": confidence,
        "active": "Yes",
        "region": "Pakistan",
        "notes": notes,
        "included_components": included_components,
    }


def build_unified_rows(
    legacy_rows: Sequence[tuple[float, float]],
) -> list[dict[str, str]]:
    rows = [
        _row(
            f"SOLAR-EXACT-{index:03d}",
            "solar_system",
            "exact",
            "standard",
            size_exact=_number_text(size),
            size_unit="kW",
            total_cost_pkr=_number_text(total),
            source="Previous GreenInvest default",
            confidence="Medium",
            notes="Editable exact installed-system reference including a standard PV inverter",
            included_components="pv_inverter",
        )
        for index, (size, total) in enumerate(legacy_rows, start=1)
    ]
    for index, (minimum, maximum) in enumerate(
        ((21, 40), (41, 60), (61, 100)),
        start=1,
    ):
        rows.append(
            _row(
                f"SOLAR-RANGE-{index:03d}",
                "solar_system",
                "range",
                "commercial",
                size_min=str(minimum),
                size_max=str(maximum),
                size_unit="kW",
                cost_per_unit_pkr="85000",
                source="Provisional commercial assumption",
                confidence="Low",
                notes="Editable large-system screening estimate",
            )
        )
    for index, (minimum, maximum) in enumerate(
        ((2.5, 20), (25, 100), (105, 200)),
        start=1,
    ):
        rows.append(
            _row(
                f"BATTERY-{index:03d}",
                "battery",
                "range",
                "LiFePO4",
                size_min=_number_text(minimum),
                size_max=_number_text(maximum),
                size_unit="kWh",
                cost_per_unit_pkr="75000",
                source="GreenInvest screening assumption",
                confidence="Low",
                notes="Editable battery equipment estimate",
            )
        )
    rows.extend(
        (
            _row(
                "PV-INV-001",
                "pv_inverter",
                "range",
                "standard",
                size_min="1",
                size_max="100",
                size_unit="kW",
                cost_per_unit_pkr="35000",
                source="GreenInvest screening allowance",
                confidence="Low",
                notes="Editable PV inverter estimate",
            ),
            _row(
                "BAT-INV-001",
                "battery_inverter",
                "range",
                "standard",
                size_min="1",
                size_max="100",
                size_unit="kW",
                cost_per_unit_pkr="35000",
                source="GreenInvest screening allowance",
                confidence="Low",
                notes="Editable battery inverter estimate",
            ),
            _row(
                "HYBRID-001",
                "single_hybrid",
                "range",
                "standard",
                size_min="1",
                size_max="100",
                size_unit="kW",
                cost_per_unit_pkr="50000",
                source="GreenInvest screening allowance",
                confidence="Low",
                notes="Single shared hybrid inverter; replaces separate inverter records",
            ),
            _row(
                "AC-COUPLED-001",
                "ac_coupled",
                "range",
                "standard",
                size_min="1",
                size_max="100",
                size_unit="kW",
                architecture_premium_pkr="100000",
                source="GreenInvest screening allowance",
                confidence="Low",
                notes="Editable AC-coupling architecture premium",
            ),
            _row(
                "MODULAR-HYBRID-001",
                "modular_hybrid",
                "range",
                "standard",
                size_min="1",
                size_max="100",
                size_unit="kW",
                architecture_premium_pkr="150000",
                source="GreenInvest screening allowance",
                confidence="Low",
                notes="Editable modular-hybrid architecture premium",
            ),
        )
    )
    return rows


def _write_unified(path: Path, rows: Sequence[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COST_CATALOGUE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def migrate(
    source: Path,
    backup: Path,
    *,
    overwrite: bool = False,
) -> str:
    source = source.resolve()
    backup = backup.resolve()
    if source == backup:
        raise ValueError("The source and backup paths must be different.")
    if backup.exists() and not overwrite:
        raise FileExistsError(
            f"Backup already exists: {backup}. Use --overwrite to replace it."
        )

    legacy_rows = _legacy_solar_rows(source)
    unified_rows = build_unified_rows(legacy_rows)
    source.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            suffix=".csv",
            prefix=".default_costs_",
            dir=source.parent,
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
        _write_unified(temporary_path, unified_rows)
        catalogue = load_cost_catalogue(temporary_path)

        backup.parent.mkdir(parents=True, exist_ok=True)
        backup_temp = backup.with_name(f".{backup.name}.tmp")
        shutil.copy2(source, backup_temp)
        os.replace(backup_temp, backup)
        os.replace(temporary_path, source)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    return "\n".join(
        (
            "GreenInvest default-cost migration completed.",
            f"Source: {source}",
            f"Legacy backup: {backup}",
            f"Preserved exact solar records: {len(legacy_rows)}",
            f"Unified records written: {len(unified_rows)}",
            f"Active catalogue SHA-256: {catalogue.metadata.active_records_sha256}",
            "The live file is UTF-8 CSV and can now be edited without Python changes.",
        )
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate GreenInvest's legacy solar-cost CSV once."
    )
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--backup", type=Path, default=DEFAULT_BACKUP)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow replacement of an existing legacy backup.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = migrate(args.source, args.backup, overwrite=args.overwrite)
    except (CatalogueValidationError, FileExistsError, ValueError) as exc:
        print(f"Migration failed safely: {exc}", file=sys.stderr)
        return 1
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
