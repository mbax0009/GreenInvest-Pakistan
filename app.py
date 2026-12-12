"""Optional Streamlit compatibility interface.

GreenInvest v4 production deployments use ``greeninvest.api.main:app`` and the
static Next.js export under ``frontend/``. This module remains available only
for regression coverage and teams that still need the historical workspaces.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import streamlit as st

from greeninvest.ui.experience import (
    QUOTE_JOURNEY,
    RECOMMEND_JOURNEY,
    apply_experience_style,
    go_home,
    render_home,
    render_journey_context,
)

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
PAGES = (
    "My Decision",
    "Battery & Backup",
    "Compare & Details",
    "Methodology & Data",
)

st.set_page_config(
    page_title="GreenInvest Pakistan",
    page_icon="☀️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def _load_city_reference_data(path: str, file_sha256: str):
    """Share immutable city evidence across sessions without dataframe copies."""

    del file_sha256
    from greeninvest.services.data_service import load_city_data

    return load_city_data(Path(path))


def _load_reference_data():
    from greeninvest.services.cost_catalogue_service import (
        refresh_default_catalogue,
        unavailable_catalogue,
    )

    city_path = DATA_DIR / "city_pvout.csv"
    city_hash = hashlib.sha256(city_path.read_bytes()).hexdigest()
    city_data = _load_city_reference_data(str(city_path), city_hash)
    price_path = DATA_DIR / "default_costs.csv"
    refresh = refresh_default_catalogue(price_path)
    st.session_state.pricing_validation_errors = refresh.errors
    catalogue = refresh.catalogue or unavailable_catalogue(
        price_path,
        errors=refresh.errors,
        observed_file_sha256=refresh.observed_file_sha256,
    )
    if refresh.errors:
        if refresh.retained_last_valid:
            st.warning(
                "Default pricing data could not be refreshed. The last valid "
                "pricing catalogue remains in use."
            )
        else:
            st.warning(
                "Financial comparison is unavailable because no valid default "
                "pricing catalogue could be loaded."
            )
    elif catalogue.metadata.warnings:
        st.warning(
            "Some default prices are older than the configured freshness threshold. "
            "Treat financial figures as provisional."
        )
    return city_data, catalogue


def _reset_workspace_scroll_once() -> None:
    """Start a newly selected consumer journey at the top of the workspace."""

    if not st.session_state.pop("reset_workspace_scroll", False):
        return
    st.html(
        """
        <script>
          const main = window.parent.document.querySelector('[data-testid="stMain"]');
          if (main) {
            const reset = () => main.scrollTo({ top: 0, left: 0, behavior: "auto" });
            reset();
            requestAnimationFrame(() => requestAnimationFrame(reset));
            setTimeout(reset, 250);
          }
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def _sidebar_navigation() -> str:
    from greeninvest.ui.components import sidebar_brand

    with st.sidebar:
        sidebar_brand()
        if st.button(
            "Home",
            icon=":material/home:",
            width="stretch",
            key="return_to_home",
        ):
            go_home()
            st.rerun()
        st.markdown(
            '<div class="gi-nav-label">Decision workspace</div>', unsafe_allow_html=True
        )
        return st.radio(
            "Workspace",
            PAGES,
            key="main_navigation",
            label_visibility="collapsed",
        )


def _sidebar_status(bundle) -> None:
    from greeninvest.config.model_version import MODEL_VERSION
    from greeninvest.ui.state import changed_field_names, result_sync_state

    with st.sidebar:
        st.markdown("---")
        st.markdown("### Last decision")
        imported_historical = st.session_state.get("imported_historical_plan")
        if imported_historical is not None:
            st.write("**Imported historical plan**")
            st.caption("Frozen saved evidence; not recalculated with current data.")
        elif bundle is None:
            st.write("**Not calculated**")
            st.caption("Enter your information and calculate your decision.")
        else:
            selected = (
                bundle.selected_evaluation.plan
                if bundle.selected_evaluation is not None
                else None
            )
            consumer = bundle.decision.consumer_decision
            status = (
                bundle.plan_contract.status
                if selected is None
                else consumer.status.value
                if consumer is not None
                else bundle.decision.overall_verdict.value
            )
            st.write(f"**{status}**")
            if selected is None:
                st.caption("No mandatory-compliant primary recommendation.")
            else:
                historical_saved = (
                    bundle.plan_contract is not None
                    and bundle.plan_contract.display_mode == "saved_exact"
                )
                label = "Displayed saved plan" if historical_saved else "Selected"
                battery = (
                    f" + {selected.battery_size_kwh:g} kWh battery"
                    if selected.battery_size_kwh > 0
                    else " without battery"
                )
                st.caption(f"{label}: {selected.system_size_kw:g} kW solar{battery}")

        sync = result_sync_state()
        if sync == "unapplied_appliance_edits":
            st.warning("Unapplied appliance edits", icon=":material/edit:")
        elif sync == "pricing_stale":
            st.warning(
                "Price catalogue changed; recalculate",
                icon=":material/currency_exchange:",
            )
        elif sync == "city_data_stale":
            st.warning(
                "City solar data changed; recalculate",
                icon=":material/sunny:",
            )
        elif sync == "draft_awaiting_calculation":
            changed = changed_field_names()
            st.warning(
                "Draft changes: "
                + ", ".join(changed[:3])
                + ("..." if len(changed) > 3 else ""),
                icon=":material/edit:",
            )
        elif sync == "result_no_feasible":
            st.error("No mandatory-compliant recommendation", icon=":material/error:")
        elif sync == "historical_result":
            st.info("Historical saved result", icon=":material/history:")
        elif sync == "result_current":
            st.success("Inputs and result are in sync", icon=":material/check_circle:")

        timestamp = st.session_state.get("calculation_timestamp")
        if timestamp:
            st.caption(f"Calculated: {timestamp}")
        catalogue = bundle.cost_catalogue_metadata if bundle is not None else None
        if catalogue is not None:
            st.caption(
                f"Pricing catalogue {catalogue.schema_version}  \n"
                f"Active SHA {catalogue.active_records_sha256[:10] or 'unavailable'}  \n"
                f"Latest prices {catalogue.latest_effective_date or 'unavailable'}"
            )
            if catalogue.stale_record_count:
                st.warning(
                    f"{catalogue.stale_record_count} active price record(s) are "
                    "past the freshness threshold."
                )
        st.markdown("---")
        st.caption(
            f"Model {MODEL_VERSION}  \n"
            "Monthly screening estimate  \n"
            "Not an installer design"
        )


