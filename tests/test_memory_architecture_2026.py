from __future__ import annotations

from types import SimpleNamespace

from greeninvest.services import scenario_service
from greeninvest.ui import state


class _SessionState(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as error:
            raise AttributeError(name) from error

    def __setattr__(self, name, value):
        self[name] = value


def test_no_process_global_full_bundle_cache_and_release_drops_session_result(
    monkeypatch,
) -> None:
    session = _SessionState(
        last_calculated_bundle=object(),
        analysis_hash="analysis",
        calculated_catalogue_hash="catalogue",
        calculated_catalogue_file_hash="file",
        calculated_city_data_hash="city",
        plan_submitted=True,
        calculation_timestamp="2026-07-31T12:00:00+05:00",
        active_saved_plan_name="saved",
        pending_saved_exact_reevaluation=True,
        comparison_result=object(),
        comparison_hash="comparison",
    )
    monkeypatch.setattr(state, "st", SimpleNamespace(session_state=session))

    state.release_analysis_result()

    assert not hasattr(scenario_service, "_ANALYSIS_CACHE")
    assert session.last_calculated_bundle is None
    assert session.analysis_hash is None
    assert session.plan_submitted is False
    assert session.calculation_timestamp is None
    assert session.active_saved_plan_name is None
    assert session.comparison_result is None
    assert session.comparison_hash is None
