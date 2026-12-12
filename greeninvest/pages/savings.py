from __future__ import annotations

import pandas as pd
import streamlit as st

from greeninvest.core.models import PurchaseMode
from greeninvest.ui.charts import (
    annual_value_chart,
    cashflow_chart,
    monthly_bill_chart,
    monthly_grid_export_chart,
)
from greeninvest.ui.components import chart_summary, metric_card, section
from greeninvest.ui.formatting import format_pkr, format_years


def render(bundle) -> None:
    result = (
        (
            bundle.selected_evaluation.plan
            if bundle.selected_evaluation is not None
            else None
        )
        if bundle.plan_contract is not None
        else bundle.selected
    )
    if result is None:
        st.error(
            "No mandatory-compliant primary plan exists, so savings are not presented as a recommended-plan forecast. Review the labelled alternatives in Compare & Details."
        )
        return
    billing = result.billing
    section(
        "03 · Savings",
        "Utility bill and investment cashflow, reconciled separately",
        "The remaining grid bill stays visible. Maintenance is never inserted into the utility bill.",
    )
    if billing is None:
        st.error("No billing ledger is available for this plan.")
        return

    section(
        "Year-one bill",
        "Before solar, after solar, and every component between",
        f"Tariff: {billing.tariff_version} · settlement: {billing.settlement_rule}.",
    )
    bill_cards = st.columns(4)
    cards = (
        (
            "Bill before solar",
            format_pkr(billing.bill_before_solar_pkr),
            "Baseline energy plus fixed, demand, tax, and surcharge components",
            "info",
        ),
        (
            "Avoided grid purchases",
            format_pkr(billing.avoided_grid_purchase_pkr),
            "Import energy charges avoided by on-site supply",
            "good",
        ),
        (
            "Allowable export credit",
            format_pkr(billing.export_credit_pkr),
            "Limited by the configured settlement rule",
            "good",
        ),
        (
            "Bill after solar",
            format_pkr(billing.bill_after_solar_pkr),
            f"Includes {result.first_year_grid_import_kwh:,.0f} kWh of grid purchases",
            "warning",
        ),
    )
    for column, card in zip(bill_cards, cards, strict=True):
        with column:
            metric_card(*card)

    non_energy_after = (
        billing.fixed_charges_after_pkr
        + billing.demand_charges_after_pkr
        + billing.taxes_after_pkr
        + billing.surcharges_after_pkr
    )
    reconciliation = pd.DataFrame(
        {
            "Bill reconciliation item": [
                "Baseline bill before solar",
                "Less avoided grid energy charges",
                "Remaining grid-import energy charge",
                "Fixed, demand, tax, and surcharge charges after solar",
                "Less allowable export credit",
                "Estimated bill after solar",
            ],
            "PKR": [
                billing.bill_before_solar_pkr,
                -billing.avoided_grid_purchase_pkr,
                billing.grid_import_cost_pkr,
                non_energy_after,
                -billing.export_credit_pkr,
                billing.bill_after_solar_pkr,
            ],
        }
    )
    reconciliation["Amount"] = reconciliation["PKR"].map(format_pkr)
    st.dataframe(
        reconciliation[["Bill reconciliation item", "Amount"]],
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "The baseline-minus-avoided line explains the energy-charge movement. "
        "The explicit component lines then reconstruct the post-solar bill; a configured minimum-bill floor may add a residual."
    )

    section(
        "Year-one investment value",
        "Bill reduction is not the same as net energy benefit",
        "Operating and lifecycle costs sit outside the utility bill.",
    )
    first = result.annual_cashflows[0]
    investment_cards = st.columns(4)
    investment = (
        (
            "Gross bill reduction",
            format_pkr(billing.gross_bill_reduction_pkr),
            "Bill before minus bill after",
            "good",
        ),
        (
            "Operating costs",
            format_pkr(
                first.maintenance_pkr
                + first.insurance_pkr
                + first.other_operating_cost_pkr
            ),
            "Maintenance, insurance, and other operating costs",
            "warning",
        ),
        (
            "First-year net energy benefit",
            format_pkr(result.first_year_net_energy_benefit_pkr),
            "Gross bill reduction less year-one operating and replacement costs",
            "good" if result.first_year_net_energy_benefit_pkr >= 0 else "risk",
        ),
        (
            "Cash NPV",
            format_pkr(result.cash_npv_pkr),
            f"{bundle.config.analysis_years}-year value at {bundle.config.discount_rate_percent:g}% discount rate",
            "good" if result.cash_npv_pkr >= 0 else "risk",
        ),
    )
    for column, card in zip(investment_cards, investment, strict=True):
        with column:
            metric_card(*card)

    st.plotly_chart(
        monthly_bill_chart(result),
        width="stretch",
        config={"displayModeBar": False},
        key="savings_monthly_bill_chart",
    )
    chart_summary(
        f"The annual bill falls from {format_pkr(billing.bill_before_solar_pkr)} "
        f"to {format_pkr(billing.bill_after_solar_pkr)} under the configured tariff."
    )
    st.plotly_chart(
        monthly_grid_export_chart(result),
        width="stretch",
        config={"displayModeBar": False},
        key="savings_grid_export_chart",
    )
    chart_summary(
        f"Grid purchases remain {result.first_year_grid_import_kwh:,.0f} kWh/year. "
        f"Solar exports are {result.first_year_export_kwh:,.0f} kWh/year."
    )

    section(
        "Monthly bill ledger",
        "Every month reconciles to the annual total",
        "Export credit cannot offset prohibited bill components under the selected settlement rule.",
    )
    monthly = pd.DataFrame(
        {
            "Month": [row.month for row in billing.monthly],
            "Grid purchases (kWh)": [row.grid_import_kwh for row in billing.monthly],
            "Grid-import charge": [
                format_pkr(row.grid_import_energy_charge_pkr) for row in billing.monthly
            ],
            "Credit generated": [
                format_pkr(row.generated_export_credit_pkr) for row in billing.monthly
            ],
            "Credit available from bank": [
                format_pkr(row.available_carried_credit_pkr) for row in billing.monthly
            ],
            "Credit applied": [
                format_pkr(row.applied_export_credit_pkr) for row in billing.monthly
            ],
            "Credit expired": [
                format_pkr(row.expired_export_credit_pkr) for row in billing.monthly
            ],
            "Credit curtailed": [
                format_pkr(row.curtailed_export_credit_pkr) for row in billing.monthly
            ],
            "Remaining credit bank": [
                format_pkr(row.remaining_credit_bank_pkr) for row in billing.monthly
            ],
            "Minimum-bill adjustment": [
                format_pkr(row.minimum_bill_adjustment_pkr) for row in billing.monthly
            ],
            "Bill before solar": [
                format_pkr(row.bill_before_solar_pkr) for row in billing.monthly
            ],
            "Bill after solar": [
                format_pkr(row.bill_after_solar_pkr) for row in billing.monthly
            ],
            "Gross bill reduction": [
                format_pkr(row.gross_bill_reduction_pkr) for row in billing.monthly
            ],
        }
    )
    st.dataframe(monthly, hide_index=True, width="stretch")

    section(
        "Lifecycle cashflow",
        "Nominal, discounted, and replacement-aware",
        "Replacement events affect NPV and payback in their configured years.",
    )
    st.plotly_chart(
        cashflow_chart(result),
        width="stretch",
        config={"displayModeBar": False},
        key="savings_cashflow_chart",
    )
    chart_summary(
        f"Simple payback is {format_years(result.simple_payback_years)}; "
        f"discounted payback is {format_years(result.discounted_payback_years)}."
    )
    st.plotly_chart(
        annual_value_chart(result),
        width="stretch",
        config={"displayModeBar": False},
        key="savings_annual_value_chart",
    )
    replacement_years = [
        row.year for row in result.annual_cashflows if row.replacement_pkr > 0
    ]
    chart_summary(
        "Replacement events occur in "
        + (
            ", ".join(f"year {year}" for year in replacement_years)
            if replacement_years
            else "no selected analysis year"
        )
        + "."
    )
    annual = pd.DataFrame(
        {
            "Year": [row.year for row in result.annual_cashflows],
            "Bill before solar": [
                format_pkr(row.bill_before_solar_pkr) for row in result.annual_cashflows
            ],
            "Bill after solar": [
                format_pkr(row.bill_after_solar_pkr) for row in result.annual_cashflows
            ],
            "Maintenance": [
                format_pkr(row.maintenance_pkr) for row in result.annual_cashflows
            ],
            "Replacements": [
                format_pkr(row.replacement_pkr) for row in result.annual_cashflows
            ],
            "Residual value": [
                format_pkr(row.residual_value_pkr) for row in result.annual_cashflows
            ],
            "Investment cashflow": [
                format_pkr(row.investment_cashflow_pkr)
                for row in result.annual_cashflows
            ],
            "Discounted cashflow": [
                format_pkr(row.discounted_net_benefit_pkr)
                for row in result.annual_cashflows
            ],
        }
    )
    st.dataframe(annual, hide_index=True, width="stretch")

    if bundle.config.financing.purchase_mode == PurchaseMode.FINANCING:
        section(
            "Financing",
            "Debt payments remain separate from utility bills",
            "The monthly instalment and financed NPV use the selected financing inputs.",
        )
        finance_columns = st.columns(4)
        finance_entries = (
            (
                "Amount financed",
                format_pkr(result.financing.amount_financed_pkr),
                "Project cost less down payment",
            ),
            (
                "Monthly instalment",
                format_pkr(result.financing.monthly_instalment_pkr),
                "After the configured grace period",
            ),
            (
                "Total financing cost",
                format_pkr(result.financing.total_financing_cost_pkr),
                "Payments and fees above cash price",
            ),
            (
                "Financed NPV",
                format_pkr(result.financing.financed_npv_pkr),
                "Debt payments discounted at the project discount rate",
            ),
            (
                "Immediate down payment",
                format_pkr(result.financing.immediate_down_payment_pkr),
                "Paid at purchase",
            ),
            (
                "Processing fee",
                format_pkr(result.financing.processing_fee_pkr),
                "Paid upfront",
            ),
            (
                "Grace-period interest",
                format_pkr(result.financing.grace_period_interest_pkr),
                "Interest accumulated before instalments",
            ),
            (
                "Balloon payment",
                format_pkr(result.financing.balloon_payment_pkr),
                "Due at the configured loan end",
            ),
            (
                "First-year cash outflow",
                format_pkr(result.financing.first_year_total_cash_outflow_pkr),
                "Down payment, fee and scheduled year-one debt payments",
            ),
            (
                "Ongoing annual outflow",
                format_pkr(result.financing.ongoing_annual_outflow_pkr),
                "Up to twelve instalments per full payment year",
            ),
        )
        for index, entry in enumerate(finance_entries):
            with finance_columns[index % len(finance_columns)]:
                metric_card(*entry, "info")
