from __future__ import annotations

import os
from typing import Any, cast

import streamlit as st

from greeninvest.pages import methodology_engine as _engine

PUBLIC_MODE_ENV = "GREENINVEST_PUBLIC_MODE"


def public_mode_enabled() -> bool:
    return os.getenv(PUBLIC_MODE_ENV, "").strip().casefold() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _render_public_pricing_notice(_cost_data) -> None:
    st.info(
        "Market-price editing is disabled on this public deployment. "
        "Run GreenInvest locally or in an authenticated admin environment to "
        "update the validated catalogue.",
        icon=":material/lock:",
    )


if public_mode_enabled():
    engine_module = cast(Any, _engine)
    engine_module._render_pricing_editor = _render_public_pricing_notice

render = _engine.render

__all__ = ["PUBLIC_MODE_ENV", "public_mode_enabled", "render"]
