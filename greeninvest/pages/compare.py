from __future__ import annotations

import pandas as pd
import streamlit as st

from greeninvest.core.models import CandidateEvaluation, PlanResult
from greeninvest.services.comparison_service import generate_comparison
from greeninvest.services.cost_catalogue_service import CostCatalogue
from greeninvest.services.plan_contract_service import evaluation_for_plan
from greeninvest.ui.charts import comparison_tradeoff_chart
from greeninvest.ui.components import chart_summary, metric_card, section
from greeninvest.ui.formatting import (
    format_energy,
    format_estimated_price,
    format_pkr,
    format_years,
)


def _same_plan(left: PlanResult, right: PlanResult) -> bool:
    return left.identifiers.configuration_hash == right.identifiers.configuration_hash


def _evaluation_for_plan(
    plan: PlanResult,
    evaluations: tuple[CandidateEvaluation, ...],
) -> CandidateEvaluation | None:
    return evaluation_for_plan(plan, evaluations)


def _plan_label(plan: PlanResult) -> str:
    storage = (
        f" + {plan.battery_size_kwh:g} kWh battery"
        if plan.battery_size_kwh > 0
        else " · no battery"
    )
    return f"{plan.system_size_kw:g} kW solar{storage}"


def _consumer_options(bundle) -> list[tuple[str, PlanResult, str]]:
    evaluations = bundle.retained_evaluations
    options: list[tuple[str, PlanResult, str]] = []
    contract = bundle.plan_contract
    quote_mode = contract is not None and contract.display_mode == "quote"
    primary = (
        contract.primary_evaluation.plan
        if contract.primary_evaluation is not None
        else None
        if contract is not None
        else bundle.decision.recommended_plan
    )
    if primary is not None:
        primary_evaluation = _evaluation_for_plan(primary, evaluations)
        provisional = (
            primary_evaluation is not None
            and primary_evaluation.price_confidence == "Low"
        )
        label = (
            "Best estimated configuration among provisionally priced options"
            if provisional
            else "Recommended best-value option"
        )
        explanation = (
            "Best fit after every mandatory check; replace provisional "
            "allowances with an itemised quotation."
            if provisional
            else "Best fit for the active goal after every mandatory check."
        )
        options.append(
            (
                label,
                primary,
                explanation,
            )
        )
    elif contract is not None and contract.closest_non_compliant_plan is not None:
        options.append(
            (
                "Closest non-compliant alternative — not recommended",
                contract.closest_non_compliant_plan,
                "Comparison only; this option fails one or more mandatory requirements.",
            )
        )

    if quote_mode and contract is not None:
        exact_quote = contract.exact_quote_plan
        if exact_quote is not None and not any(
            _same_plan(exact_quote, plan) for _, plan, _ in options
        ):
            options.append(
                (
                    "Your installer quotation",
                    exact_quote,
                    "Exact submitted equipment and price; technical and financial checks do not resize it.",
                )
            )

    compliant = [
        item
        for item in evaluations
        if item.priced and item.all_mandatory_constraints_met
    ]
    if compliant:
        lowest = min(
            compliant,
            key=lambda item: (
                item.plan.upfront_cost_pkr,
                -item.plan.cash_npv_pkr,
            ),
        ).plan
        if not any(_same_plan(lowest, plan) for _, plan, _ in options):
            options.append(
                (
                    "Lowest-cost viable option",
                    lowest,
                    "Lowest upfront cost among plans that pass every mandatory check.",
                )
            )

    export_heavy_size = bundle.sizing.export_heavy_alternative_kw
    if export_heavy_size is not None:
        export_heavy = next(
            (
                item.plan
                for item in evaluations
                if item.priced
                and item.plan.battery_size_kwh <= 0
                and abs(item.plan.system_size_kw - export_heavy_size) < 1e-9
            ),
            None,
        )
        if export_heavy is not None and not any(
            _same_plan(export_heavy, plan) for _, plan, _ in options
        ):
            options.append(
                (
                    "Highest-export alternative",
                    export_heavy,
                    (
                        "Separate upside case under current export assumptions; "
                        "stress-test its reduced-rate and zero-credit results."
                    ),
                )
            )

    backup = bundle.recommendations.backup_compliant_plan
    backup_evaluation = (
        _evaluation_for_plan(backup, evaluations) if backup is not None else None
    )
    if (
        backup is not None
        and backup_evaluation is not None
        and backup_evaluation.all_mandatory_constraints_met
        and not any(_same_plan(backup, plan) for _, plan, _ in options)
    ):
        options.append(
            (
                "Backup-compliant option",
                backup,
                "Lowest-cost evaluated plan passing the complete backup screen.",
            )
        )
    return options[:3]