def _render_page(page: str, bundle, city_data, cost_data) -> None:
    """Import only the active page so unused charts and tables consume no RAM."""

    if page == "My Decision":
        from greeninvest.pages import my_plan

        my_plan.render(bundle, city_data, cost_data)
    elif page == "Methodology & Data":
        from greeninvest.pages import methodology

        methodology.render(bundle, city_data, cost_data, PROJECT_ROOT)
    elif bundle is None:
        st.info(
            "Enter your electricity use and preferences on My Decision, then "
            "calculate your decision."
        )
    elif page == "Battery & Backup":
        from greeninvest.pages import battery_backup

        battery_backup.render(bundle)
    elif page == "Compare & Details":
        from greeninvest.pages import advanced, compare, risks, savings

        comparison_tab, bills_tab, risks_tab, advanced_tab = st.tabs(
            ("Options", "Bills & savings", "Risks", "Advanced")
        )
        with comparison_tab:
            compare.render(bundle, city_data, cost_data)
        with bills_tab:
            savings.render(bundle)
        with risks_tab:
            risks.render(bundle)
        with advanced_tab:
            advanced.render(bundle, city_data)


def _apply_selected_journey() -> str:
    from greeninvest.core.models import DecisionMode
    from greeninvest.ui.state import set_draft_config

    journey = st.session_state.get("selected_journey", RECOMMEND_JOURNEY)
    if st.session_state.get("applied_journey") == journey:
        return journey
    mode = (
        DecisionMode.CHECK_INSTALLER_QUOTE
        if journey == QUOTE_JOURNEY
        else DecisionMode.RECOMMEND_SYSTEM
    )
    config = st.session_state.draft_config
    if config.decision_mode != mode:
        set_draft_config(replace(config, decision_mode=mode))
    st.session_state.applied_journey = journey
    st.session_state.main_navigation = "My Decision"
    return journey


def _run_workspace() -> None:
    from greeninvest.config.model_version import MODEL_VERSION
    from greeninvest.core.identifiers import configuration_hash
    from greeninvest.services.logging_service import configure_logging, log_exception
    from greeninvest.services.runtime_optimization import enable_runtime_optimizations
    from greeninvest.ui.components import apply_global_style, compact_header
    from greeninvest.ui.state import (
        ensure_analysis,
        has_unsaved_changes,
        initialise_state,
    )

    configure_logging()
    enable_runtime_optimizations()
    apply_global_style()
    apply_experience_style()
    _reset_workspace_scroll_once()
    try:
        city_data, cost_data = _load_reference_data()
        initialise_state(city_data, cost_data)
        journey = _apply_selected_journey()
        bundle = ensure_analysis(city_data, cost_data)
        if bundle is not None and st.session_state.get(
            "result_stale_due_to_pricing", False
        ):
            st.warning(
                "Default costs changed after this result was calculated. "
                "Recalculate to use the latest prices."
            )
        if bundle is not None and st.session_state.get(
            "result_stale_due_to_city_data", False
        ):
            st.warning(
                "City solar-reference data changed after this result was calculated. "
                "Recalculate to use the current city evidence."
            )
        page = _sidebar_navigation()
        header_slot = st.empty()
        render_journey_context(journey)
        _render_page(page, bundle, city_data, cost_data)
        with header_slot.container():
            compact_header(page, bundle, unsaved=has_unsaved_changes())
        _sidebar_status(bundle)
    except (RuntimeError, ValueError, KeyError, TypeError, ArithmeticError) as error:
        config = st.session_state.get("draft_config")
        log_exception(
            "consumer_page_error",
            page=st.session_state.get("main_navigation", "unknown"),
            city=getattr(config, "city", "unknown"),
            configuration_hash=(
                configuration_hash(config) if config is not None else "unknown"
            ),
            calculation_stage=getattr(error, "stage", "page_render"),
            model_version=MODEL_VERSION,
            error_type=type(error).__name__,
        )
        st.error(
            f"We could not complete {getattr(error, 'stage', 'this page')}. "
            "Your last calculated results are unchanged. Review the draft inputs "
            "and try again."
        )
        st.caption(
            f"Support reference: {MODEL_VERSION} / "
            f"{st.session_state.get('main_navigation', 'unknown')}"
        )


def main() -> None:
    apply_experience_style()
    if st.session_state.setdefault("experience_screen", "home") == "home":
        render_home()
        return
    _run_workspace()


main()
