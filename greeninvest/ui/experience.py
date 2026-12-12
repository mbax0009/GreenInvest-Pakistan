from __future__ import annotations

import html

import streamlit as st

from greeninvest.config.tariffs import PAKISTAN_CONSUMPTION_SLABS
from greeninvest.ui.experience_home import (
    QUOTE_JOURNEY,
    RECOMMEND_JOURNEY,
    apply_experience_style,
    go_home,
    render_home,
)


def _tariff_schedule_markup() -> str:
    rows: list[str] = []
    for slab in PAKISTAN_CONSUMPTION_SLABS:
        rows.append(
            "<tr>"
            f"<td>{html.escape(slab.label)}</td>"
            f"<td>Rs. {slab.base_rate_pkr_kwh:,.2f}/kWh</td>"
            "</tr>"
        )
    return "".join(rows)


def render_journey_context(journey: str) -> None:
    quote = journey == QUOTE_JOURNEY
    label = "Installer quote check" if quote else "Guided recommendation"
    copy = (
        "Verify the proposal against your use, budget, bill target and backup needs."
        if quote
        else "Build one complete solar, battery and inverter decision from your needs."
    )
    accent = "teal" if quote else "lime"
    st.markdown(
        f"""
        <div class="gi-journey-context {accent}" role="status">
          <span>{html.escape(label)}</span><p>{html.escape(copy)}</p>
        </div>
        <details class="gi-tariff-brief">
          <summary><span>Residential electricity tariff reference</span><b>View 9 bands</b></summary>
          <div class="gi-tariff-brief-copy">
            <strong>Base tariff only.</strong> Residential units pass progressively through each applicable band. The fixed charge is Rs. 75/month for single-phase or Rs. 150/month for three-phase. Commercial and industrial calculations use their separate connected-load schedules. Manual bill-specific tariff inputs override the supplied schedule.
          </div>
          <div class="gi-tariff-table-wrap">
            <table>
              <thead><tr><th>Progressive monthly band</th><th>Base rate</th></tr></thead>
              <tbody>{_tariff_schedule_markup()}</tbody>
            </table>
          </div>
          <p class="gi-tariff-note"><strong>Expect other bill items.</strong> Your utility bill may also contain taxes, fuel price adjustments, quarterly tariff adjustments, duties, surcharges, meter or service charges, arrears, and other utility or regulatory items. GreenInvest excludes those extras unless you enter them, so the final bill can be higher. The official source and effective date for this slab schedule were not supplied; confirm it against your latest bill before purchase.</p>
        </details>
        """,
        unsafe_allow_html=True,
    )


__all__ = [
    "QUOTE_JOURNEY",
    "RECOMMEND_JOURNEY",
    "apply_experience_style",
    "go_home",
    "render_home",
    "render_journey_context",
]
