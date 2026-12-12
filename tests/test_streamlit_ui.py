from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def _home() -> AppTest:
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()


def _app(*, journey: str = "recommend") -> AppTest:
    at = _home()
    key = "home_quote_journey" if journey == "quote" else "home_recommend_journey"
    entry = next(item for item in at.button if item.key == key)
    return entry.click().run()


def _calculated_app() -> AppTest:
    at = _app()
    calculate = next(
        item for item in at.button if item.label == "Calculate my decision"
    )
    return calculate.click().run()


def _navigate(at: AppTest, page: str) -> AppTest:
    navigation = next(radio for radio in at.radio if radio.label == "Workspace")
    return navigation.set_value(page).run()


def test_homepage_offers_both_consumer_journeys() -> None:
    at = _home()

    assert not at.exception
    assert {item.key for item in at.button} == {
        "home_recommend_journey",
        "home_quote_journey",
    }
    assert "experience_screen" in at.session_state.filtered_state
    assert at.session_state.filtered_state["experience_screen"] == "home"
    assert "draft_config" not in at.session_state.filtered_state


def test_homepage_quote_path_opens_quote_mode() -> None:
    at = _app(journey="quote")
    mode = next(
        radio for radio in at.radio if radio.label == "What would you like to do?"
    )

    assert not at.exception
    assert mode.value == "Check an installer quotation"
    assert at.session_state.filtered_state["selected_journey"] == "quote"


def test_optional_analysis_does_not_run_before_requested() -> None:
    at = _navigate(_app(), "Compare & Details")

    assert not at.exception
    assert at.session_state.filtered_state["simulation_result"] is None
    assert at.session_state.filtered_state["sensitivity_result"] is None


def test_requested_sensitivity_analysis_runs() -> None:
    at = _navigate(_calculated_app(), "Compare & Details")
    button = next(
        item for item in at.button if item.label == "Run sensitivity analysis"
    )
    at = button.click().run()

    assert not at.exception
    assert at.session_state.filtered_state["sensitivity_result"] is not None


def test_monte_carlo_is_optional_and_explicitly_labelled() -> None:
    at = _navigate(_calculated_app(), "Compare & Details")

    assert at.session_state.filtered_state["simulation_result"] is None
    assert any(
        item.label == "Run Monte Carlo uncertainty simulation" for item in at.button
    )


def test_compare_page_shows_at_most_three_consumer_options() -> None:
    at = _navigate(_calculated_app(), "Compare & Details")

    assert not at.exception
    comparison = next(
        frame
        for frame in at.dataframe
        if "Option" in frame.value.columns and "Configuration" in frame.value.columns
    )
    assert 1 <= len(comparison.value) <= 3
    assert set(comparison.value["Option"]).issubset(
        {
            "Recommended best-value option",
            "Best estimated configuration among provisionally priced options",
            "Lowest-cost viable option",
            "Backup-compliant option",
            "Highest-export alternative",
        }
    )


def test_recommendation_mode_hides_technical_answer_fields() -> None:
    at = _app()
    labels = {widget.label for widget in at.number_input}

    assert "Proposed solar capacity (kW)" not in labels
    assert "Proposed battery capacity (kWh)" not in labels
    assert "Proposed inverter output (kW)" not in labels


def test_quote_mode_reveals_proposal_fields() -> None:
    at = _app()
    mode = next(
        radio for radio in at.radio if radio.label == "What would you like to do?"
    )
    at = mode.set_value("Check an installer quotation").run()
    labels = {widget.label for widget in at.number_input}

    assert "Proposed solar capacity (kW)" in labels
    assert "Proposed battery capacity (kWh)" in labels
    assert "Quoted PV inverter output (kW, 0 if unknown)" in labels
    assert "Quoted battery inverter output (kW, 0 if absent/unknown)" in labels
    assert at.session_state.filtered_state["unsaved_changes"]


def test_quote_values_are_cleared_from_recommendation_draft() -> None:
    at = _app()
    mode = next(
        radio for radio in at.radio if radio.label == "What would you like to do?"
    )
    at = mode.set_value("Check an installer quotation").run()
    solar_size = next(
        item for item in at.number_input if item.label == "Proposed solar capacity (kW)"
    )
    at = solar_size.set_value(20.0).run()
    battery_size = next(
        item
        for item in at.number_input
        if item.label == "Proposed battery capacity (kWh)"
    )
    at = battery_size.set_value(10.0).run()
    mode = next(
        radio for radio in at.radio if radio.label == "What would you like to do?"
    )
    at = mode.set_value("Recommend a system for me").run()
    config = at.session_state.filtered_state["draft_config"]

    assert not at.exception
    assert config.selected_system_size_kw == 1.0
    assert config.solar_quote_pkr == 0.0
    assert config.battery_size_kwh == 0.0
    assert config.battery_total_cost_pkr == 0.0
    assert config.inverter_rating_kw == 5.0
    assert config.inverter_surge_rating_kw == 7.5
    assert config.quote_included_components == ()


