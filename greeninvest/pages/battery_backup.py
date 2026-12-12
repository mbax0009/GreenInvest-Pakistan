from __future__ import annotations

import pandas as pd
import streamlit as st

from greeninvest.core.backup import practical_capacity_range
from greeninvest.core.battery_model import (
    calculate_incremental_battery_finance,
    calculate_lcos,
)
from greeninvest.core.models import RequirementMode
from greeninvest.ui.charts import energy_destination_chart
from greeninvest.ui.components import chart_summary, metric_card, section
from greeninvest.ui.formatting import (
    format_estimated_price,
    format_percent,
    format_pkr,
    format_years,
)


def _financial_verdict(incremental, battery_cost: float, confidence: str) -> str:
    ratio = incremental.incremental_npv_pkr / battery_cost if battery_cost > 0 else 0
    if ratio >= 0.50 and confidence != "Low":
        return "Strong positive financial value"
    if ratio >= 0.15 and confidence != "Low":
        return "Moderate positive financial value"
    if ratio > 0:
        return "Marginal positive financial value"
    if ratio >= -0.05:
        return "Financially neutral"
    return "Negative financial value"


def _appliance_builder(bundle) -> None:
    summary = bundle.load_profile_summary
    section(
        "Electricity-use profile",
        "The same calculated load evidence is used everywhere",
        "Edit appliance, future-load, and backup selections on My Decision, then press Calculate.",
    )
    if summary is None:
        st.info("No calculated electricity-use profile is available.")
        return
    columns = st.columns(4)
    columns[0].metric("Profile source", summary.source)
    columns[1].metric(
        "Critical continuous load",
        f"{summary.critical_continuous_load_kw:.2f} kW",
    )
    columns[2].metric(
        "Critical surge load",
        f"{summary.critical_surge_load_kw:.2f} kW",
    )
    columns[3].metric("Current energy", f"{summary.annual_energy_kwh:,.0f} kWh/year")
    st.caption(
        "Connected load and normal simultaneous load are not treated as outage "
        "loads. Only explicitly backup-selected appliances are included."
    )


def _backup_ladder(bundle) -> None:
    alternatives = bundle.backup_ladder
    if not alternatives:
        return
    section(
        "Practical backup ladder",
        "Choose duration and reduce critical load before increasing storage",
        "Every row prices PV and battery inverter duties separately. These are provisional monthly-screening estimates.",
    )
    labels = list(dict.fromkeys(item.load_plan_label for item in alternatives))
    tabs = st.tabs(labels)
    for tab, label in zip(tabs, labels, strict=True):
        rows = [item for item in alternatives if item.load_plan_label == label]
        with tab:
            st.caption(rows[0].appliances_to_remove)
            sizing_table = pd.DataFrame(
                {
                    "Backup (h)": [item.target_hours for item in rows],
                    "Critical load (kW)": [item.critical_load_kw for item in rows],
                    "Nominal battery (kWh)": [
                        item.nominal_battery_required_kwh for item in rows
                    ],
                    "Usable (kWh)": [item.usable_battery_energy_kwh for item in rows],
                    "Inverter cont. / surge (kW)": [
                        (
                            f"{item.battery_inverter_continuous_kw:g} / "
                            f"{item.battery_inverter_surge_kw:g}"
                        )
                        for item in rows
                    ],
                    "Recharge (days)": [
                        (
                            round(item.expected_solar_recharge_days, 1)
                            if item.expected_solar_recharge_days is not None
                            else "Unavailable"
                        )
                        for item in rows
                    ],
                }
            )
            st.markdown("**Sizing and recharge**")
            st.dataframe(sizing_table, hide_index=True, width="stretch")
            cost_table = pd.DataFrame(
                {
                    "Backup (h)": [item.target_hours for item in rows],
                    "Total project estimate": [
                        format_estimated_price(
                            item.estimated_project_cost_pkr,
                            "Low",
                        )
                        for item in rows
                    ],
                    "Added storage estimate": [
                        format_estimated_price(
                            item.additional_cost_over_solar_only_pkr,
                            "Low",
                        )
                        for item in rows
                    ],
                    "Budget fit": [
                        "Within budget" if item.within_budget else "Above budget"
                        for item in rows
                    ],
                    "Confidence": [item.confidence for item in rows],
                }
            )
            st.markdown("**Cost and budget**")
            st.dataframe(cost_table, hide_index=True, width="stretch")
    st.info(
        "Choices: install solar only; keep the selected storage for its calculated "
        "duration; reduce critical load and target six hours; phase battery modules; "
        "or increase the budget for the full target.",
        icon=":material/route:",
    )


