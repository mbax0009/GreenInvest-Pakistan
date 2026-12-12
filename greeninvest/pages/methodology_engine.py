from __future__ import annotations

import math
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from greeninvest.config.defaults import PROFILE_ASSUMPTIONS
from greeninvest.config.model_version import (
    ASSUMPTION_SET_VERSION,
    COST_ESTIMATION_VERSION,
    MODEL_SCHEMA_VERSION,
    MODEL_VERSION,
    OUTPUT_SCHEMA_VERSION,
    SOLAR_RESOURCE_DATA_VERSION,
)
from greeninvest.config.tariffs import ILLUSTRATIVE_TARIFF, tariff_disclosure
from greeninvest.services.cost_catalogue_service import (
    DEFAULT_STALE_AFTER_DAYS,
    CostCatalogue,
    load_cost_catalogue,
)
from greeninvest.services.data_service import city_details
from greeninvest.services.report_service import (
    concise_report_markdown,
    configuration_json,
    report_json,
    summary_csv,
)
from greeninvest.services.saved_plan_service import plan_result_hash
from greeninvest.ui.charts import loss_chart
from greeninvest.ui.components import chart_summary, metric_card, section
from greeninvest.ui.formatting import format_percent


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return "The local documentation file could not be displayed."


def _render_pricing_editor(cost_data: CostCatalogue) -> None:
    """Edit the active market curves and atomically validate the CSV."""
    source_path = Path(cost_data.metadata.source_path)
    try:
        raw = pd.read_csv(
            source_path,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8-sig",
        )
    except (OSError, pd.errors.ParserError, UnicodeError) as error:
        st.error(f"The editable pricing file could not be opened: {error}")
        return

    editable_types = {"solar_panel", "battery", "single_hybrid", "pv_inverter"}
    active = raw.get("active", "").astype(str).str.strip().str.casefold() == "yes"
    editable = raw.get("editable", "").astype(str).str.strip().str.casefold() == "yes"
    market = raw.get("record_id", "").astype(str).str.startswith("MARKET-")
    equipment = raw.get("equipment_type", "").astype(str).str.strip()
    subset = raw.loc[active & editable & market & equipment.isin(editable_types)].copy()
    if subset.empty:
        st.info("No editable market-price records are active.")
        return

    def display_price(row: pd.Series) -> float:
        field = (
            "cost_per_unit_pkr"
            if row["equipment_type"] == "solar_panel"
            else "total_cost_pkr"
        )
        return float(row[field])

    editor = pd.DataFrame(
        {
            "Record ID": subset["record_id"],
            "Component": subset["equipment_type"].map(
                {
                    "solar_panel": "Solar panels",
                    "battery": "Battery",
                    "single_hybrid": "Hybrid inverter",
                    "pv_inverter": "Grid-tie/PV inverter",
                }
            ),
            "Capacity": subset["size_exact"].where(
                subset["size_exact"].astype(str).str.strip() != "",
                subset["size_min"],
            ),
            "Unit": subset["size_unit"],
            "Price basis": subset["equipment_type"].map(
                {
                    "solar_panel": "PKR per watt",
                    "battery": "Total PKR",
                    "single_hybrid": "Total PKR",
                    "pv_inverter": "Total PKR",
                }
            ),
            "Editable price (PKR)": subset.apply(display_price, axis=1),
        }
    )

    section(
        "Editable market-price curves",
        "31 July 2026 dealer estimates",
        "Change the panel PKR/W rate or battery and inverter anchor prices, save, then recalculate the plan.",
    )
    with st.form("market_price_editor_form", clear_on_submit=False):
        edited = st.data_editor(
            editor,
            hide_index=True,
            width="stretch",
            disabled=("Record ID", "Component", "Capacity", "Unit", "Price basis"),
            column_config={
                "Editable price (PKR)": st.column_config.NumberColumn(
                    min_value=0.0,
                    step=0.25,
                    format="%.2f",
                )
            },
            key=f"market_price_editor_{cost_data.metadata.file_sha256[:12]}",
        )
        submitted = st.form_submit_button(
            "Save market prices",
            type="primary",
            width="stretch",
        )

    if not submitted:
        return

    prices_by_id: dict[str, float] = {}
    for _, row in edited.iterrows():
        try:
            value = float(row["Editable price (PKR)"])
        except (TypeError, ValueError):
            st.error(f"{row['Record ID']}: price must be numeric.")
            return
        if not math.isfinite(value) or value < 0:
            st.error(f"{row['Record ID']}: price must be finite and non-negative.")
            return
        prices_by_id[str(row["Record ID"])] = value

    for record_id, value in prices_by_id.items():
        row_mask = raw["record_id"].astype(str) == record_id
        if not row_mask.any():
            st.error(f"Pricing record {record_id} no longer exists. Reload the page.")
            return
        equipment_type = str(raw.loc[row_mask, "equipment_type"].iloc[0]).strip()
        field = (
            "cost_per_unit_pkr" if equipment_type == "solar_panel" else "total_cost_pkr"
        )
        raw.loc[row_mask, field] = f"{value:.6f}".rstrip("0").rstrip(".")
        original_source = str(raw.loc[row_mask, "source"].iloc[0]).strip()
        if "User-edited" not in original_source:
            raw.loc[row_mask, "source_description"] = (
                "User-edited from the 31 July 2026 dealer-market estimate"
            )
        raw.loc[row_mask, "source"] = "User-edited market estimate"
        raw.loc[row_mask, "effective_date"] = datetime.now(UTC).date().isoformat()

    temporary_path = source_path.with_suffix(source_path.suffix + ".tmp")
    try:
        raw.to_csv(temporary_path, index=False, lineterminator="\n", encoding="utf-8")
        load_cost_catalogue(temporary_path)
        temporary_path.replace(source_path)
    except (OSError, ValueError) as error:
        temporary_path.unlink(missing_ok=True)
        st.error(f"Pricing changes were not saved: {error}")
        return

    st.session_state.result_stale_due_to_pricing = True
    st.session_state.pricing_validation_errors = ()
    st.success("Market prices saved. Recalculate to apply them to the decision.")
    st.rerun()


