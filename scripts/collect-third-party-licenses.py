"""Collect wheel-supplied licence material for the Windows distribution."""

from __future__ import annotations

import argparse
import importlib.metadata as metadata
import re
import shutil
import sys
import tomllib
from pathlib import Path, PurePosixPath


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._") or "notice"


def _is_licence_file(value: str) -> bool:
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    name = path.name.casefold()
    if name == "licenseref-qt-commercial.txt":
        return False
    return "/licenses/" in f"/{normalized.casefold()}" or name.startswith(
        ("license", "licence", "copying", "notice", "copyright")
    )


def _copy_distribution_licences(
    distribution: metadata.Distribution,
    destination: Path,
) -> int:
    copied = 0
    seen: set[str] = set()
    for entry in distribution.files or ():
        relative = str(entry).replace("\\", "/")
        if not _is_licence_file(relative):
            continue
        source = Path(distribution.locate_file(entry))
        if not source.is_file():
            continue
        target_name = _safe_name(relative.replace("/", "__"))
        if target_name.casefold() in seen:
            continue
        seen.add(target_name.casefold())
        shutil.copy2(source, destination / target_name)
        copied += 1
    return copied


def collect(project_root: Path, destination: Path, lock_file: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    lock = tomllib.loads(lock_file.read_text(encoding="utf-8"))
    packages = lock.get("packages", [])
    if not isinstance(packages, list) or not packages:
        raise RuntimeError("The desktop lock contains no packages.")

    core_licence = Path(sys.base_prefix) / "LICENSE.txt"
    if not core_licence.is_file():
        raise RuntimeError(f"Python licence not found: {core_licence}")
    shutil.copy2(core_licence, destination / "PYTHON-3.13.txt")

    legal_root = project_root / "legal"
    for name in (
        "GPL-3.0.txt",
        "LGPL-3.0.txt",
        "CHROMIUM-BSD.txt",
        "WINDOWS-OPEN-SOURCE-NOTICE.txt",
    ):
        source = legal_root / name
        if not source.is_file():
            raise RuntimeError(f"Required legal notice not found: {source}")
        shutil.copy2(source, destination / name)

    manifest = [
        "GreenInvest Pakistan Windows third-party manifest",
        "",
        "Licence files below were taken from the exact hash-locked wheels used",
        "for this build. Qt/PySide use the LGPL path stated in the top-level",
        "WINDOWS-OPEN-SOURCE-NOTICE.txt, not the alternative commercial path.",
        "",
    ]
    qt_covered = {"pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6"}
    for package in packages:
        if not isinstance(package, dict):
            raise RuntimeError("Invalid package entry in the desktop lock.")
        name = str(package.get("name", "")).strip()
        expected_version = str(package.get("version", "")).strip()
        if not name or not expected_version:
            raise RuntimeError("A locked package is missing its name or version.")
        distribution = metadata.distribution(name)
        if distribution.version != expected_version:
            raise RuntimeError(
                f"{name} version {distribution.version} does not match {expected_version}."
            )
        package_destination = destination / _safe_name(f"{name}-{expected_version}")
        package_destination.mkdir(parents=True, exist_ok=True)
        copied = _copy_distribution_licences(distribution, package_destination)
        if copied == 0 and name.casefold() not in qt_covered:
            raise RuntimeError(f"No wheel-supplied licence file found for {name}.")
        if copied == 0:
            package_destination.rmdir()
        expression = str(
            distribution.metadata.get("License-Expression", "") or ""
        ).strip()
        declared = str(distribution.metadata.get("License", "") or "").strip()
        licence = expression or declared
        if "\n" in licence or "\r" in licence or len(licence) > 160:
            licence = "See copied licence files"
        manifest.append(
            f"- {name} {expected_version} | {licence or 'See copied licence files'}"
        )

    (destination / "THIRD-PARTY-MANIFEST.txt").write_text(
        "\n".join(manifest) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--lock-file", type=Path, required=True)
    args = parser.parse_args()
    collect(
        args.project_root.resolve(),
        args.destination.resolve(),
        args.lock_file.resolve(),
    )


if __name__ == "__main__":
    main()