def render(bundle, city_data: pd.DataFrame, cost_data: CostCatalogue) -> None:
    section(
        "Compare",
        "Three useful choices at most",
        "Internal optimizer roles are translated into consumer options; invalid plans never appear as recommendations.",
    )
    options = _consumer_options(bundle)
    if not options:
        st.error(
            "No viable option meets every mandatory requirement. Return to "
            "My Decision and revise a requirement."
        )
        for message in bundle.recommendations.conflict_messages:
            st.warning(message)
        return

    columns = st.columns(len(options))
    rows: list[dict[str, float | str]] = []
    for column, (label, plan, explanation) in zip(
        columns,
        options,
        strict=True,
    ):
        evaluation = _evaluation_for_plan(plan, bundle.retained_evaluations)
        with column:
            metric_card(
                label,
                _plan_label(plan),
                explanation,
                (
                    "good"
                    if evaluation is not None
                    and evaluation.all_mandatory_constraints_met
                    else "risk"
                ),
            )
            st.caption(
                f"{
                    format_estimated_price(
                        plan.upfront_cost_pkr,
                        evaluation.price_confidence
                        if evaluation is not None
                        else 'Low',
                    )
                } upfront · "
                f"{format_pkr(plan.first_year_bill_after_pkr / 12)}/month grid bill"
            )
        rows.append(
            {
                "Option": label,
                "Configuration": _plan_label(plan),
                "Solar capacity (kW)": plan.system_size_kw,
                "Battery capacity (kWh)": plan.battery_size_kwh,
                "Inverter output (kW)": plan.inverter_rating_kw,
                "Upfront cost": plan.upfront_cost_pkr,
                "Average bill after solar": plan.first_year_bill_after_pkr / 12,
                "Annual grid purchases": plan.first_year_grid_import_kwh,
                "Simple payback": plan.simple_payback_years,
                "Cash NPV": plan.cash_npv_pkr,
                "Backup duration": (
                    evaluation.backup.estimated_backup_hours
                    if evaluation is not None
                    else 0.0
                ),
                "Price evidence": (
                    evaluation.price_source.value
                    if evaluation is not None
                    else "Unavailable"
                ),
                "Price confidence": (
                    evaluation.price_confidence
                    if evaluation is not None
                    else "Unavailable"
                ),
            }
        )

    frame = pd.DataFrame(rows)
    st.plotly_chart(
        comparison_tradeoff_chart(frame),
        width="stretch",
        config={"displayModeBar": False, "responsive": True},
        key="consumer_option_tradeoff_chart",
    )
    chart_summary(
        "Each bar compares upfront cost with discounted long-term value. "
        "Use the table for bill, grid, backup, and price-evidence differences."
    )

    display = frame.copy()
    display["Upfront cost"] = [
        format_estimated_price(value, confidence)
        for value, confidence in zip(
            display["Upfront cost"],
            display["Price confidence"],
            strict=True,
        )
    ]
    display["Average bill after solar"] = display["Average bill after solar"].map(
        lambda value: f"{format_pkr(value)}/month"
    )
    display["Annual grid purchases"] = display["Annual grid purchases"].map(
        format_energy
    )
    display["Simple payback"] = display["Simple payback"].map(format_years)
    display["Cash NPV"] = display["Cash NPV"].map(format_pkr)
    display["Backup duration"] = display["Backup duration"].map(
        lambda value: f"{value:.1f} hours"
    )
    display = display.rename(
        columns={
            "Upfront cost": "Estimated upfront cost (PKR)",
            "Average bill after solar": "Grid bill after solar (PKR/month)",
            "Annual grid purchases": "Grid purchases (kWh/year)",
            "Simple payback": "Simple payback (years)",
            "Cash NPV": "Cash NPV (PKR)",
            "Backup duration": "Estimated backup duration (hours)",
        }
    )
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        column_order=(
            "Option",
            "Configuration",
            "Estimated upfront cost (PKR)",
            "Grid bill after solar (PKR/month)",
            "Grid purchases (kWh/year)",
            "Simple payback (years)",
            "Estimated backup duration (hours)",
            "Cash NPV (PKR)",
            "Price evidence",
            "Price confidence",
        ),
    )

    if bundle.future_strategies:
        valid = [
            strategy
            for strategy in bundle.future_strategies
            if strategy.satisfies_future_power
            or bundle.config.future_load_priority != "Mandatory"
        ]
        best = max(
            valid or bundle.future_strategies,
            key=lambda strategy: strategy.npv_pkr,
        )
        section(
            "Future expansion strategies",
            f"Best screened path: {best.label}",
            "Future demand enters dispatch only in its stated start year; later costs are discounted to present value.",
        )
        future_rows = [
            {
                "Strategy": strategy.label,
                "Start year": strategy.start_year,
                "Solar capacity (kW)": (
                    strategy.plan.system_size_kw if strategy.plan is not None else 0.0
                ),
                "Incremental cost now": format_pkr(
                    strategy.incremental_upfront_cost_pkr
                ),
                "Later expansion (present value)": format_pkr(
                    strategy.discounted_later_expansion_cost_pkr
                ),
                "Value forgone before start": format_pkr(
                    strategy.foregone_value_before_start_pkr
                ),
                "Strategy NPV": format_pkr(strategy.npv_pkr),
                "Future power screen": (
                    "Pass" if strategy.satisfies_future_power else "Does not pass"
                ),
            }
            for strategy in bundle.future_strategies
        ]
        st.dataframe(pd.DataFrame(future_rows), hide_index=True, width="stretch")
        st.caption(best.explanation)

    if bundle.sizing.export_heavy_alternative_kw is not None:
        st.markdown("#### Export-heavy alternative stress test")
        st.caption(
            "This is separate from the primary recommendation because its value "
            "depends materially on exported energy and export pricing."
        )
        stress_test = pd.DataFrame(
            [
                {
                    "Solar capacity (kW)": bundle.sizing.export_heavy_alternative_kw,
                    "Generation / consumption": (
                        bundle.sizing.export_heavy_generation_ratio
                    ),
                    "Export share": bundle.sizing.export_heavy_export_share_percent,
                    "Exported energy (kWh/year)": (
                        bundle.sizing.export_heavy_export_kwh
                    ),
                    "Export credits (PKR/year)": (
                        bundle.sizing.export_heavy_export_credit_pkr
                    ),
                    "NPV - current export rate (PKR)": (
                        bundle.sizing.export_heavy_npv_pkr
                    ),
                    "NPV - half export rate (PKR)": (
                        bundle.sizing.export_heavy_reduced_export_npv_pkr
                    ),
                    "NPV - zero export credit (PKR)": (
                        bundle.sizing.export_heavy_zero_export_npv_pkr
                    ),
                    "Pricing confidence": (
                        bundle.sizing.export_heavy_pricing_confidence
                    ),
                }
            ]
        )
        st.dataframe(
            stress_test,
            hide_index=True,
            width="stretch",
            column_config={
                "Generation / consumption": st.column_config.NumberColumn(
                    format="%.2fx"
                ),
                "Export share": st.column_config.NumberColumn(format="%.1f%%"),
                "Exported energy (kWh/year)": st.column_config.NumberColumn(
                    format="%,.0f"
                ),
                "Export credits (PKR/year)": st.column_config.NumberColumn(
                    format="PKR %,.0f"
                ),
                "NPV - current export rate (PKR)": st.column_config.NumberColumn(
                    format="PKR %,.0f"
                ),
                "NPV - half export rate (PKR)": st.column_config.NumberColumn(
                    format="PKR %,.0f"
                ),
                "NPV - zero export credit (PKR)": st.column_config.NumberColumn(
                    format="PKR %,.0f"
                ),
            },
        )

    with st.expander("How these options were selected"):
        st.markdown(
            """
- The recommended option follows the selected goal after all mandatory checks.
- The lowest-cost option is the cheapest fully compliant priced plan.
- The backup option passes duration, energy, continuous power, surge power,
  discharge power, and approximate recharge checks.
- The same physical plan is shown only once.
"""
        )

    with st.expander("Full comparison evidence"):
        st.caption(
            "Every row is tied to an exact configuration and result hash. "
            "A failed row remains a diagnostic alternative, never a recommendation."
        )
        evidence = generate_comparison(
            bundle.config,
            bundle,
            city_data,
            cost_data,
        )
        st.dataframe(evidence, hide_index=True, width="stretch")