def test_first_calculator_launch_has_inputs_without_a_fictional_result() -> None:
    at = _app()

    assert not at.session_state.filtered_state["unsaved_changes"]
    assert at.session_state.filtered_state["last_calculated_bundle"] is None
    assert not at.session_state.filtered_state["plan_submitted"]
    assert "analysis_bundle" not in at.session_state.filtered_state
    assert "plan_config" not in at.session_state.filtered_state
    assert any(
        item.label == "Average monthly electricity use (kWh)"
        for item in at.number_input
    )


def test_change_and_revert_reconciles_draft_hash() -> None:
    at = _app()
    load = next(
        item
        for item in at.number_input
        if item.label == "Average monthly electricity use (kWh)"
    )
    original = float(load.value)
    at = load.set_value(original + 125).run()
    assert at.session_state.filtered_state["unsaved_changes"]

    load = next(
        item
        for item in at.number_input
        if item.label == "Average monthly electricity use (kWh)"
    )
    at = load.set_value(original).run()
    assert not at.session_state.filtered_state["unsaved_changes"]


def test_navigation_preserves_draft_without_recalculation() -> None:
    at = _app()
    original_analysis_hash = at.session_state.filtered_state["analysis_hash"]
    current_bill = next(
        item
        for item in at.number_input
        if item.label == "Current average bill (PKR/month)"
    )
    at = current_bill.set_value(float(current_bill.value) + 1_000).run()
    assert at.session_state.filtered_state["unsaved_changes"]

    at = _navigate(at, "Battery & Backup")
    assert at.session_state.filtered_state["analysis_hash"] == original_analysis_hash
    assert at.session_state.filtered_state["unsaved_changes"]


def test_reset_requires_confirmation() -> None:
    at = _app()
    original_hash = at.session_state.filtered_state["analysis_hash"]
    reset = next(
        item for item in at.button if item.label == "Reset analysis to defaults"
    )
    at = reset.click().run()

    assert at.session_state.filtered_state["reset_confirmation_pending"]
    assert at.session_state.filtered_state["analysis_hash"] == original_hash
    confirm = next(item for item in at.button if item.label == "Confirm reset")
    at = confirm.click().run()
    assert not at.session_state.filtered_state["reset_confirmation_pending"]
    assert at.session_state.filtered_state["analysis_hash"] is None
    assert at.session_state.filtered_state["last_calculated_bundle"] is None
    assert not at.session_state.filtered_state["plan_submitted"]


def test_loading_saved_plan_opens_the_frozen_exact_result() -> None:
    at = _calculated_app()
    original_plan = at.session_state.filtered_state["last_calculated_bundle"].selected
    name = next(
        item for item in at.text_input if item.label == "Save exact displayed plan as"
    )
    at = name.set_value("Baseline").run()
    save = next(item for item in at.button if item.label == "Save exact plan")
    at = save.click().run()

    bill = next(
        item
        for item in at.number_input
        if item.label == "Current average bill (PKR/month)"
    )
    at = bill.set_value(float(bill.value) + 5_000).run()
    assert at.session_state.filtered_state["unsaved_changes"]

    load = next(item for item in at.button if item.label == "Open exact saved plan")
    at = load.click().run()
    assert not at.session_state.filtered_state["unsaved_changes"]
    reloaded = at.session_state.filtered_state["last_calculated_bundle"].selected
    assert reloaded.identifiers.configuration_hash == (
        original_plan.identifiers.configuration_hash
    )
    assert reloaded.system_size_kw == original_plan.system_size_kw
    assert reloaded.battery_size_kwh == original_plan.battery_size_kwh


def test_all_four_pages_render() -> None:
    at = _app()
    pages = (
        "My Decision",
        "Battery & Backup",
        "Compare & Details",
        "Methodology & Data",
    )

    for page in pages:
        at = _navigate(at, page)
        assert not at.exception, page


def test_main_page_has_clear_charts_and_no_backend_tables() -> None:
    at = _calculated_app()

    assert 1 <= len(at.get("plotly_chart")) <= 2
    assert not at.dataframe


def test_main_page_contains_one_allowed_overall_verdict() -> None:
    at = _calculated_app()
    decision = at.session_state.filtered_state["last_calculated_bundle"].decision

    assert decision.overall_verdict.value in {
        "YES",
        "YES, WITH CONDITIONS",
        "MAYBE",
        "NO",
        "NO FEASIBLE PLAN",
        "NOT ENOUGH INFORMATION",
    }
    assert decision.recommended_action


def test_responsive_css_contains_required_breakpoints() -> None:
    source = (ROOT / "greeninvest" / "ui" / "solar_nocturne.css").read_text(
        encoding="utf-8"
    )
    compact = "".join(source.split())

    assert "@media(max-width:900px)" in compact
    assert "@media(max-width:600px)" in compact
    assert "grid-template-columns:1fr" in compact


def test_app_has_no_import_reload_workaround() -> None:
    source = (ROOT / "app.py").read_text(encoding="utf-8")

    assert "importlib" not in source
    assert ".reload(" not in source
