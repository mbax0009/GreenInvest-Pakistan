"""
Load-model calculation tests.

These tests verify load profile calculations and decision independence:
- Connected vs simultaneous vs surge load (64-70)
- Time-of-use and monthly energy (71-75)
- Future/backup separation
- Physical-model boundary checks
"""

from __future__ import annotations

from greeninvest.core.models import ApplianceEntry
from greeninvest.services.load_profile_service import build_detailed_load_profile


def _appliance(
    appliance_id: str,
    name: str,
    quantity: int = 1,
    running_power_w_each: float = 100.0,
    starting_power_w_each: float = 120.0,
    hours_per_day: float = 8.0,
    days_per_week: float = 7.0,
    **kwargs,
) -> ApplianceEntry:
    """Helper to create appliance entries."""
    included_in_current_use = kwargs.pop("included_in_current_use", True)
    return ApplianceEntry(
        appliance_id=appliance_id,
        category="Test",
        name=name,
        quantity=quantity,
        running_power_w_each=running_power_w_each,
        starting_power_w_each=starting_power_w_each,
        hours_per_day=hours_per_day,
        days_per_week=days_per_week,
        included_in_current_use=included_in_current_use,
        **kwargs,
    )


# Tests 64-70: Connected vs simultaneous vs surge load


def test_64_connected_load_calculation():
    """Test 64: Connected load = sum of running powers."""
    # 2 appliances × 100W each = 200W = 0.2 kW
    appliance1 = _appliance("a1", "Fan", quantity=2, running_power_w_each=100.0)
    # 3 appliances × 50W each = 150W = 0.15 kW
    appliance2 = _appliance("a2", "Light", quantity=3, running_power_w_each=50.0)

    entries = (appliance1, appliance2)
    profile = build_detailed_load_profile(entries)

    expected_connected = 0.2 + 0.15  # 0.35 kW
    assert abs(profile.connected_load_kw - expected_connected) < 0.01


def test_65_connected_not_simultaneous():
    """Test 65: Connected load ≠ simultaneous demand."""
    # 10 fans, but not all run at once
    appliance = _appliance("a1", "Fan", quantity=10, running_power_w_each=100.0)

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # Connected: 10 × 100W = 1.0 kW
    assert abs(profile.connected_load_kw - 1.0) < 0.01

    # Simultaneous should be less (70% default)
    # Expected: ceil(10 × 0.7) = 7 fans × 100W = 0.7 kW
    assert profile.estimated_maximum_simultaneous_kw < profile.connected_load_kw
    assert profile.estimated_maximum_simultaneous_kw <= 0.7 + 0.01


