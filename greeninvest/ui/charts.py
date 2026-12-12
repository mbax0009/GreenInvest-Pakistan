from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from greeninvest.core.models import PlanResult

GREEN = "#147A57"
TEAL = "#317C86"
AMBER = "#D99A2B"
RED = "#B64B43"
INK = "#13231C"
GRID = "#E3EAE4"


def _finish(fig: go.Figure, height: int = 410) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=24, r=20, t=62, b=36),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FBFCF9",
        font=dict(
            color=INK,
            family="Aptos, Inter, Segoe UI, Arial, sans-serif",
            size=13,
        ),
        title_font=dict(
            size=18, color=INK, family="Aptos, Inter, Segoe UI, Arial, sans-serif"
        ),
        legend_title_text="",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor="#FFFFFF",
            bordercolor="#D8E1DA",
            font_color=INK,
            font_family="Aptos, Inter, Segoe UI, Arial, sans-serif",
        ),
    )
    fig.update_xaxes(
        gridcolor=GRID,
        linecolor="#CBD7CD",
        zerolinecolor=GRID,
        tickfont=dict(color="#64746C"),
    )
    fig.update_yaxes(
        gridcolor=GRID,
        linecolor="#CBD7CD",
        zerolinecolor=GRID,
        tickfont=dict(color="#64746C"),
    )
    return fig


def consumption_profile_chart(result: PlanResult) -> go.Figure:
    frame = pd.DataFrame(
        {
            "Month": [row.month[:3] for row in result.monthly_energy],
            "Consumption": [row.consumption_kwh for row in result.monthly_energy],
            "Solar generation": [row.generation_kwh for row in result.monthly_energy],
        }
    )
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=frame["Month"],
            y=frame["Consumption"],
            mode="lines+markers",
            name="Electricity use",
            line=dict(color=TEAL, width=3),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=frame["Month"],
            y=frame["Solar generation"],
            mode="lines+markers",
            name="Delivered solar estimate",
            line=dict(color=GREEN, width=3),
        )
    )
    fig.update_layout(title="Seasonal electricity use and solar estimate")
    fig.update_yaxes(title="Energy (kWh)")
    return _finish(fig)


def selected_plan_energy_chart(result: PlanResult) -> go.Figure:
    months = [row.month[:3] for row in result.monthly_energy]
    fig = go.Figure()
    series = (
        (
            "Electricity demand",
            [row.load_kwh for row in result.monthly_energy],
            INK,
        ),
        (
            "Delivered solar",
            [row.generation_kwh for row in result.monthly_energy],
            GREEN,
        ),
        (
            "Grid purchases",
            [row.grid_import_kwh for row in result.monthly_energy],
            AMBER,
        ),
    )
    for name, values, colour in series:
        fig.add_trace(
            go.Scatter(
                x=months,
                y=values,
                mode="lines+markers",
                name=name,
                line=dict(color=colour, width=3),
            )
        )
    fig.update_layout(title="Your selected plan: monthly energy")
    fig.update_yaxes(title="Energy (kWh)")
    return _finish(fig)


def monthly_bill_chart(result: PlanResult) -> go.Figure:
    if result.billing is None:
        return _finish(go.Figure())
    months = [row.month[:3] for row in result.billing.monthly]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=months,
            y=[row.bill_before_solar_pkr for row in result.billing.monthly],
            mode="lines+markers",
            name="Bill before solar",
            line=dict(color=RED, width=3),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=months,
            y=[row.bill_after_solar_pkr for row in result.billing.monthly],
            mode="lines+markers",
            name="Bill after solar",
            line=dict(color=GREEN, width=3),
        )
    )
    fig.update_layout(title="Monthly utility bill before and after solar")
    fig.update_yaxes(title="Estimated bill (PKR)")
    return _finish(fig)


def monthly_grid_export_chart(result: PlanResult) -> go.Figure:
    months = [row.month[:3] for row in result.monthly_energy]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=months,
            y=[row.grid_import_kwh for row in result.monthly_energy],
            name="Grid purchases",
            marker_color=AMBER,
        )
    )
    fig.add_trace(
        go.Bar(
            x=months,
            y=[row.export_kwh for row in result.monthly_energy],
            name="Solar exported",
            marker_color=TEAL,
        )
    )
    fig.update_layout(
        title="Monthly grid purchases and solar exports",
        barmode="group",
    )
    fig.update_yaxes(title="Energy (kWh)")
    return _finish(fig)


def energy_destination_chart(result: PlanResult) -> go.Figure:
    labels = ["Used directly", "Battery-shifted", "Exported", "Battery losses"]
    values = [
        result.first_year_direct_self_use_kwh,
        result.first_year_battery_to_load_kwh,
        result.first_year_export_kwh,
        result.first_year_battery_losses_kwh,
    ]
    fig = go.Figure(
        go.Bar(
            y=labels,
            x=values,
            orientation="h",
            marker_color=[GREEN, TEAL, AMBER, RED],
            text=[f"{value:,.0f} kWh" for value in values],
            textposition="outside",
        )
    )
    fig.update_layout(title="Where first-year solar energy goes")
    fig.update_xaxes(title="Energy (kWh)")
    fig.update_yaxes(autorange="reversed")
    return _finish(fig)


