from __future__ import annotations

import streamlit as st

from greeninvest.ui.components import metric_card, section


def render(bundle) -> None:
    section(
        "04 · Risks",
        "Every risk includes a practical response",
        "Status is written in text and is never communicated by colour alone.",
    )
    for start in range(0, len(bundle.risks), 2):
        row = bundle.risks[start : start + 2]
        columns = st.columns(len(row))
        for column, risk in zip(columns, row, strict=False):
            with column:
                status_style = (
                    "good"
                    if risk.status
                    in {
                        "Within limit",
                        "Positive NPV",
                        "User supplied",
                        "Pass",
                    }
                    else "info"
                    if risk.status in {"Not requested", "Not applicable"}
                    else "warning"
                )
                metric_card(
                    risk.category,
                    risk.status,
                    risk.metric,
                    status_style,
                )
                st.markdown(f"**What is wrong:** {risk.issue}")
                st.markdown(f"**Why it matters:** {risk.why_it_matters}")
                st.markdown(
                    f"**Affected result:** {risk.affected_result or risk.metric}"
                )
                st.markdown(f"**Suggested response:** {risk.response}")
                if risk.approximate_impact:
                    st.markdown(f"**Recalculated impact:** {risk.approximate_impact}")

    section(
        "Input checks",
        "Structured validation messages",
        "Warnings do not stop calculation; errors do.",
    )
    for message in bundle.validation:
        text = f"{message.message} **Response:** {message.response}"
        if message.level == "error":
            st.error(text, icon=":material/error:")
        elif message.level == "warning":
            st.warning(text, icon=":material/warning:")
        else:
            st.info(text, icon=":material/info:")

    st.warning(
        "Known limitation: the current screening model is monthly. It screens appliance surge "
        "and inverter ratings, but it does not simulate hourly state of charge or actual outage timing.",
        icon=":material/warning:",
    )