def render(bundle) -> None:
    config = bundle.config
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
        section(
            "02 · Battery & Backup",
            "No mandatory-compliant primary plan",
            "Backup alternatives are comparisons only until every mandatory requirement can be met together.",
        )
        st.error("NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS")
        if bundle.recommendations.backup_compliant_plan is not None:
            backup_plan = bundle.recommendations.backup_compliant_plan
            st.info(
                f"Cheapest backup-compliant comparison: {backup_plan.system_size_kw:g} kW solar + {backup_plan.battery_size_kwh:g} kWh battery. It is not the primary recommendation."
            )
        return
    evaluation = bundle.selected_evaluation
    backup = evaluation.backup
    recommendations = bundle.recommendations
    section(
        "02 · Battery & Backup",
        "Financial value, outage performance, and export impact",
        "The three verdicts are separate; the combined status follows mandatory requirements.",
    )
    if selected.battery_size_kwh <= 0:
        st.info(
            "Your selected configuration has no battery. Edit the authoritative "
            "backup selection on My Decision, then press Calculate.",
            icon=":material/battery_0_bar:",
        )
        _appliance_builder(bundle)
        return

    if bundle.solar_only is None or bundle.selected_with_battery is None:
        st.warning(
            "A same-solar solar-only counterfactual is unavailable, so battery "
            "incremental finance and export-impact claims are not shown.",
            icon=":material/info:",
        )
        _appliance_builder(bundle)
        return

    incremental = calculate_incremental_battery_finance(
        bundle.solar_only,
        bundle.selected_with_battery,
    )
    lcos = calculate_lcos(
        bundle.solar_only,
        bundle.selected_with_battery,
    )
    financial_verdict = _financial_verdict(
        incremental,
        selected.battery_cost_pkr,
        bundle.decision.confidence_level,
    )
    backup_pass = (
        backup.battery_energy_sufficient
        and backup.inverter_power_sufficient
        and backup.inverter_surge_sufficient
        and backup.battery_power_sufficient
    )
    export_before = bundle.solar_only.export_share_percent
    export_after = bundle.selected_with_battery.export_share_percent
    export_drop = export_before - export_after

    if config.backup_requirement_mode == RequirementMode.MANDATORY and not backup_pass:
        st.error(
            "Combined status: the selected battery does not meet the mandatory backup requirement.",
            icon=":material/error:",
        )
    elif backup_pass:
        st.success(
            "Combined status: the selected battery passes the static energy and power checks.",
            icon=":material/check_circle:",
        )
    else:
        st.warning(
            "Combined status: backup is not mandatory, but the selected battery misses the stated target.",
            icon=":material/warning:",
        )

    verdict_columns = st.columns(3)
    with verdict_columns[0]:
        metric_card(
            "Financial verdict",
            financial_verdict,
            f"Incremental NPV {format_pkr(incremental.incremental_npv_pkr)}",
            "good" if incremental.incremental_npv_pkr > 0 else "risk",
        )
    with verdict_columns[1]:
        metric_card(
            "Backup verdict",
            "Pass" if backup_pass else "Fail",
            f"{backup.estimated_backup_hours:.1f} h delivered vs {config.backup_hours_required:g} h target",
            "good" if backup_pass else "risk",
        )
    with verdict_columns[2]:
        metric_card(
            "Export-independence verdict",
            f"{export_after:.1f}% export share",
            f"Before {export_before:.1f}% · reduction {export_drop:.1f} percentage points",
            "good" if export_drop > 0 else "info",
        )

    section(
        "Plan roles",
        "Selected, financially preferred, and backup-compliant batteries",
        "A battery can be financially preferred without being backup compliant.",
    )
    role_columns = st.columns(3)
    roles = (
        (
            "Selected battery",
            f"{selected.battery_size_kwh:g} kWh",
            (
                f"{selected.battery_inverter_continuous_kw:g} kW battery inverter; "
                f"{selected.pv_inverter_rating_kw:g} kW PV inverter"
            ),
            "info",
        ),
        (
            "Financially preferred battery",
            (
                f"{recommendations.financial_plan.battery_size_kwh:g} kWh"
                if recommendations.financial_plan is not None
                else "Not found"
            ),
            "Ranked for the chosen financial objective",
            "good",
        ),
        (
            "Backup-compliant battery",
            (
                f"{recommendations.backup_compliant_plan.battery_size_kwh:g} kWh"
                if recommendations.backup_compliant_plan is not None
                else "Not found in evaluated candidates"
            ),
            "Includes recharge, continuous, surge, and discharge checks",
            (
                "good"
                if recommendations.backup_compliant_plan is not None
                else "warning"
            ),
        ),
    )
    for column, role in zip(role_columns, roles, strict=True):
        with column:
            metric_card(*role)

    lower, upper = practical_capacity_range(backup.required_battery_capacity_kwh)
    section(
        "Static backup screening",
        "Energy and power must both pass",
        "The duration estimate assumes the selected usable window and is not expected real-world outage performance.",
    )
    capacity_cards = st.columns(4)
    capacity_entries = (
        (
            "Nominal capacity",
            f"{backup.nominal_capacity_kwh:.1f} kWh",
            "Nameplate battery energy",
            "info",
        ),
        (
            "Everyday usable capacity",
            f"{backup.everyday_usable_capacity_kwh:.1f} kWh",
            "Maximum SOC down to the ordinary reserve floor",
            "info",
        ),
        (
            "Reserved backup capacity",
            f"{backup.reserved_backup_capacity_kwh:.1f} kWh",
            "Held below the ordinary reserve down to minimum SOC",
            "info",
        ),
        (
            "Outage-start available capacity",
            f"{backup.outage_start_available_capacity_kwh:.1f} kWh",
            "Expected outage SOC down to minimum SOC, before conversion loss",
            "warning",
        ),
    )
    for column, entry in zip(capacity_cards, capacity_entries, strict=True):
        with column:
            metric_card(*entry)
    energy_cards = st.columns(4)
    energy_entries = (
        (
            "Target vs static duration",
            f"{config.backup_hours_required:g} h vs {backup.estimated_backup_hours:.1f} h",
            f"Shortfall {backup.backup_shortfall_hours:.1f} h",
            "risk" if not backup.battery_energy_sufficient else "good",
        ),
        (
            "Selected usable capacity",
            f"{backup.selected_usable_battery_kwh:.1f} kWh",
            f"{config.battery_reserve_percent:g}% reserve withheld from ordinary cycling",
            "info",
        ),
        (
            "Minimum nominal capacity",
            f"About {lower:.0f}–{upper:.0f} kWh",
            f"Formula result {backup.required_battery_capacity_kwh:.1f} kWh; shown as a range",
            "warning",
        ),
        (
            "Outage energy shortfall",
            f"{backup.outage_unserved_energy_kwh:.1f} kWh",
            "Not counted as a normal grid purchase",
            "risk" if backup.outage_unserved_energy_kwh > 0 else "good",
        ),
    )
    for column, entry in zip(energy_cards, energy_entries, strict=True):
        with column:
            metric_card(*entry)

    power_cards = st.columns(4)
    power_entries = (
        (
            "Critical continuous load",
            f"{config.critical_load_kw:g} kW",
            f"Minimum inverter {backup.minimum_inverter_kw:.1f} kW",
            "info",
        ),
        (
            "Critical surge load",
            f"{config.critical_surge_load_kw:g} kW",
            f"Minimum surge output {backup.minimum_inverter_surge_kw:.1f} kW",
            "info",
        ),
        (
            "Selected inverter",
            (
                f"{selected.battery_inverter_continuous_kw:g} / "
                f"{selected.battery_inverter_surge_kw:g} kW"
            ),
            (
                "Battery continuous / surge; "
                f"PV inverter {selected.pv_inverter_rating_kw:g} kW"
            ),
            (
                "good"
                if backup.inverter_power_sufficient and backup.inverter_surge_sufficient
                else "risk"
            ),
        ),
        (
            "Battery discharge power",
            f"{config.battery_max_discharge_kw:g} kW",
            "Pass" if backup.battery_power_sufficient else "Fail",
            "good" if backup.battery_power_sufficient else "risk",
        ),
    )
    for column, entry in zip(power_cards, power_entries, strict=True):
        with column:
            metric_card(*entry)

    st.caption(
        f"Architecture: {selected.system_architecture.value}. "
        f"Additional architecture allowance in cashflow: "
        f"{format_pkr(selected.architecture_cost_pkr)}."
    )
    _backup_ladder(bundle)

    cases = [
        case
        for case in (
            backup.full_charge_case,
            backup.expected_soc_case,
            backup.reserved_case,
            backup.degraded_case,
        )
        if case is not None
    ]
    case_table = pd.DataFrame(
        {
            "Screening case": [case.label for case in cases],
            "Starting charge (%)": [
                round(case.starting_soc_percent, 1) for case in cases
            ],
            "Delivered energy (kWh)": [
                round(case.available_delivered_energy_kwh, 1) for case in cases
            ],
            "Estimated duration (hours)": [
                round(case.estimated_hours, 1) for case in cases
            ],
            "Shortfall (hours)": [round(case.shortfall_hours, 1) for case in cases],
        }
    )
    st.dataframe(case_table, hide_index=True, width="stretch")

    section(
        "Recharge adequacy",
        "Can weak-season surplus refill the outage energy?",
        "Battery kWh sets duration, inverter kW sets supported power, and solar kW supports daytime production and recharge.",
    )
    recharge_columns = st.columns(3)
    with recharge_columns[0]:
        metric_card(
            "Recharge time",
            (
                f"{backup.estimated_solar_recharge_hours:.1f} sun-hours"
                if backup.estimated_solar_recharge_hours is not None
                else "Not available"
            ),
            "Limited by solar surplus and battery charge power",
            "info",
        )
    with recharge_columns[1]:
        metric_card(
            "Weak-month recharge",
            (
                f"{backup.estimated_recharge_days:.1f} days"
                if backup.estimated_recharge_days is not None
                else "Not available"
            ),
            f"Target limit {config.maximum_recharge_days:g} days",
            "good" if backup.approximate_daily_recharge_met else "risk",
        )
    with recharge_columns[2]:
        metric_card(
            "Repeat-outage capability",
            (
                "Screening pass"
                if backup.approximate_daily_recharge_met
                else "Screening shortfall"
            ),
            backup.consecutive_outage_capability,
            "good" if backup.approximate_daily_recharge_met else "warning",
        )

    section(
        "Battery lifecycle value",
        "Incremental finance and replacement assumptions",
        "The acquisition-cost ratio below is not labelled LCOS.",
    )
    lifecycle = st.columns(4)
    lifecycle_entries = (
        (
            "Incremental IRR",
            (
                format_percent(incremental.incremental_irr_percent)
                if incremental.incremental_irr_percent is not None
                else "Not available"
            ),
            "Battery plan compared with the same solar plan",
        ),
        (
            "Incremental payback",
            format_years(incremental.simple_incremental_payback_years),
            f"Discounted {format_years(incremental.discounted_incremental_payback_years)}",
        ),
        (
            "Break-even purchase price",
            format_pkr(incremental.break_even_purchase_price_pkr),
            "Includes modelled lifecycle cashflows",
        ),
        (
            "Simple acquisition cost",
            f"PKR {incremental.purchase_cost_per_shifted_kwh_pkr:,.1f}/shifted kWh",
            "Initial battery cost / lifetime shifted delivery; not LCOS",
        ),
    )
    for column, lifecycle_entry in zip(
        lifecycle,
        lifecycle_entries,
        strict=True,
    ):
        with column:
            metric_card(
                lifecycle_entry[0],
                lifecycle_entry[1],
                lifecycle_entry[2],
                "info",
            )
    lifecycle_extra = st.columns(3)
    with lifecycle_extra[0]:
        metric_card(
            "Incremental NPV materiality",
            f"{incremental.incremental_npv_ratio * 100:.1f}% of battery cost",
            "Incremental battery NPV / incremental initial battery cost",
            "info",
        )
    with lifecycle_extra[1]:
        metric_card(
            "Equivalent full cycles",
            f"{incremental.equivalent_full_cycles_first_year:,.0f} in year one",
            "Actual modelled battery delivery / nominal battery capacity",
            "info",
        )
    with lifecycle_extra[2]:
        metric_card(
            "Transparent LCOS",
            f"PKR {lcos.lcos_pkr_per_delivered_kwh:,.1f}/delivered kWh",
            "Discounted lifecycle storage cost / discounted battery delivery",
            "info",
        )
    with st.expander("LCOS definition and components"):
        st.write(lcos.definition)
        st.dataframe(
            pd.DataFrame(
                {
                    "LCOS component": [
                        "Initial storage cost",
                        "Storage replacements",
                        "Incremental maintenance",
                        "Financing cost",
                        "Charging opportunity cost",
                        "Less residual value",
                        "Discounted delivered energy",
                    ],
                    "Value": [
                        format_pkr(lcos.initial_storage_cost_pkr),
                        format_pkr(lcos.replacement_cost_pkr),
                        format_pkr(lcos.maintenance_cost_pkr),
                        format_pkr(lcos.financing_cost_pkr),
                        format_pkr(lcos.charging_opportunity_cost_pkr),
                        format_pkr(-lcos.residual_value_pkr),
                        f"{lcos.discounted_delivered_energy_kwh:,.0f} kWh",
                    ],
                }
            ),
            hide_index=True,
            width="stretch",
        )
    st.caption(
        f"Warranty ends in year {config.replacements.battery_warranty_years}; "
        f"technical-life assumption is {config.battery_technical_life_years} years; "
        f"selected financial replacement year is {config.replacements.battery_replacement_year}. "
        "Warranty expiry is not treated as automatic failure."
    )

    st.plotly_chart(
        energy_destination_chart(bundle.selected_with_battery),
        width="stretch",
        config={"displayModeBar": False},
        key="battery_energy_destination_chart",
    )
    chart_summary(
        f"The battery changes export share from {export_before:.1f}% to {export_after:.1f}%. "
        f"The selected reserve policy leaves {backup.selected_usable_battery_kwh:.1f} kWh in the ordinary shifting window."
    )
    _appliance_builder(bundle)
