from __future__ import annotations

from greeninvest import desktop
from greeninvest.core.models import PlanConfig, SystemArchitecture
from greeninvest.services.architecture_service import (
    configure_inverter_architecture,
    resolve_inverter_architecture,
)


def test_desktop_defaults_are_private_and_memory_bounded(monkeypatch) -> None:
    keys = (
        "GREENINVEST_PUBLIC_MODE",
        "GREENINVEST_MEMORY_PROFILE",
        "GREENINVEST_CALCULATION_WORKERS",
        "GREENINVEST_MAX_ACTIVE_JOBS",
        "GREENINVEST_MAX_COMPLETED_JOBS",
        "GREENINVEST_MAX_RESULT_CACHE",
        "GREENINVEST_IMPACT_RECEIVER_URL",
    )
    for key in keys:
        monkeypatch.delenv(key, raising=False)

    desktop._desktop_environment()

    assert desktop.os.environ["GREENINVEST_PUBLIC_MODE"] == "1"
    assert desktop.os.environ["GREENINVEST_MEMORY_PROFILE"] == "lean"
    assert desktop.os.environ["GREENINVEST_CALCULATION_WORKERS"] == "1"
    assert desktop.os.environ["GREENINVEST_MAX_ACTIVE_JOBS"] == "2"
    assert desktop.os.environ["GREENINVEST_MAX_COMPLETED_JOBS"] == "1"
    assert desktop.os.environ["GREENINVEST_MAX_RESULT_CACHE"] == "1"
    assert (
        desktop.os.environ["GREENINVEST_IMPACT_RECEIVER_URL"]
        == desktop.OFFICIAL_IMPACT_RECEIVER_URL
    )
    # `_desktop_environment` intentionally writes directly to the process
    # environment, so remove test-created values before later API tests run.
    for key in keys:
        desktop.os.environ.pop(key, None)


def test_desktop_preserves_an_operator_receiver_override(monkeypatch) -> None:
    custom_receiver = "https://impact.example.test"
    monkeypatch.setenv("GREENINVEST_IMPACT_RECEIVER_URL", custom_receiver)

    desktop._desktop_environment()

    assert desktop.os.environ["GREENINVEST_IMPACT_RECEIVER_URL"] == custom_receiver


def test_desktop_selects_a_loopback_port() -> None:
    port = desktop._free_loopback_port()
    assert 0 < port <= 65_535


def test_desktop_download_names_are_safe_and_do_not_overwrite(monkeypatch) -> None:
    assert desktop._safe_download_filename(r"..\CON.csv") == "greeninvest-CON.csv"
    assert (
        desktop._safe_download_filename("report:<final>?.json")
        == "report--final--.json"
    )

    directory = desktop.Path("C:/Users/example/Downloads")
    monkeypatch.setattr(
        desktop.Path,
        "exists",
        lambda path: path.name == "GreenInvest report.pdf",
    )
    assert desktop._available_download_path(directory, "GreenInvest report.pdf") == (
        directory / "GreenInvest report (1).pdf"
    )


def test_desktop_profile_state_is_stored_per_windows_user() -> None:
    assert desktop._desktop_profile_root("C:/AppData/GreenInvest") == desktop.Path(
        "C:/AppData/GreenInvest/WebProfile"
    )
    assert desktop._desktop_profile_root(
        "", fallback_home=desktop.Path("C:/Users/example")
    ) == desktop.Path("C:/Users/example/AppData/Local/GreenInvest Pakistan/WebProfile")


def test_lightweight_architecture_matches_full_configuration() -> None:
    config = PlanConfig(
        system_architecture=SystemArchitecture.SEPARATE_PV_BATTERY,
        critical_load_kw=1.2,
        critical_surge_load_kw=2.4,
    )
    resolved = resolve_inverter_architecture(
        config,
        solar_size_kw=8.0,
        battery_size_kwh=10.0,
        battery_inverter_kw=5.0,
    )
    full = configure_inverter_architecture(
        config,
        solar_size_kw=8.0,
        battery_size_kwh=10.0,
        battery_inverter_kw=5.0,
    )

    assert resolved.system_architecture == full.system_architecture
    assert resolved.inverter_rating_kw == full.inverter_rating_kw
    assert resolved.inverter_surge_rating_kw == full.inverter_surge_rating_kw
    assert resolved.pv_inverter_rating_kw == full.pv_inverter_rating_kw
    assert (
        resolved.battery_inverter_continuous_kw == full.battery_inverter_continuous_kw
    )
    assert resolved.battery_inverter_surge_kw == full.battery_inverter_surge_kw
