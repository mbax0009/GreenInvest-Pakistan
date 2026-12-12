from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from greeninvest.config.model_version import MODEL_VERSION
from greeninvest.services.research_service import (
    filter_city,
    quality_report,
    rank_options,
    read_analysis_table,
    write_analysis_table,
)

ROOT = Path(__file__).resolve().parents[2]


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        description="Create a compact, transparent research-output overview."
    )
    command.add_argument(
        "--input",
        type=Path,
        default=ROOT / "outputs" / "scenario_results_v3.parquet",
    )
    command.add_argument(
        "--output",
        type=Path,
        default=ROOT / "outputs" / "analysis_overview_v3.csv",
    )
    command.add_argument("--city")
    command.add_argument(
        "--objective",
        choices=("highest-npv", "fastest-payback", "lowest-export", "low-budget"),
        default="highest-npv",
    )
    command.add_argument("--top", type=int, default=25)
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
        ranked = rank_options(source, args.objective).head(max(1, args.top))
        ranked = ranked.assign(report_section="Objective-ranked scenario")
        checks = quality_report(source).assign(report_section="Quality check")
        output = pd.concat([ranked, checks], ignore_index=True, sort=False)
        write_analysis_table(output, args.output, overwrite=args.overwrite)
    except (FileNotFoundError, FileExistsError, ValueError) as error:
        print(f"Analysis failed: {error}", file=sys.stderr)
        return 2
    print(f"Saved analysis overview: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
