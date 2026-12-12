from __future__ import annotations

import uuid
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from greeninvest.services.load_profile_service import build_detailed_load_profile

ROOT = Path(__file__).resolve().parents[1]


def _app() -> AppTest:
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    entry = next(item for item in app.button if item.key == "home_recommend_journey")
    return entry.click().run()


def _open_detailed_editor() -> AppTest:
    app = _app()
    mode = next(item for item in app.selectbox if item.label == "Electricity-use input")
    return mode.set_value("Detailed appliance analysis").run()


def _editor_key(app: AppTest) -> str:
    revision = app.session_state.filtered_state["appliance_editor_revision"]
    return f"appliance_editor_widget_{revision}"


def _navigate(app: AppTest, workspace: str) -> AppTest:
    navigation = next(item for item in app.radio if item.label == "Workspace")
    return navigation.set_value(workspace).run()


def _added_appliance() -> dict[str, object]:
    return {
        "Backup": False,
        "Category": "Medical",
        "Appliance": "Oxygen concentrator",
        "Current qty": 1,
        "Future additional qty": 0,
        "Max at once": 1,
        "Max starting at once": 1,
        "Running W each": 350,
        "Starting W each": 500,
        "Hours/day": 5,
        "Days/week": 7,
        "Active months": "1,2,3,4,5,6,7,8,9,10,11,12",
        "Day %": 60,
        "Evening %": 30,
        "Overnight %": 10,
        "Simultaneity group": "Medical",
        "Future start year": 1,
        "Backup priority": "Essential",
        "Notes": "Added once",
    }


def test_editor_buffer_apply_and_calculated_configuration_are_distinct() -> None:
    app = _open_detailed_editor()
    state = app.session_state.filtered_state
    initial_analysis_hash = state["analysis_hash"]
    initial_ids = tuple(row["__id"] for row in state["appliance_editor_rows"])

    app.session_state[_editor_key(app)] = {
        "edited_rows": {
            0: {
                "Current qty": 7,
                "Running W each": 44,
                "Starting W each": 88,
                "Hours/day": 9,
                "Day %": 40,
                "Evening %": 40,
                "Overnight %": 20,
                "Backup": True,
            }
        },
        "added_rows": [_added_appliance()],
        "deleted_rows": [],
    }
    app = app.run()
    state = app.session_state.filtered_state
    rows = state["appliance_editor_rows"]

    assert not app.exception
    assert state["analysis_hash"] == initial_analysis_hash
    assert state["draft_config"].appliance_entries == ()
    assert state["last_calculated_config"].appliance_entries == ()
    assert rows[0]["Current qty"] == 7
    assert rows[0]["Running W each"] == 44
    assert rows[0]["Starting W each"] == 88
    assert rows[0]["Hours/day"] == 9
    assert rows[-1]["Appliance"] == "Oxygen concentrator"
    assert tuple(row["__id"] for row in rows[:3]) == initial_ids
    assert all(uuid.UUID(str(row["__id"])) for row in rows)

    app = _navigate(app, "Battery & Backup")
    app = _navigate(app, "My Decision")
    rows_after_navigation = app.session_state.filtered_state["appliance_editor_rows"]
    pd.testing.assert_frame_equal(
        pd.DataFrame(rows_after_navigation),
        pd.DataFrame(rows),
        check_dtype=False,
    )

    apply_button = next(
        item for item in app.button if item.label == "Apply appliance changes"
    )
    app = apply_button.click().run()
    state = app.session_state.filtered_state

    assert not app.exception
    assert state["analysis_hash"] == initial_analysis_hash
    assert len(state["draft_config"].appliance_entries) == 4
    assert state["last_calculated_config"].appliance_entries == ()
    assert state["draft_config"].appliance_entries[0].quantity == 7
    assert state["draft_config"].appliance_entries[-1].name == "Oxygen concentrator"

    calculate = next(
        item for item in app.button if item.label == "Calculate my decision"
    )
    app = calculate.click().run()
    state = app.session_state.filtered_state
    calculated = state["last_calculated_config"]
    expected_profile = build_detailed_load_profile(calculated.appliance_entries)

    assert not app.exception
    assert len(calculated.appliance_entries) == 4
    assert calculated.appliance_entries[0].quantity == 7
    assert state["analysis_hash"] != initial_analysis_hash
    assert state["last_calculated_bundle"].config.appliance_inventory_hash
    assert calculated.annual_consumption_kwh == pytest.approx(
        expected_profile.annual_energy_kwh
    )


def test_invalid_apply_keeps_every_typed_value_until_one_correction() -> None:
    app = _open_detailed_editor()
    editor_key = _editor_key(app)
    app.session_state[editor_key] = {
        "edited_rows": {
            0: {
                "Current qty": 2,
                "Max at once": 3,
                "Running W each": 321,
                "Starting W each": 654,
                "Hours/day": 11,
                "Day %": 50,
                "Evening %": 25,
                "Overnight %": 25,
            }
        },
        "added_rows": [],
        "deleted_rows": [],
    }
    app = app.run()
    before_apply = dict(app.session_state.filtered_state["appliance_editor_rows"][0])
    apply_button = next(
        item for item in app.button if item.label == "Apply appliance changes"
    )
    app = apply_button.click().run()
    state = app.session_state.filtered_state

    assert state["draft_config"].appliance_entries == ()
    assert state["appliance_editor_rows"][0] == before_apply
    assert any(
        "Row 1" in error and "Max at once" in error
        for error in state["appliance_editor_errors"]
    )

    editor_key = _editor_key(app)
    app.session_state[editor_key] = {
        "edited_rows": {0: {"Max at once": 2}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app = app.run()
    apply_button = next(
        item for item in app.button if item.label == "Apply appliance changes"
    )
    app = apply_button.click().run()
    state = app.session_state.filtered_state
    applied = state["draft_config"].appliance_entries[0]

    assert not app.exception
    assert state["appliance_editor_errors"] == ()
    assert applied.quantity == 2
    assert applied.maximum_simultaneous_quantity == 2
    assert applied.running_power_w_each == 321
    assert applied.starting_power_w_each == 654
    assert applied.hours_per_day == 11


def test_blank_simultaneity_groups_round_trip_as_independent_rows() -> None:
    app = _open_detailed_editor()
    app.session_state[_editor_key(app)] = {
        "edited_rows": {
            0: {"Simultaneity group": ""},
            1: {"Simultaneity group": ""},
        },
        "added_rows": [],
        "deleted_rows": [],
    }
    app = app.run()
    apply_button = next(
        item for item in app.button if item.label == "Apply appliance changes"
    )
    app = apply_button.click().run()
    entries = app.session_state.filtered_state["draft_config"].appliance_entries
    summary = build_detailed_load_profile(entries)

    assert not app.exception
    assert entries[0].simultaneity_group == ""
    assert entries[1].simultaneity_group == ""
    assert summary.estimated_maximum_simultaneous_kw == pytest.approx(0.477)
