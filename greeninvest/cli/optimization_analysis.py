from __future__ import annotations

import argparse
import sys
from pathlib import Path

from greeninvest.config.model_version import MODEL_VERSION
from greeninvest.services.research_service import (
    filter_city,
    rank_options,
    read_analysis_table,
    write_analysis_table,
)

ROOT = Path(__file__).resolve().parents[2]


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        description="Rank research scenarios for one transparent objective."
    )
    command.add_argument(
        "--input",
        type=Path,
        default=ROOT / "outputs" / "scenario_results_v3.parquet",
    )
    command.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "objective_ranking_v3.csv",
    )
    command.add_argument("--city")
    command.add_argument(
        "--objective",
        choices=("highest-npv", "fastest-payback", "lowest-export", "low-budget"),
        default="highest-npv",
    )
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
        output = rank_options(source, args.objective)
        write_analysis_table(output, args.output, overwrite=args.overwrite)
    except (FileNotFoundError, FileExistsError, ValueError) as error:
        print(f"Objective analysis failed: {error}", file=sys.stderr)
        return 2
    print(f"Saved objective ranking: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
