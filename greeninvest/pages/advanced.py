from __future__ import annotations

import hashlib
import math
from dataclasses import replace

import pandas as pd
import streamlit as st

from greeninvest.core.identifiers import configuration_hash
from greeninvest.services.data_service import city_details
from greeninvest.services.simulation_service import (
    assumption_table,
    run_sensitivity,
    run_uncertainty,
)
from greeninvest.ui.charts import sensitivity_chart, uncertainty_histogram
from greeninvest.ui.components import chart_summary, metric_card, section
from greeninvest.ui.formatting import format_pkr


def _friendly_run_table(frame: pd.DataFrame) -> pd.DataFrame:
    columns = {
        "run": "Simulation run",
        "solar_resource_multiplier": "Solar resource factor",
        "additional_performance_loss_points": "Additional loss points",
        "consumption_multiplier": "Electricity-use factor",
        "tariff_outlook_multiplier": "Tariff outlook factor",
        "export_value_multiplier": "Export value factor",
        "installation_cost_multiplier": "Installation cost factor",
        "equipment_cost_multiplier": "Equipment cost factor",
        "battery_degradation_multiplier": "Battery degradation factor",
        "replacement_year_shift": "Replacement-year shift",
        "financing_rate_multiplier": "Financing-rate factor",
        "npv_pkr": "Cash NPV (PKR)",
        "incremental_battery_npv_pkr": "Incremental battery NPV (PKR)",
        "simple_payback_years": "Simple payback (years)",
        "discounted_payback_years": "Discounted payback (years)",
        "export_share_percent": "Solar export share (%)",
        "error": "Invalid-run reason",
    }
    available = [column for column in columns if column in frame.columns]
    return frame[available].rename(columns=columns)


