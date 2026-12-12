from __future__ import annotations

import html
from functools import lru_cache
from pathlib import Path

import streamlit as st

from greeninvest.config.tariffs import PAKISTAN_CONSUMPTION_SLABS

RECOMMEND_JOURNEY = "recommend"
QUOTE_JOURNEY = "quote"


@lru_cache(maxsize=1)
def _experience_css() -> str:
    folder = Path(__file__).parent
    files = ("solar_nocturne.css", "contrast.css")
    return "\n".join(
        (folder / filename).read_text(encoding="utf-8") for filename in files
    )


def apply_experience_style() -> None:
    st.markdown(f"<style>{_experience_css()}</style>", unsafe_allow_html=True)


def _open_workspace(journey: str) -> None:
    st.session_state.experience_screen = "workspace"
    st.session_state.selected_journey = journey
    st.session_state.main_navigation = "My Decision"
    st.session_state.reset_workspace_scroll = True
    st.session_state.pop("applied_journey", None)


def go_home() -> None:
    st.session_state.experience_screen = "home"


def render_home() -> None:
    """Render the fast, calculation-free public entry experience."""

    st.markdown(
        """
        <div class="gi-home-shell">
          <nav class="gi-home-nav" aria-label="Primary navigation">
            <a class="gi-home-brand" href="#top" aria-label="GreenInvest Pakistan home">
              <span class="gi-home-brand-mark" aria-hidden="true">GI</span>
              <span><b>GREENINVEST</b><small>PAKISTAN</small></span>
            </a>
            <div class="gi-home-nav-links">
              <a href="#how-it-works">How it works</a>
              <a href="#evidence">What we assess</a>
              <a class="gi-home-nav-cta" href="#choose-path">Start my decision</a>
            </div>
          </nav>

          <section class="gi-home-hero" id="top">
            <div class="gi-home-orbits" aria-hidden="true">
              <i></i><i></i><i></i><span></span>
            </div>
            <div class="gi-home-hero-copy">
              <div class="gi-home-kicker"><span></span> Solar decision intelligence for Pakistan</div>
              <h1>Your solar decision,<br><em>finally clear.</em></h1>
              <p>Tell us about your electricity use, bill, budget, roof and backup needs. GreenInvest turns them into one practical answer about solar, battery storage and inverter capacity.</p>
              <div class="gi-home-hero-actions">
                <a class="gi-home-primary-action" href="#choose-path">Start my solar decision <b aria-hidden="true">&rarr;</b></a>
                <span><b>Independent screening</b><small>Built to explain the recommendation, not just calculate it.</small></span>
              </div>
            </div>
            <aside class="gi-home-question-card" aria-label="Questions GreenInvest answers">
              <div class="gi-home-question-head"><span>YOUR DECISION BRIEF</span><i aria-hidden="true"></i></div>
              <p>Should I install solar?</p>
              <p>What should I install?</p>
              <p>What will it cost?</p>
              <p>What will my bill become?</p>
              <div class="gi-home-question-answer"><span>AND MOST IMPORTANTLY</span><strong>Why?</strong></div>
            </aside>
          </section>
        </div>
        <div class="gi-home-main" id="choose-path">
          <div class="gi-home-section-heading">
            <span class="gi-home-section-index">01 / CHOOSE YOUR PATH</span>
            <div><h2>Where are you starting?</h2><p>Pick the journey that matches what you have today. You can change the details later.</p></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    recommend_col, quote_col = st.columns(2, gap="large")
    with recommend_col:
        st.markdown(
            """
            <article class="gi-path-card gi-path-recommend">
              <div class="gi-path-card-top"><span>01</span><i aria-hidden="true"></i></div>
              <div><small>START FROM YOUR NEEDS</small><h3>Recommend my<br>solar system</h3></div>
              <p>Get a complete solar, battery and inverter recommendation built around your consumption, target bill, budget, roof and backup priorities.</p>
              <ul><li>System size and equipment</li><li>Cost and future bill</li><li>A plain-language verdict</li></ul>
            </article>
            """,
            unsafe_allow_html=True,
        )
        st.button(
            "Build my recommendation  →",
            type="primary",
            width="stretch",
            key="home_recommend_journey",
            on_click=_open_workspace,
            args=(RECOMMEND_JOURNEY,),
        )

    with quote_col:
        st.markdown(
            """
            <article class="gi-path-card gi-path-quote">
              <div class="gi-path-card-top"><span>02</span><i aria-hidden="true"></i></div>
              <div><small>START FROM A PROPOSAL</small><h3>Check an<br>installer quote</h3></div>
              <p>Enter what an installer offered and test its sizing, price, expected savings, battery capability and fit for your actual priorities.</p>
              <ul><li>Quote sizing check</li><li>Price and outcome comparison</li><li>Clear issues to ask about</li></ul>
            </article>
            """,
            unsafe_allow_html=True,
        )
        st.button(
            "Check my installer quote  →",
            width="stretch",
            key="home_quote_journey",
            on_click=_open_workspace,
            args=(QUOTE_JOURNEY,),
        )

    st.markdown(
        """
        <div class="gi-home-main gi-home-process" id="how-it-works">
          <div class="gi-home-section-heading">
            <span class="gi-home-section-index">02 / HOW IT WORKS</span>
            <div><h2>Three steps to a decision.</h2><p>No solar expertise required. Every assumption stays visible and editable.</p></div>
          </div>
          <div class="gi-process-grid">
            <article><span>01</span><div class="gi-process-icon usage" aria-hidden="true"></div><h3>Describe your home</h3><p>Add electricity use, bills, roof space and the appliances that matter during outages.</p></article>
            <article><span>02</span><div class="gi-process-icon guardrails" aria-hidden="true"></div><h3>Set your guardrails</h3><p>Choose the bill target, maximum budget and whether each requirement is firm or flexible.</p></article>
            <article><span>03</span><div class="gi-process-icon verdict" aria-hidden="true"></div><h3>See the verdict</h3><p>Get one recommended configuration, expected cost and bill, plus the evidence behind it.</p></article>
          </div>
        </div>
        <section class="gi-evidence-band" id="evidence">
          <div><span class="gi-home-section-index light">03 / WHAT WE ASSESS</span><h2>A recommendation grounded<br>in your real constraints.</h2></div>
          <div class="gi-evidence-grid">
            <span><i></i><b>Electricity use</b></span>
            <span><i></i><b>Current and target bill</b></span>
            <span><i></i><b>Budget and roof space</b></span>
            <span><i></i><b>Solar yield by city</b></span>
            <span><i></i><b>Battery backup needs</b></span>
            <span><i></i><b>Tariffs and equipment costs</b></span>
          </div>
        </section>
        <footer class="gi-home-footer">
          <div class="gi-home-brand"><span class="gi-home-brand-mark">GI</span><span><b>GREENINVEST</b><small>PAKISTAN</small></span></div>
          <p>Monthly screening estimates for consumer decision support. Not an installer design.</p>
        </footer>
        """,
        unsafe_allow_html=True,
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
            Residential units pass progressively through each applicable band. The fixed charge is Rs. 75/month for single-phase or Rs. 150/month for three-phase. Commercial and industrial calculations use separate connected-load schedules. Manual bill-specific tariff inputs override the supplied schedule.
          </div>
          <div class="gi-tariff-table-wrap">
            <table>
              <thead><tr><th>Progressive monthly band</th><th>Base rate</th></tr></thead>
              <tbody>{_tariff_schedule_markup()}</tbody>
            </table>
          </div>
          <p class="gi-tariff-note">The official source and effective date were not supplied. Confirm the schedule against your latest bill before making a purchase.</p>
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
