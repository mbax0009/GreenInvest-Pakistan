from __future__ import annotations

import argparse
import sys
from pathlib import Path

from greeninvest.config.model_version import MODEL_VERSION
from greeninvest.services.research_service import (
    filter_city,
    portfolio_uncertainty,
    read_analysis_table,
    write_analysis_table,
)

ROOT = Path(__file__).resolve().parents[2]


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        description=(
            "Run a portfolio screening resample. This is separate from the "
            "live user-plan uncertainty model."
        )
    )
    command.add_argument(
        "--input",
        type=Path,
        default=ROOT / "outputs" / "scenario_results_v3.parquet",
    )
    command.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "portfolio_uncertainty_v3.parquet",
    )
    command.add_argument("--simulations", type=int, default=300)
    command.add_argument("--random-seed", type=int, default=42)
    command.add_argument("--city")
    command.add_argument("--model-version", default=MODEL_VERSION)
    command.add_argument("--allow-legacy", action="store_true")
    command.add_argument("--overwrite", action="store_true")
    return command


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.model_version != MODEL_VERSION:
        print(f"Unsupported model version: {args.model_version}", file=sys.stderr)
        return 2
    try:
        source = filter_city(
            read_analysis_table(args.input, allow_legacy=args.allow_legacy),
            args.city,
        )
        output = portfolio_uncertainty(
            source,
            simulations=args.simulations,
            random_seed=args.random_seed,
        )
        write_analysis_table(
            output,
            args.output,
            overwrite=args.overwrite,
            random_seed=args.random_seed,
        )
    except (FileNotFoundError, FileExistsError, ValueError) as error:
        print(f"Portfolio uncertainty analysis failed: {error}", file=sys.stderr)
        return 2
    print(f"Saved {args.simulations:,} portfolio screening cases: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