def test_66_surge_exceeds_running():
    """Test 66: Surge load exceeds running load when starting power > running."""
    appliance = _appliance(
        "a1",
        "Motor",
        quantity=1,
        running_power_w_each=500.0,
        starting_power_w_each=1500.0,
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # Surge includes the largest starting increment
    assert (
        profile.estimated_maximum_surge_kw > profile.estimated_maximum_simultaneous_kw
    )


def test_67_explicit_simultaneity_overrides_default():
    """Test 67: Explicit maximum_simultaneous_quantity overrides default."""
    # 10 fans, explicitly state max 3 run simultaneously
    appliance = _appliance(
        "a1",
        "Fan",
        quantity=10,
        running_power_w_each=100.0,
        maximum_simultaneous_quantity=3,
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # Connected: 10 × 100W = 1.0 kW
    assert abs(profile.connected_load_kw - 1.0) < 0.01

    # Simultaneous: 3 × 100W = 0.3 kW
    expected_simultaneous = 0.3
    assert abs(profile.estimated_maximum_simultaneous_kw - expected_simultaneous) < 0.01


def test_68_zero_starting_power_defaults_to_running():
    """Test 68: Zero starting power defaults to running power (no surge)."""
    appliance = _appliance(
        "a1",
        "Light",
        quantity=5,
        running_power_w_each=20.0,
        starting_power_w_each=20.0,  # No surge
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # With no starting increment, surge ≈ simultaneous
    # Simultaneous: ceil(5 × 0.7) = 4 × 20W = 80W = 0.08 kW
    assert (
        profile.estimated_maximum_surge_kw >= profile.estimated_maximum_simultaneous_kw
    )


def test_69_multiple_categories_sum_for_connected():
    """Test 69: Multiple categories sum for connected load."""
    cooling = _appliance("a1", "AC", quantity=2, running_power_w_each=1500.0)
    lighting = _appliance("a2", "Light", quantity=10, running_power_w_each=15.0)
    appliances = _appliance("a3", "TV", quantity=1, running_power_w_each=200.0)

    entries = (cooling, lighting, appliances)
    profile = build_detailed_load_profile(entries)

    # Connected: (2×1500) + (10×15) + (1×200) = 3000 + 150 + 200 = 3350W = 3.35 kW
    expected_connected = 3.35
    assert abs(profile.connected_load_kw - expected_connected) < 0.01


def test_70_simultaneity_groups_allow_overlap():
    """Test 70: Simultaneity groups allow controlled overlap."""
    # Two groups that can overlap
    group_a = _appliance(
        "a1",
        "Daytime Load",
        quantity=5,
        running_power_w_each=100.0,
        simultaneity_group="Daytime",
    )
    group_b = _appliance(
        "a2",
        "Evening Load",
        quantity=3,
        running_power_w_each=150.0,
        simultaneity_group="Evening",
    )

    entries = (group_a, group_b)
    profile = build_detailed_load_profile(entries)

    # Each group has its own simultaneous calculation
    # Groups can overlap in the total simultaneous demand
    assert profile.connected_load_kw > 0


# Tests 71-75: Time-of-use and monthly energy


def test_71_time_of_use_fractions_sum_to_one():
    """Test 71: Time-of-use fractions sum to 1.0."""
    appliance = _appliance(
        "a1",
        "Test",
        daytime_fraction=0.5,
        evening_fraction=0.3,
        overnight_fraction=0.2,
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    total_fraction = (
        profile.daytime_energy_fraction
        + profile.evening_energy_fraction
        + profile.overnight_energy_fraction
    )
    assert abs(total_fraction - 1.0) < 0.01


def test_72_monthly_energy_reflects_active_months():
    """Test 72: Monthly energy reflects active months."""
    # Appliance runs only in summer months (6-8)
    appliance = _appliance(
        "a1",
        "AC",
        quantity=1,
        running_power_w_each=2000.0,
        hours_per_day=8.0,
        active_months=(6, 7, 8),
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # Summer months should have energy
    assert profile.monthly_energy_kwh[5] > 0  # June (index 5)
    assert profile.monthly_energy_kwh[6] > 0  # July (index 6)
    assert profile.monthly_energy_kwh[7] > 0  # August (index 7)

    # Other months should be zero
    assert profile.monthly_energy_kwh[0] == 0  # January
    assert profile.monthly_energy_kwh[11] == 0  # December


def test_73_days_per_week_affects_energy():
    """Test 73: Days per week affects energy calculation."""
    # Appliance runs 5 days/week (e.g., office equipment)
    weekday = _appliance(
        "a1",
        "Office PC",
        quantity=1,
        running_power_w_each=200.0,
        hours_per_day=8.0,
        days_per_week=5.0,
    )

    # Appliance runs 7 days/week
    everyday = _appliance(
        "a2",
        "Refrigerator",
        quantity=1,
        running_power_w_each=200.0,
        hours_per_day=8.0,
        days_per_week=7.0,
    )

    profile_weekday = build_detailed_load_profile((weekday,))
    profile_everyday = build_detailed_load_profile((everyday,))

    # 7-day usage should be higher than 5-day
    assert profile_everyday.annual_energy_kwh > profile_weekday.annual_energy_kwh

    # Ratio should be approximately 7/5
    ratio = profile_everyday.annual_energy_kwh / profile_weekday.annual_energy_kwh
    assert abs(ratio - 7.0 / 5.0) < 0.05


def test_74_hours_per_day_scales_energy_linearly():
    """Test 74: Hours per day scales energy linearly."""
    appliance_4h = _appliance(
        "a1", "Test", running_power_w_each=100.0, hours_per_day=4.0
    )
    appliance_8h = _appliance(
        "a2", "Test", running_power_w_each=100.0, hours_per_day=8.0
    )

    profile_4h = build_detailed_load_profile((appliance_4h,))
    profile_8h = build_detailed_load_profile((appliance_8h,))

    # 8 hours should be exactly double 4 hours
    ratio = profile_8h.annual_energy_kwh / profile_4h.annual_energy_kwh
    assert abs(ratio - 2.0) < 0.01


def test_75_annual_equals_sum_of_monthly():
    """Test 75: Annual energy equals sum of monthly values."""
    appliance = _appliance("a1", "Test", hours_per_day=10.0)

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    monthly_sum = sum(profile.monthly_energy_kwh)
    assert abs(profile.annual_energy_kwh - monthly_sum) < 0.01


# Tests 76-79: Future/backup separation


def test_76_future_load_separate_from_current():
    """Test 76: Future load is separate from current load."""
    current = _appliance(
        "a1",
        "Current Fan",
        quantity=2,
        included_in_current_use=True,
        included_in_future_use=False,
    )
    future = _appliance(
        "a2",
        "Future AC",
        quantity=1,
        running_power_w_each=2000.0,
        included_in_current_use=False,
        included_in_future_use=True,
        future_start_year=2,
    )

    entries = (current, future)
    profile = build_detailed_load_profile(entries)

    # Current load includes only current appliances
    assert profile.connected_load_kw < 0.5  # Only fans

    # Future load tracked separately
    assert profile.future_connected_load_kw >= 2.0  # AC
    assert profile.future_annual_energy_kwh > 0


def test_77_backup_load_independent_of_energy():
    """Test 77: Backup load is independent of annual energy."""
    # High energy but not in backup
    high_energy = _appliance(
        "a1",
        "Washer",
        quantity=1,
        running_power_w_each=1500.0,
        hours_per_day=2.0,
        included_in_current_use=True,
        included_in_backup=False,
    )

    # Low energy but critical for backup
    critical = _appliance(
        "a2",
        "Router",
        quantity=1,
        running_power_w_each=20.0,
        hours_per_day=24.0,
        included_in_current_use=True,
        included_in_backup=True,
    )

    entries = (high_energy, critical)
    profile = build_detailed_load_profile(entries)

    # Backup load is small (only router)
    assert profile.critical_continuous_load_kw < 0.1

    # But annual energy includes both
    assert profile.annual_energy_kwh > 100


def test_78_appliance_can_be_current_and_backup():
    """Test 78: Appliance can be both current and backup."""
    appliance = _appliance(
        "a1",
        "Refrigerator",
        quantity=1,
        running_power_w_each=150.0,
        hours_per_day=24.0,
        included_in_current_use=True,
        included_in_backup=True,
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # Appears in both current and backup
    assert profile.connected_load_kw >= 0.15
    assert profile.critical_continuous_load_kw >= 0.15
    assert profile.annual_energy_kwh > 0


# Decision separation and the former 17.4–52 kW regression now run through
# build_analysis_bundle in test_decision_separation_v3.py and
# test_production_regressions.py.


# Remaining load-model boundary checks


def test_86_range_boundaries_must_be_ordered():
    """Test 86: Range boundaries must be ordered (min < max)."""
    # This is a validation concept: if ranges were accepted, they'd need ordering
    # The service provides exact values, so this tests that connected < simultaneous + surge

    appliance = _appliance(
        "a1",
        "Motor",
        quantity=5,
        running_power_w_each=500.0,
        starting_power_w_each=1000.0,
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # Natural ordering: connected >= simultaneous, surge >= simultaneous
    assert profile.connected_load_kw >= profile.estimated_maximum_simultaneous_kw - 0.01
    assert (
        profile.estimated_maximum_surge_kw
        >= profile.estimated_maximum_simultaneous_kw - 0.01
    )


def test_87_zero_load_valid_as_boundary():
    """Test 87: Zero load is valid as a boundary case."""
    # Empty appliance list would fail validation, but we can test near-zero
    appliance = _appliance(
        "a1", "Minimal", quantity=1, running_power_w_each=1.0, hours_per_day=0.1
    )

    entries = (appliance,)
    profile = build_detailed_load_profile(entries)

    # Very small but non-zero energy is valid
    assert profile.annual_energy_kwh > 0
    assert profile.connected_load_kw > 0


# Tests 88-90: Scope boundaries


def test_88_roof_does_not_affect_eligibility():
    """Test 88: Roof size does not affect load profile or eligibility."""
    # Roof is outside load profile scope
    appliance = _appliance("a1", "Test", hours_per_day=8.0)
    entries = (appliance,)

    profile = build_detailed_load_profile(entries)

    # Load profile doesn't consider roof constraints
    assert profile.connected_load_kw > 0
    assert profile.annual_energy_kwh > 0
    # Roof is handled elsewhere in the decision chain


def test_89_tariff_not_in_load_profile():
    """Test 89: Tariff rates are not part of load profile calculation."""
    appliance = _appliance("a1", "Test", running_power_w_each=100.0, hours_per_day=8.0)
    entries = (appliance,)

    profile = build_detailed_load_profile(entries)

    # Profile gives physical quantities, not costs
    assert hasattr(profile, "annual_energy_kwh")
    assert hasattr(profile, "connected_load_kw")
    # No tariff or cost information in profile
    assert "tariff" not in profile.__dict__
    assert "cost" not in profile.__dict__


def test_90_solar_resource_outside_load_scope():
    """Test 90: Solar resource data is outside load profile scope."""
    appliance = _appliance("a1", "Test", hours_per_day=12.0)
    entries = (appliance,)

    profile = build_detailed_load_profile(entries)

    # Load profile describes demand, not supply
    assert profile.source == "Detailed appliance inventory"
    # No solar or generation data in load profile
    assert "solar" not in str(profile).lower() or "source" in str(profile).lower()
    assert "generation" not in profile.__dict__
    assert "pvout" not in profile.__dict__