def render(
    bundle,
    city_data: pd.DataFrame,
    cost_data: CostCatalogue,
    project_root: Path,
) -> None:
    section(
        "07 · Methodology & Data",
        "Trace every important assumption",
        "Versions, formulas, data provenance, limitations, and user-plan downloads are kept together.",
    )
    _render_pricing_editor(cost_data)

    if bundle is None:
        st.info(
            "Market prices can be edited before calculation. Save any changes, "
            "then return to My Decision and calculate a plan to see plan-specific "
            "provenance and reports."
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Data source": "Pricing catalogue",
                        "Version": cost_data.metadata.schema_version,
                        "Active records": cost_data.metadata.active_record_count,
                        "Latest effective date": cost_data.metadata.latest_effective_date,
                    },
                    {
                        "Data source": "City solar reference",
                        "Version": SOLAR_RESOURCE_DATA_VERSION,
                        "Active records": len(city_data),
                        "Latest effective date": "See city data file",
                    },
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        return

    config = bundle.config
    authoritative_primary = (
        (
            bundle.selected_evaluation.plan
            if bundle.selected_evaluation is not None
            else None
        )
        if bundle.plan_contract is not None
        else bundle.selected
    )
    result = authoritative_primary or (
        bundle.plan_contract.closest_non_compliant_plan
        if bundle.plan_contract is not None
        else None
    )
    location = city_details(city_data, config.city)

    if authoritative_primary is None:
        st.error(
            "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS. Technical values below identify the closest comparison only; they are not a recommendation."
        )
        if result is None:
            st.info("No diagnostic candidate is available for technical evidence.")
            return
    if result is None:
        return
    version_cards = st.columns(4)
    with version_cards[0]:
        metric_card(
            "Model version",
            MODEL_VERSION,
            f"Schema {MODEL_SCHEMA_VERSION}",
            "info",
        )
    with version_cards[1]:
        metric_card(
            "Solar-resource data",
            SOLAR_RESOURCE_DATA_VERSION,
            f"{len(city_data):,} city records",
            "warning",
        )
    with version_cards[2]:
        metric_card(
            "Cost data",
            cost_data.metadata.schema_version,
            f"{cost_data.metadata.active_record_count:,} active records",
            "warning",
        )
    with version_cards[3]:
        metric_card(
            "Output schema",
            OUTPUT_SCHEMA_VERSION,
            ASSUMPTION_SET_VERSION,
            "info",
        )

    section(
        "Selected plan provenance",
        f"{config.city}, {config.province}",
        "The resource value below is the exact city record used for this calculation.",
    )
    provenance = pd.DataFrame(
        [
            {
                "Input": "Raw annual PV output",
                "Value used": f"{location['pvout_kwh_per_kw_year']:,.0f} kWh/kW/year",
                "Source label": location["source"],
                "Confidence label": location["confidence"],
                "Method note": location["method_note"],
            },
            {
                "Input": "Delivered annual yield",
                "Value used": f"{result.delivered_yield_kwh_per_kw_year:,.0f} kWh/kW/year",
                "Source label": "Calculated from raw PV output",
                "Confidence label": "Screening",
                "Method note": f"Applies {format_percent(result.total_system_loss_percent)} combined losses.",
            },
            {
                "Input": "Import tariff",
                "Value used": f"PKR {config.import_tariff_pkr_kwh:,.2f}/kWh",
                "Source label": (
                    "User-entered"
                    if config.tariff_manual_override
                    else ILLUSTRATIVE_TARIFF.source_name
                ),
                "Version": config.tariff_version,
                "Confidence label": (
                    "User supplied"
                    if config.tariff_manual_override
                    else "Unverified default"
                ),
                "Method note": ILLUSTRATIVE_TARIFF.tax_treatment,
            },
            {
                "Input": "Export value",
                "Value used": f"PKR {config.export_rate_pkr_kwh:,.2f}/kWh",
                "Source label": (
                    "User-entered"
                    if config.tariff_manual_override
                    else ILLUSTRATIVE_TARIFF.source_name
                ),
                "Version": config.tariff_version,
                "Confidence label": (
                    "User supplied"
                    if config.tariff_manual_override
                    else "Unverified default"
                ),
                "Method note": ILLUSTRATIVE_TARIFF.export_rule,
            },
        ]
    )
    st.dataframe(provenance, hide_index=True, width="stretch")
    st.warning(
        tariff_disclosure(config.tariff_manual_override),
        icon=":material/warning:",
    )
    with st.expander("Technical identifiers and candidate audit"):
        st.code(
            f"configuration_hash={result.identifiers.configuration_hash}\n"
            f"result_hash={plan_result_hash(result)}\n"
            f"run_id={result.identifiers.run_id}\n"
            f"cost_estimation_version={COST_ESTIMATION_VERSION}\n"
            f"catalogue_file_sha256={cost_data.metadata.file_sha256}\n"
            f"active_records_sha256={cost_data.metadata.active_records_sha256}",
            language="text",
        )
        price_evaluation = bundle.selected_evaluation or (
            bundle.plan_contract.closest_non_compliant_evaluation
            if bundle.plan_contract is not None
            else None
        )
        if price_evaluation is not None:
            st.write(
                f"**Primary-plan price source:** "
                f"{price_evaluation.price_source.value}  \n"
                f"**Price confidence:** "
                f"{price_evaluation.price_confidence}  \n"
                f"**Basis:** {price_evaluation.cost_basis}"
            )
            if price_evaluation.price_evidence:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Component": evidence.equipment_type.replace(
                                    "_", " "
                                ).title(),
                                "Requested size": (
                                    f"{evidence.requested_size:g} {evidence.size_unit}"
                                ),
                                "Pricing method": evidence.pricing_method.replace(
                                    "_", " "
                                ).title(),
                                "Price (PKR)": evidence.total_price_pkr,
                                "Confidence": evidence.confidence,
                                "Source": evidence.source,
                                "Effective date": evidence.effective_date,
                                "Record IDs": ", ".join(evidence.record_ids),
                            }
                            for evidence in price_evaluation.price_evidence
                        ]
                    ),
                    hide_index=True,
                    width="stretch",
                )
        active_records = cost_data.active_records
        exact_solar_count = sum(
            record.equipment_type == "solar_system" and record.pricing_mode == "exact"
            for record in active_records
        )
        solar_range_count = sum(
            record.equipment_type == "solar_system" and record.pricing_mode == "range"
            for record in active_records
        )
        battery_count = sum(
            record.equipment_type == "battery" for record in active_records
        )
        inverter_count = sum(
            record.equipment_type in {"pv_inverter", "battery_inverter"}
            for record in active_records
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Catalogue property": "File name",
                        "Value": "default_costs.csv",
                    },
                    {
                        "Catalogue property": "Project-relative path",
                        "Value": "data/default_costs.csv",
                    },
                    {
                        "Catalogue property": "Schema version",
                        "Value": cost_data.metadata.schema_version,
                    },
                    {
                        "Catalogue property": "Catalogue hash",
                        "Value": cost_data.metadata.file_sha256[:12] or "Unavailable",
                    },
                    {
                        "Catalogue property": "Active-record hash",
                        "Value": (
                            cost_data.metadata.active_records_sha256[:12]
                            or "Unavailable"
                        ),
                    },
                    {
                        "Catalogue property": "Latest effective date",
                        "Value": cost_data.metadata.latest_effective_date,
                    },
                    {
                        "Catalogue property": "Active records",
                        "Value": cost_data.metadata.active_record_count,
                    },
                    {
                        "Catalogue property": "Exact solar records",
                        "Value": exact_solar_count,
                    },
                    {
                        "Catalogue property": "Solar range records",
                        "Value": solar_range_count,
                    },
                    {
                        "Catalogue property": "Battery records",
                        "Value": battery_count,
                    },
                    {
                        "Catalogue property": "Inverter records",
                        "Value": inverter_count,
                    },
                    {
                        "Catalogue property": "Stale active records",
                        "Value": cost_data.metadata.stale_record_count,
                    },
                    {
                        "Catalogue property": "Validation status",
                        "Value": (
                            "Last refresh invalid; last valid catalogue retained"
                            if st.session_state.get("pricing_validation_errors")
                            else "Valid"
                        ),
                    },
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        if cost_data.metadata.warnings:
            for warning in cost_data.metadata.warnings:
                st.warning(warning)
        validation_errors = st.session_state.get("pricing_validation_errors", ())
        if validation_errors:
            st.markdown("#### Latest catalogue validation errors")
            for error in validation_errors:
                st.code(error)
        with st.expander("Validated active catalogue records"):
            today = datetime.now(UTC).date()
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Record ID": record.record_id,
                            "Equipment type": record.equipment_type.replace(
                                "_", " "
                            ).title(),
                            "Pricing mode": record.pricing_mode.title(),
                            "Technology": record.technology,
                            "Exact size": record.size_exact,
                            "Minimum size": record.size_min,
                            "Maximum size": record.size_max,
                            "Unit": record.size_unit,
                            "Fixed cost (PKR)": record.fixed_cost_pkr,
                            "Cost per unit (PKR)": record.cost_per_unit_pkr,
                            "Total cost (PKR)": record.total_cost_pkr,
                            "Architecture premium (PKR)": (
                                record.architecture_premium_pkr
                            ),
                            "Included components": ", ".join(
                                record.included_components
                            ),
                            "Effective date": record.effective_date,
                            "Record age (days)": (today - record.effective_date).days,
                            "Past freshness threshold": (
                                (today - record.effective_date).days
                                > DEFAULT_STALE_AFTER_DAYS
                            ),
                            "Source": record.source,
                            "Confidence": record.confidence,
                            "Region": record.region,
                            "Notes": record.notes,
                        }
                        for record in active_records
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        counts = bundle.candidate_counts
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Search stage": "Generated combinations",
                        "Candidate count": counts.naive_combinations,
                    },
                    {
                        "Search stage": "Exact duplicate equipment identities removed",
                        "Candidate count": counts.exact_duplicates_removed,
                    },
                    {
                        "Search stage": "Mathematically dominated inverter ratings",
                        "Candidate count": counts.mathematically_dominated,
                    },
                    {
                        "Search stage": "Unpriced candidates",
                        "Candidate count": counts.unpriced_candidates,
                    },
                    {
                        "Search stage": "Physically impossible candidates",
                        "Candidate count": counts.physically_impossible_candidates,
                    },
                    {
                        "Search stage": "Mandatory-budget impossible candidates",
                        "Candidate count": counts.mandatory_budget_impossible_candidates,
                    },
                    {
                        "Search stage": "Total safely screened before full simulation",
                        "Candidate count": counts.safely_screened_out,
                    },
                    {
                        "Search stage": "Full monthly and lifecycle simulations",
                        "Candidate count": counts.fully_evaluated,
                    },
                    {
                        "Search stage": "Compact summaries retained",
                        "Candidate count": counts.compact_summaries_retained,
                    },
                    {
                        "Search stage": "Complete evaluations retained",
                        "Candidate count": counts.full_evaluations_retained,
                    },
                    {
                        "Search stage": "Fully compliant",
                        "Candidate count": counts.fully_compliant,
                    },
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        st.info(
            "Recommendations assume the selected architecture and do not compare "
            "architecture alternatives. Architecture costs are still itemised and "
            "charged once for the selected design."
        )
        st.markdown("#### Complete recommendation trace")
        trace = pd.DataFrame(
            [asdict(item) for item in bundle.decision_evidence]
        ).rename(
            columns={
                "component": "Decision component",
                "metric_name": "Metric",
                "metric_value": "Observed value",
                "threshold_or_rule": "Threshold or rule",
                "status": "Status",
                "explanation": "Explanation",
                "recommended_action": "Recommended action",
            }
        )
        st.dataframe(
            trace,
            hide_index=True,
            width="stretch",
        )

    formula_col, profile_col = st.columns(2)
    with formula_col:
        st.markdown("#### Calculation sequence")
        st.markdown(
            """
1. Raw PVOUT is reduced by explicit tilt, orientation, shading, soiling, wiring, mismatch, inverter, availability, and clipping losses.
2. A 12-month energy ledger reconciles generation, battery input, load supply, grid purchases, exports, curtailment, and outage shortfall.
3. A 12-month billing ledger prices grid purchases and applies fixed, demand, tax, surcharge, minimum-bill, and export-settlement rules.
4. Solar, battery, and inverter candidates are evaluated jointly against power, energy, recharge, budget, export, bill, payback, and NPV checks.
5. Mandatory failures are excluded before ranking. Selected, financial, backup-compliant, and combined plans remain separate.
6. Lifecycle cashflows apply degradation, operating costs, replacements, residual value, and financing before NPV and payback.
"""
        )
    with profile_col:
        selected_profile = PROFILE_ASSUMPTIONS[config.load_profile]
        st.markdown("#### Usage-profile assumption")
        st.info(selected_profile.explanation, icon=":material/info:")
        st.write(
            f"Electricity data source: **{config.load_data_source}**  \n"
            f"Calculation mode: **{config.calculation_mode}**  \n"
            f"Analysis period: **{config.analysis_years} years**"
        )
        st.write(
            "A monthly screening profile is not an hourly state-of-charge model. "
            "Direct use and battery cycling must be checked against interval data for engineering design."
        )

    st.plotly_chart(
        loss_chart(result),
        config={"displayModeBar": False},
        key="methodology_loss_chart",
    )
    largest_loss = max(
        (
            ("Orientation", config.losses.orientation_percent),
            ("Tilt", config.losses.tilt_percent),
            ("Shading", config.losses.shading_percent),
            ("Soiling", config.losses.soiling_percent),
            ("Wiring", config.losses.wiring_percent),
            ("Inverter", config.losses.inverter_percent),
            ("Mismatch", config.losses.mismatch_percent),
            ("Availability", config.losses.availability_percent),
            ("Clipping", config.losses.clipping_percent),
        ),
        key=lambda item: item[1],
    )
    chart_summary(
        f"The largest individual screening loss is {largest_loss[0].lower()} at "
        f"{largest_loss[1]:.1f}%. Losses combine multiplicatively, producing "
        f"{result.total_system_loss_percent:.1f}% total loss."
    )

    section(
        "Decision rules",
        "Constraint and recommendation contract",
        "The same decision object controls every consumer page.",
    )
    primary_plan = bundle.decision.recommended_plan
    primary_evaluation = (
        bundle.plan_contract.primary_evaluation
        if bundle.plan_contract is not None
        else None
    )
    primary_label = (
        "No primary recommendation"
        if primary_plan is None
        else "Best estimated configuration among provisionally priced options"
        if primary_evaluation is not None
        and primary_evaluation.price_confidence == "Low"
        else "Recommended best-value option"
    )
    decision_table = pd.DataFrame(
        {
            "Plan label": [
                primary_label,
                "Lowest-cost viable option",
                "Backup-compliant option",
            ],
            "Meaning": [
                "Best fit for the selected goal after every mandatory check",
                "Lowest upfront cost among priced plans passing every mandatory check",
                "Least-cost viable plan that also passes backup energy, power, discharge, and recharge checks",
            ],
            "May fail a mandatory requirement?": [
                "No",
                "No",
                "No",
            ],
        }
    )
    st.dataframe(decision_table, hide_index=True, width="stretch")

    if bundle.confidence is not None:
        confidence_table = pd.DataFrame(
            [
                {
                    "Confidence dimension": dimension.name,
                    "Level": dimension.level,
                    "Why": dimension.reason,
                    "How to improve it": dimension.improvement,
                }
                for dimension in (
                    bundle.confidence.load_data,
                    bundle.confidence.solar_resource,
                    bundle.confidence.monthly_solar_profile,
                    bundle.confidence.tariff,
                    bundle.confidence.equipment_cost,
                    bundle.confidence.battery_model,
                    bundle.confidence.backup_model,
                    bundle.confidence.dispatch,
                    bundle.confidence.financial_assumptions,
                    bundle.confidence.overall,
                )
                if dimension is not None
            ]
        )
        st.dataframe(confidence_table, hide_index=True, width="stretch")

    section(
        "Lifecycle and financing",
        "Assumptions included in the selected result",
        "Replacement events are explicit cashflows and financing is reported separately from cash-purchase economics.",
    )
    lifecycle = pd.DataFrame(
        [
            {
                "Assumption": "Panel degradation",
                "Value": f"{config.panel_degradation_percent:.2f}% per year",
                "Treatment": "Reduces generation each year",
            },
            {
                "Assumption": "Inverter replacement",
                "Value": f"Year {config.replacements.inverter_replacement_year}",
                "Treatment": f"PKR {config.replacements.inverter_replacement_cost_pkr:,.0f} before escalation",
            },
            {
                "Assumption": "Battery replacement",
                "Value": f"Year {config.replacements.battery_replacement_year}",
                "Treatment": (
                    "Capacity resets only when equipment + installation + disposal "
                    "cash outflow is positive; total before escalation: PKR "
                    f"{config.replacements.battery_replacement_cost_pkr + config.replacements.battery_replacement_installation_cost_pkr + config.replacements.battery_replacement_disposal_cost_pkr:,.0f}; "
                    f"capacity {config.replacements.battery_replacement_capacity_kwh or config.battery_size_kwh:g} kWh; "
                    f"chemistry {config.replacements.battery_replacement_chemistry or 'same as selected'}"
                ),
            },
            {
                "Assumption": "Battery warranty end",
                "Value": f"Year {config.replacements.battery_warranty_years}",
                "Treatment": "Disclosure only; not treated as automatic replacement",
            },
            {
                "Assumption": "Battery technical life",
                "Value": f"{config.battery_technical_life_years} years",
                "Treatment": "Separate from warranty and selected financial replacement",
            },
            {
                "Assumption": "Major maintenance",
                "Value": f"Year {config.replacements.major_maintenance_year}",
                "Treatment": f"PKR {config.replacements.major_maintenance_cost_pkr:,.0f} before escalation",
            },
            {
                "Assumption": "Discount rate",
                "Value": f"{config.discount_rate_percent:.2f}%",
                "Treatment": "Applied to each year-end net cashflow",
            },
            {
                "Assumption": "Purchase method",
                "Value": config.financing.purchase_mode.value,
                "Treatment": "Financed metrics are separate from cash NPV",
            },
        ]
    )
    st.dataframe(lifecycle, hide_index=True, width="stretch")

    section(
        "Downloads",
        "Export only the selected user's plan",
        "Every export includes a version and configuration identifier.",
    )
    calculation_timestamp = st.session_state.get("calculation_timestamp")
    download_cols = st.columns(4)
    with download_cols[0]:
        st.download_button(
            "Plan configuration (JSON)",
            configuration_json(bundle).encode("utf-8"),
            "greeninvest_plan_configuration.json",
            "application/json",
            width="stretch",
        )
    with download_cols[1]:
        st.download_button(
            "Plan summary (CSV)",
            summary_csv(bundle).encode("utf-8"),
            "greeninvest_plan_summary.csv",
            "text/csv",
            width="stretch",
        )
    with download_cols[2]:
        st.download_button(
            "Decision report (Markdown)",
            concise_report_markdown(bundle, calculation_timestamp).encode("utf-8"),
            "greeninvest_decision_report.md",
            "text/markdown",
            width="stretch",
        )
    with download_cols[3]:
        st.download_button(
            "Evidence report (JSON)",
            report_json(bundle, calculation_timestamp).encode("utf-8"),
            "greeninvest_evidence_report.json",
            "application/json",
            width="stretch",
        )

    reference_cols = st.columns(2)
    with reference_cols[0]:
        st.download_button(
            "City resource data (CSV)",
            city_data.to_csv(index=False).encode("utf-8"),
            "greeninvest_city_resource_data.csv",
            "text/csv",
            width="stretch",
        )
    with reference_cols[1]:
        st.download_button(
            "Reference cost data (CSV)",
            Path(cost_data.metadata.source_path).read_bytes(),
            "greeninvest_reference_cost_data.csv",
            "text/csv",
            width="stretch",
        )

    st.info(
        "Final site suitability, utility approval, protection design, equipment "
        "compatibility, and installation must be confirmed by a qualified "
        "installer and the relevant utility."
    )

    with st.expander("Known limitations", expanded=True):
        st.markdown(_read_text(project_root / "docs" / "known-limitations.md"))
    with st.expander("Migration notes"):
        st.markdown(_read_text(project_root / "docs" / "migration.md"))
        st.caption(
            "Historical engineering records: docs/archive/engineering-history.md"
        )