def cashflow_chart(result: PlanResult) -> go.Figure:
    years = [0] + [row.year for row in result.annual_cashflows]
    cumulative_nominal = [-result.upfront_cost_pkr]
    cumulative_discounted = [-result.upfront_cost_pkr]
    nominal = -result.upfront_cost_pkr
    discounted = -result.upfront_cost_pkr
    for row in result.annual_cashflows:
        nominal += row.net_benefit_pkr
        discounted += row.discounted_net_benefit_pkr
        cumulative_nominal.append(nominal)
        cumulative_discounted.append(discounted)
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=years,
            y=cumulative_nominal,
            mode="lines+markers",
            name="Nominal cumulative cashflow",
            line=dict(color=GREEN, width=3),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=years,
            y=cumulative_discounted,
            mode="lines+markers",
            name="Discounted cumulative cashflow",
            line=dict(color=TEAL, width=3, dash="dash"),
        )
    )
    fig.add_hline(y=0, line_color=INK, line_width=1)
    fig.update_layout(title="Nominal and discounted cumulative cashflow")
    fig.update_xaxes(title="Year", dtick=1)
    fig.update_yaxes(title="Cumulative value (PKR)")
    return _finish(fig)


def annual_value_chart(result: PlanResult) -> go.Figure:
    frame = pd.DataFrame(
        {
            "Year": [row.year for row in result.annual_cashflows],
            "On-site savings": [
                row.self_consumption_savings_pkr for row in result.annual_cashflows
            ],
            "Export credit": [row.export_credit_pkr for row in result.annual_cashflows],
            "Maintenance and replacements": [
                -(row.maintenance_pkr + row.replacement_pkr)
                for row in result.annual_cashflows
            ],
        }
    )
    fig = go.Figure()
    fig.add_bar(
        x=frame["Year"],
        y=frame["On-site savings"],
        name="On-site savings",
        marker_color=GREEN,
    )
    fig.add_bar(
        x=frame["Year"],
        y=frame["Export credit"],
        name="Export credit",
        marker_color=TEAL,
    )
    fig.add_bar(
        x=frame["Year"],
        y=frame["Maintenance and replacements"],
        name="Maintenance and replacements",
        marker_color=RED,
    )
    fig.update_layout(title="Annual value and lifecycle costs", barmode="relative")
    fig.update_xaxes(title="Year", dtick=1)
    fig.update_yaxes(title="Annual value (PKR)")
    return _finish(fig)


def loss_chart(result: PlanResult) -> go.Figure:
    losses = result.configuration.losses
    frame = pd.DataFrame(
        {
            "Loss": [
                "Tilt",
                "Orientation",
                "Shading",
                "Soiling",
                "Wiring",
                "Inverter",
                "Mismatch",
                "Availability",
                "Clipping",
            ],
            "Percent": [
                losses.tilt_percent,
                losses.orientation_percent,
                losses.shading_percent,
                losses.soiling_percent,
                losses.wiring_percent,
                losses.inverter_percent,
                losses.mismatch_percent,
                losses.availability_percent,
                losses.clipping_percent,
            ],
        }
    )
    fig = px.bar(
        frame,
        x="Percent",
        y="Loss",
        orientation="h",
        color_discrete_sequence=[AMBER],
        title="Screening system-loss assumptions",
    )
    fig.update_xaxes(title="Loss assumption (%)")
    fig.update_yaxes(autorange="reversed")
    return _finish(fig)


def comparison_tradeoff_chart(frame: pd.DataFrame) -> go.Figure:
    chart = frame.copy()
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=chart["Option"],
            y=chart["Upfront cost"],
            name="Upfront cost",
            marker_color=AMBER,
            text=[f"PKR {value / 1_000_000:.1f}m" for value in chart["Upfront cost"]],
            textposition="outside",
        )
    )
    fig.add_trace(
        go.Bar(
            x=chart["Option"],
            y=chart["Cash NPV"],
            name="Cash NPV",
            marker_color=GREEN,
            text=[f"PKR {value / 1_000_000:.1f}m" for value in chart["Cash NPV"]],
            textposition="outside",
        )
    )
    fig.update_layout(
        title="Cost and long-term value by named option",
        barmode="group",
        hovermode="x unified",
    )
    fig.update_xaxes(title="", tickangle=-18)
    fig.update_yaxes(title="PKR")
    return _finish(fig, 470)


def uncertainty_histogram(frame: pd.DataFrame) -> go.Figure:
    valid = frame[frame["npv_pkr"].notna()]
    fig = px.histogram(
        valid,
        x="npv_pkr",
        nbins=30,
        color_discrete_sequence=[GREEN],
        title="Distribution of simulated cash NPV",
    )
    fig.add_vline(x=0, line_color=RED, line_dash="dash")
    fig.update_xaxes(title="Cash NPV (PKR)")
    fig.update_yaxes(title="Simulated cases")
    return _finish(fig)


def sensitivity_chart(frame: pd.DataFrame) -> go.Figure:
    ordered = frame.sort_values("NPV swing")
    fig = px.bar(
        ordered,
        x="NPV swing",
        y="Driver",
        orientation="h",
        color_discrete_sequence=[TEAL],
        title="Which assumptions move NPV most?",
    )
    fig.update_xaxes(title="NPV range between tested cases (PKR)")
    return _finish(fig)