def render(bundle, city_data: pd.DataFrame) -> None:
    selected = (
        (
            bundle.selected_evaluation.plan
            if bundle.selected_evaluation is not None
            else None
        )
        if bundle.plan_contract is not None
        else bundle.selected
    )
    if selected is None:
        st.error(
            "Advanced simulations require a mandatory-compliant primary plan. Resolve the conflicting requirements or choose an explicitly labelled comparison plan first."
        )
        return
    config = replace(
        selected.configuration,
        selected_system_size_kw=selected.system_size_kw,
        solar_quote_pkr=selected.solar_cost_pkr,
        battery_required=selected.battery_size_kwh > 0,
        battery_size_kwh=selected.battery_size_kwh,
        battery_total_cost_pkr=selected.battery_cost_pkr,
        inverter_rating_kw=selected.inverter_rating_kw,
        inverter_surge_rating_kw=selected.inverter_surge_rating_kw,
        system_architecture=selected.system_architecture,
    )
    catalogue = bundle.cost_catalogue_metadata
    identity = "|".join(
        (
            configuration_hash(config),
            catalogue.schema_version if catalogue is not None else "",
            catalogue.file_sha256 if catalogue is not None else "",
            catalogue.active_records_sha256 if catalogue is not None else "",
            (
                catalogue.latest_effective_date.isoformat()
                if catalogue is not None and catalogue.latest_effective_date is not None
                else ""
            ),
        )
    )
    config_hash = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    details = city_details(city_data, config.city)
    pvout = float(details["pvout_kwh_per_kw_year"])

    section(
        "06 - Advanced Analysis",
        "Run sensitivity and Monte Carlo uncertainty only when you ask",
        "These tools test the selected user's plan. They are not precomputed, and they do not load the national scenario library.",
    )
    st.info(
        "Advanced outputs support a screening decision; they do not turn a monthly model into an engineering design.",
        icon=":material/info:",
    )

    sensitivity_col, uncertainty_col = st.columns(2)
    with sensitivity_col:
        st.markdown("#### Sensitivity")
        st.write(
            "Tests one driver at a time around the selected plan and ranks the resulting NPV range."
        )
        sensitivity_button = st.button(
            "Run sensitivity analysis",
            type="primary",
            width="stretch",
            key="advanced_sensitivity_button",
        )
    with uncertainty_col:
        st.markdown("#### Monte Carlo uncertainty simulation")
        simulations = st.number_input(
            "Number of simulated cases",
            min_value=100,
            max_value=5_000,
            value=300,
            step=100,
            key="advanced_simulation_count",
        )
        seed = st.number_input(
            "Random seed",
            min_value=0,
            max_value=2_147_483_647,
            value=int(config_hash[:8], 16) % 2_147_483_648,
            step=1,
            key="advanced_random_seed",
        )
        uncertainty_button = st.button(
            "Run Monte Carlo uncertainty simulation",
            type="primary",
            width="stretch",
            key="advanced_uncertainty_button",
        )

    if sensitivity_button:
        with st.spinner("Testing the selected plan's main assumptions..."):
            st.session_state.sensitivity_result = run_sensitivity(config, pvout)
            st.session_state.sensitivity_hash = config_hash

    sensitivity = (
        st.session_state.sensitivity_result
        if st.session_state.sensitivity_hash == config_hash
        else None
    )
    if sensitivity is not None:
        section(
            "Sensitivity result",
            "The widest tested NPV ranges",
            "A wide bar indicates an assumption that deserves stronger evidence before purchase.",
        )
        st.plotly_chart(
            sensitivity_chart(sensitivity),
            width="stretch",
            config={"displayModeBar": False},
            key="advanced_sensitivity_chart",
        )
        top_driver = sensitivity.iloc[0]
        chart_summary(
            f"{top_driver['Driver']} has the widest tested NPV range at "
            f"{format_pkr(float(top_driver['NPV swing']))}. Only one input is changed at a time."
        )
        sensitivity_display = sensitivity.rename(
            columns={
                "Lower-case NPV": "Lower tested NPV (PKR)",
                "Base NPV": "Selected-plan NPV (PKR)",
                "Upper-case NPV": "Upper tested NPV (PKR)",
                "NPV swing": "Tested NPV range (PKR)",
            }
        )
        st.dataframe(
            sensitivity_display,
            hide_index=True,
            width="stretch",
        )
        st.download_button(
            "Download sensitivity results",
            sensitivity_display.to_csv(index=False).encode("utf-8"),
            "greeninvest_sensitivity.csv",
            "text/csv",
            width="stretch",
        )

    if uncertainty_button:
        with st.spinner(f"Running {int(simulations):,} documented screening cases..."):
            st.session_state.simulation_result = run_uncertainty(
                config,
                pvout,
                simulations=int(simulations),
                random_seed=int(seed),
            )
            st.session_state.simulation_hash = config_hash

    simulation = (
        st.session_state.simulation_result
        if st.session_state.simulation_hash == config_hash
        else None
    )
    if simulation is not None:
        section(
            "Monte Carlo uncertainty result",
            "Estimated frequency across the stated screening distributions",
            "This is reported as an estimated frequency, not as a guaranteed probability or forecast.",
        )
        cards = st.columns(5)
        with cards[0]:
            metric_card(
                "Requested cases",
                f"{simulation.requested_runs:,}",
                f"Random seed {simulation.random_seed}",
                "info",
            )
        with cards[1]:
            metric_card(
                "Positive-NPV frequency",
                (
                    f"{simulation.estimated_positive_npv_frequency_percent:.1f}%"
                    if math.isfinite(
                        simulation.estimated_positive_npv_frequency_percent
                    )
                    else "Not available"
                ),
                "Across valid simulated cases",
                "info",
            )
        with cards[2]:
            metric_card(
                "Valid / failed cases",
                f"{simulation.valid_runs:,} / {simulation.failed_runs:,}",
                "Failed runs are retained and disclosed",
                "good" if simulation.failed_runs == 0 else "warning",
            )
        with cards[3]:
            metric_card(
                "Sampling error",
                (
                    f"{simulation.standard_error_percentage_points:.1f} points"
                    if math.isfinite(simulation.standard_error_percentage_points)
                    else "Not available"
                ),
                "Approximate standard error of the frequency",
                "info",
            )
        with cards[4]:
            metric_card(
                "Convergence check",
                simulation.convergence_indicator,
                f"Random seed: {simulation.random_seed}",
                "good"
                if "stable" in simulation.convergence_indicator.lower()
                else "warning",
            )
        if simulation.valid_runs > 0:
            st.plotly_chart(
                uncertainty_histogram(simulation.runs),
                width="stretch",
                config={"displayModeBar": False},
                key="advanced_uncertainty_chart",
            )
            valid = simulation.runs[simulation.runs["npv_pkr"].notna()]
            chart_summary(
                f"Downside / median / upside NPV is "
                f"{format_pkr(simulation.npv_p10_pkr)} / "
                f"{format_pkr(simulation.npv_median_pkr)} / "
                f"{format_pkr(simulation.npv_p90_pkr)}. "
                f"The approximate 95% interval for the positive-NPV frequency is "
                f"{simulation.confidence_interval_low_percent:.1f}% to "
                f"{simulation.confidence_interval_high_percent:.1f}%."
            )
            st.caption(
                f"Payback within the active {config.maximum_payback_years:g}-year "
                f"target: {simulation.payback_within_target_frequency_percent:.1f}% · "
                "Annual post-solar bill P10 / median / P90: "
                f"{format_pkr(simulation.annual_bill_p10_pkr)} / "
                f"{format_pkr(simulation.annual_bill_median_pkr)} / "
                f"{format_pkr(simulation.annual_bill_p90_pkr)}."
            )
            if simulation.leading_drivers:
                st.caption(
                    "Leading sampled NPV drivers: "
                    + ", ".join(
                        driver.replace("_", " ").title()
                        for driver in simulation.leading_drivers
                    )
                    + "."
                )
            st.warning(simulation.warning)
            if "incremental_battery_npv_pkr" in valid and config.battery_required:
                battery_npv = valid["incremental_battery_npv_pkr"]
                st.caption(
                    "Incremental battery NPV — "
                    f"downside {format_pkr(float(battery_npv.quantile(0.10)))}, "
                    f"median {format_pkr(float(battery_npv.median()))}, "
                    f"upside {format_pkr(float(battery_npv.quantile(0.90)))}."
                )
        else:
            st.error(
                "No valid simulated cases were produced. Review the invalid-run reasons below."
            )

        friendly_runs = _friendly_run_table(simulation.runs)
        st.dataframe(
            friendly_runs.head(500),
            hide_index=True,
            width="stretch",
        )
        if len(friendly_runs) > 500:
            st.caption(
                "The on-screen table shows the first 500 cases; the download contains every case."
            )
        download_cols = st.columns(2)
        with download_cols[0]:
            st.download_button(
                "Download all simulated cases",
                friendly_runs.to_csv(index=False).encode("utf-8"),
                "greeninvest_uncertainty_runs.csv",
                "text/csv",
                width="stretch",
            )
        with download_cols[1]:
            st.download_button(
                "Download sampled inputs",
                simulation.assumptions.to_csv(index=False).encode("utf-8"),
                "greeninvest_sampled_inputs.csv",
                "text/csv",
                width="stretch",
            )
        st.caption(
            f"Estimated positive-NPV frequency: "
            f"{simulation.estimated_positive_npv_frequency_percent:.1f}%, "
            f"based on {simulation.valid_runs:,} valid simulated cases "
            f"({simulation.failed_runs:,} failed)."
        )

    with st.expander("Uncertainty distributions and rationale"):
        st.dataframe(
            assumption_table(),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Solar-performance losses share one sampled outlook; tariff level and escalation share one outlook; battery purchase and replacement costs share one cost outlook."
        )
    st.warning(
        "This is a bounded user-plan screening analysis, not comprehensive risk. "
        "It does not simulate actual outage timing, tariff-category migration, "
        "hourly battery dispatch, installer failure, or legal-policy probabilities.",
        icon=":material/warning:",
    )
