from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_vercel_configuration_uses_the_serverless_safe_contract() -> None:
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))

    assert config["framework"] == "fastapi"
    assert config["regions"] == ["bom1"]
    assert config["env"]["GREENINVEST_PUBLIC_MODE"] == "1"
    assert config["env"]["GREENINVEST_SERVERLESS"] == "1"
    assert config["env"]["GREENINVEST_MEMORY_PROFILE"] == "lean"
    assert config["env"]["GREENINVEST_CALCULATION_WORKERS"] == "1"
    assert config["env"]["GREENINVEST_MAX_COMPLETED_JOBS"] == "1"
    assert config["env"]["GREENINVEST_MAX_RESULT_CACHE"] == "1"
    assert "prepare-vercel-public.mjs" in config["buildCommand"]

    function = config["functions"]["src/index.py"]
    assert function["maxDuration"] == 300
    assert function["includeFiles"] == "data/**"
    assert "tests/**" in function["excludeFiles"]
    assert "frontend/**" in function["excludeFiles"]


def test_vercel_entrypoint_and_python_version_are_pinned() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    entrypoint = (ROOT / "src" / "index.py").read_text(encoding="utf-8")

    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.12"
    assert 'entrypoint = "src.index:app"' in pyproject
    assert "from greeninvest.api.main import app" in entrypoint
    assert not (ROOT / "render.yaml").exists()
