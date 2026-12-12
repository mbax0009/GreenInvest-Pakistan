from __future__ import annotations

import html
from functools import lru_cache
from pathlib import Path

import streamlit as st

from greeninvest.core.models import (
    AnalysisBundle,
    ComponentVerdict,
    DecisionResult,
    OverallVerdict,
)


@lru_cache(maxsize=1)
def _theme_css() -> str:
    return Path(__file__).with_name("theme.css").read_text(encoding="utf-8")


def apply_global_style() -> None:
    """Apply the shared GreenInvest visual system."""

    st.markdown(
        f"<style>{_theme_css()}</style>",
        unsafe_allow_html=True,
    )


def sidebar_brand() -> None:
    st.markdown(
        """
        <div class="gi-brand" aria-label="GreenInvest Pakistan">
          <div class="gi-brand-mark" aria-hidden="true">GI</div>
          <div>
            <div class="gi-brand-name">GREENINVEST</div>
            <div class="gi-brand-tagline">Solar decisions, explained clearly</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def compact_header(
    page: str,
    bundle: AnalysisBundle | None,
    *,
    unsaved: bool = False,
) -> None:
    if bundle is None:
        config = st.session_state.get("draft_config")
        city = getattr(config, "city", "Not selected")
        solar = "Not calculated"
        battery = "Not calculated"
        status = "Enter details"
        status_style = "warning"
    else:
        selected = (
            (
                bundle.selected_evaluation.plan
                if bundle.selected_evaluation is not None
                else None
            )
            if bundle.plan_contract is not None
            else bundle.selected
        )
        city = bundle.config.city
        solar = f"{selected.system_size_kw:g} kW" if selected is not None else "None"
        battery = (
            f"{selected.battery_size_kwh:g} kWh"
            if selected is not None and selected.battery_size_kwh > 0
            else "None"
        )
        consumer = bundle.decision.consumer_decision
        status = (
            "Draft changes"
            if unsaved
            else bundle.plan_contract.status
            if bundle.plan_contract is not None and selected is None
            else consumer.status.value
            if consumer is not None
            else bundle.decision.overall_verdict.value
        )
        status_upper = status.upper()
        status_style = (
            "risk"
            if "NO FEASIBLE" in status_upper or status_upper in {"NO", "FAIL"}
            else "warning"
            if unsaved
            or any(
                word in status_upper
                for word in ("CONDITION", "MORE INFORMATION", "DRAFT", "MAYBE")
            )
            else ""
        )

    st.markdown(
        f"""
        <header class="gi-compact-header" aria-label="Current decision summary">
          <div class="gi-header-title">
            <div class="gi-header-orb" aria-hidden="true"><span class="gi-sun-symbol"></span></div>
            <div>
              <div class="gi-eyebrow">GreenInvest Pakistan</div>
              <h1>{html.escape(page)}</h1>
            </div>
          </div>
          <div class="gi-header-facts">
            <div class="gi-header-fact"><small>City</small><strong>{html.escape(str(city))}</strong></div>
            <div class="gi-header-fact"><small>Solar plan</small><strong>{html.escape(solar)}</strong></div>
            <div class="gi-header-fact"><small>Battery</small><strong>{html.escape(battery)}</strong></div>
            <div class="gi-header-fact status {status_style}"><small>Decision status</small><strong>{html.escape(status)}</strong></div>
          </div>
        </header>
        """,
        unsafe_allow_html=True,
    )


def hero(bundle: AnalysisBundle) -> None:
    consumer_decision_banner(bundle.decision)


def empty_state(title: str, body: str) -> None:
    st.markdown(
        f"""
        <div class="gi-empty-state" role="status">
          <div class="gi-empty-icon" aria-hidden="true"></div>
          <div><strong>{html.escape(title)}</strong><span>{html.escape(body)}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section(kicker: str, title: str, description: str) -> None:
    st.markdown(
        f"""
        <div class="gi-section">
          <small>{html.escape(kicker)}</small>
          <h2>{html.escape(title)}</h2>
          <p>{html.escape(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def metric_card(
    label: str,
    value: str,
    note: str,
    status: str = "good",
) -> None:
    status_name = {
        "good": "Pass",
        "warning": "Check",
        "risk": "Fail",
        "info": "Info",
    }.get(status, "Info")
    st.markdown(
        f"""
        <div class="gi-card {html.escape(status)}">
          <div class="gi-card-label">{status_name} · {html.escape(label)}</div>
          <div class="gi-card-value">{html.escape(value)}</div>
          <div class="gi-card-note">{html.escape(note)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _verdict_style(verdict: OverallVerdict) -> str:
    if verdict in {OverallVerdict.NO, OverallVerdict.NO_FEASIBLE_PLAN}:
        return "risk"
    if verdict in {
        OverallVerdict.YES_WITH_CONDITIONS,
        OverallVerdict.MAYBE,
        OverallVerdict.NOT_ENOUGH_INFORMATION,
    }:
        return "warning"
    return ""


def consumer_decision_banner(decision: DecisionResult) -> None:
    st.markdown(
        f"""
        <section class="gi-verdict {_verdict_style(decision.overall_verdict)}" aria-label="Overall solar decision">
          <div class="gi-eyebrow">Your overall decision</div>
          <div class="gi-verdict-value">{html.escape(decision.overall_verdict.value)}</div>
          <h2>{html.escape(decision.headline)}</h2>
          <div class="gi-verdict-config">{html.escape(decision.recommended_configuration)}</div>
          <div class="gi-verdict-action"><span>Recommended next step</span>{html.escape(decision.recommended_action)}</div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def decision_banner(headline: str, summary: str, code: str) -> None:
    status = (
        "risk"
        if code
        in {
            "NO_FULLY_COMPLIANT_PLAN",
            "INSTALLER_QUOTE_REJECTED",
            "FINANCIALLY_UNJUSTIFIED",
        }
        else "warning"
        if "CONDITION" in code or "REVISION" in code
        else ""
    )
    st.markdown(
        f"""
        <div class="gi-verdict {status}">
          <div class="gi-eyebrow">Decision · {html.escape(code)}</div>
          <h2>{html.escape(headline)}</h2>
          <div class="gi-verdict-config">{html.escape(summary)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def component_verdict_card(verdict: ComponentVerdict) -> None:
    status_value = verdict.status.value
    if status_value in {
        "NO",
        "FAIL",
        "NOT MET",
        "TOO LARGE",
        "TOO SMALL",
        "LOW",
    }:
        style = "risk"
    elif status_value in {
        "MAYBE",
        "PARTIAL",
        "NEARLY MET",
        "UNCERTAIN",
        "INCOMPLETE",
        "HIGH",
        "NOT PROVIDED",
        "NOT ENOUGH INFORMATION",
        "INSUFFICIENT DATA",
        "YES, WITH CONDITIONS",
    }:
        style = "warning"
    else:
        style = "good"
    st.markdown(
        f"""
        <article class="gi-component {style}">
          <span class="gi-component-status">{html.escape(status_value)}</span>
          <h3>{html.escape(verdict.label)}</h3>
          <div class="gi-evidence-list">
            <div class="gi-evidence-item"><b>Meaning</b><span>{html.escape(verdict.meaning)}</span></div>
            <div class="gi-evidence-item"><b>Evidence</b><span>{html.escape(verdict.evidence)}</span></div>
            <div class="gi-evidence-item"><b>Do this</b><span>{html.escape(verdict.action)}</span></div>
            <div class="gi-evidence-item"><b>Could change</b><span>{html.escape(verdict.changes_verdict)}</span></div>
          </div>
        </article>
        """,
        unsafe_allow_html=True,
    )


def chart_summary(text: str) -> None:
    st.markdown(
        f'<div class="gi-summary"><div><strong>What this shows</strong><br>{html.escape(text)}</div></div>',
        unsafe_allow_html=True,
    )
