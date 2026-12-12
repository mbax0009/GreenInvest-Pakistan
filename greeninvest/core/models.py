from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from greeninvest.config.defaults import MONTH_NAMES
from greeninvest.config.model_version import CALCULATION_MODE, MODEL_VERSION


class CustomerType(StrEnum):
    HOUSEHOLD = "Household"
    COMMERCIAL = "Commercial"
    INDUSTRIAL = "Industrial"
    SCHOOL = "School"
    OFFICE = "Office"
    SHOP = "Shop"
    CLINIC = "Clinic"
    SMALL_INDUSTRY = "Small industry"
    CUSTOM = "Custom profile"


class PrimaryGoal(StrEnum):
    REDUCE_BILL = "Reduce electricity bill"
    FASTEST_PAYBACK = "Fastest payback"
    MAXIMISE_SAVINGS = "Maximise long-term savings"
    REDUCE_EXPORT = "Reduce export dependence"
    BACKUP = "Obtain backup during outages"
    FIXED_BUDGET = "Remain within a fixed budget"


class EstimateMode(StrEnum):
    QUICK = "Quick estimate"
    DETAILED = "Detailed appliance analysis"


class DecisionMode(StrEnum):
    RECOMMEND_SYSTEM = "Recommend a system for me"
    CHECK_INSTALLER_QUOTE = "Check an installer quotation"
    REEVALUATE_SAVED_EXACT = "Re-evaluate a saved exact plan"


class SavedPlanKind(StrEnum):
    INPUT_SCENARIO = "Saved input scenario"
    RECOMMENDED_PLAN = "Saved recommended plan"
    INSTALLER_QUOTATION = "Saved installer quotation"
    COMPARISON_ALTERNATIVE = "Saved comparison alternative"


class PurchaseMode(StrEnum):
    CASH = "Cash purchase"
    FINANCING = "Financing"


class RequirementMode(StrEnum):
    NOT_REQUIRED = "not_required"
    PREFERENCE = "preference"
    MANDATORY = "mandatory"


class BillTargetMode(StrEnum):
    TARGET_AVERAGE = "Target average monthly bill"
    REDUCTION_PERCENTAGE = "Target bill-reduction percentage"
    MAXIMUM_PEAK = "Maximum acceptable peak-month bill"
    FINANCIALLY_SENSIBLE = "Reduce as much as financially sensible"
    NOT_SURE = "I am not sure"


class BillTargetRequirementMode(StrEnum):
    INFORMATIONAL = "informational"
    PREFERRED = "preferred"
    MANDATORY = "mandatory"


class BatteryPurpose(StrEnum):
    NONE = "No battery"
    FINANCIAL = "Financial savings"
    REDUCE_EXPORTS = "Reduce exports"
    BACKUP = "Outage backup"
    FINANCIAL_AND_BACKUP = "Financial savings and backup"
    CUSTOM = "Custom priorities"


class DispatchMode(StrEnum):
    FINANCIAL = "Financial dispatch"
    BACKUP_RESERVE = "Backup-reserve dispatch"
    HYBRID = "Hybrid dispatch"
    EXPORT_MINIMISATION = "Export-minimisation dispatch"


class TariffMode(StrEnum):
    FLAT = "Flat energy tariff"
    TIERED = "Tiered energy tariff"
    TIME_OF_USE = "Time-of-use tariff"
    CUSTOM = "Manual custom tariff"


class ExportSettlementRule(StrEnum):
    ENERGY_CHARGES_ONLY = "Energy charges only"
    ALL_BILL_COMPONENTS = "All bill components"
    ANNUAL_SETTLEMENT = "Annual settlement"
    ZERO_EXPORT = "Zero-export mode"


class PriceSource(StrEnum):
    USER_QUOTATION = "Your quotation"
    REFERENCE_CATALOGUE = "Exact default reference"
    INTERPOLATED_CATALOGUE = "Interpolated default reference"
    RANGE_CATALOGUE = "Provisional default estimate"
    UNPRICED = "Unpriced"


class DecisionStatus(StrEnum):
    YES = "YES"
    YES_WITH_CONDITIONS = "YES, WITH CONDITIONS"
    MAYBE = "MAYBE"
    MARGINAL = "MARGINAL"
    PARTIAL = "PARTIAL"
    NO = "NO"
    NOT_ENOUGH_INFORMATION = "NOT ENOUGH INFORMATION"
    NOT_APPLICABLE = "NOT APPLICABLE"


class OverallDecisionStatus(StrEnum):
    YES = "YES"
    YES_WITH_CONDITIONS = "YES, WITH CONDITIONS"
    MAYBE = "MAYBE"
    NO = "NO"
    NO_FEASIBLE_COMBINED_PLAN = "NO FEASIBLE COMBINED PLAN"
    NOT_ENOUGH_INFORMATION = "NOT ENOUGH INFORMATION"


class SystemArchitecture(StrEnum):
    SINGLE_HYBRID = "Single hybrid inverter"
    SEPARATE_PV_BATTERY = "Separate PV and battery inverters"
    AC_COUPLED = "AC-coupled battery system"
    MODULAR_HYBRID = "Multiple modular hybrid inverters"
    SOLAR_ONLY = "Solar only"
    UNKNOWN = "Unknown / not specified"


class OverallVerdict(StrEnum):
    YES = "YES"
    YES_WITH_CONDITIONS = "YES, WITH CONDITIONS"
    MAYBE = "MAYBE"
    NO = "NO"
    NO_FEASIBLE_PLAN = "NO FEASIBLE PLAN"
    NOT_ENOUGH_INFORMATION = "NOT ENOUGH INFORMATION"


class ComponentStatus(StrEnum):
    YES = "YES"
    YES_WITH_CONDITIONS = "YES, WITH CONDITIONS"
    MAYBE = "MAYBE"
    MARGINAL = "MARGINAL"
    NO = "NO"
    PARTIAL = "PARTIAL"
    NOT_ENOUGH_INFORMATION = "NOT ENOUGH INFORMATION"
    NOT_APPLICABLE = "NOT APPLICABLE"
    SUITABLE = "SUITABLE"
    TOO_SMALL = "TOO SMALL"
    TOO_LARGE = "TOO LARGE"
    UNCERTAIN = "UNCERTAIN"
    MET = "MET"
    NEARLY_MET = "NEARLY MET"
    NOT_MET = "NOT MET"
    PASS = "PASS"
    CLOSE = "CLOSE"
    FAIL = "FAIL"
    GOOD = "GOOD"
    HIGH = "HIGH"
    INCOMPLETE = "INCOMPLETE"
    NOT_PROVIDED = "NOT PROVIDED"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INSUFFICIENT_DATA = "INSUFFICIENT DATA"


@dataclass(frozen=True)
class LossAssumptions:
    tilt_percent: float = 0.0
    orientation_percent: float = 1.0
    shading_percent: float = 3.0
    soiling_percent: float = 2.0
    wiring_percent: float = 2.0
    inverter_percent: float = 4.0
    mismatch_percent: float = 2.0
    availability_percent: float = 1.0
    clipping_percent: float = 0.0

    @property
    def total_percent(self) -> float:
        retained = 1.0
        for value in (
            self.tilt_percent,
            self.orientation_percent,
            self.shading_percent,
            self.soiling_percent,
            self.wiring_percent,
            self.inverter_percent,
            self.mismatch_percent,
            self.availability_percent,
            self.clipping_percent,
        ):
            retained *= 1 - value / 100
        return (1 - retained) * 100


@dataclass(frozen=True)
class ReplacementAssumptions:
    inverter_replacement_year: int = 12
    inverter_replacement_cost_pkr: float = 250_000
    battery_replacement_year: int = 11
    battery_replacement_cost_pkr: float = 0
    battery_replacement_capacity_kwh: float = 0
    battery_replacement_chemistry: str = ""
    battery_replacement_installation_cost_pkr: float = 0
    battery_replacement_disposal_cost_pkr: float = 0
    major_maintenance_year: int = 10
    major_maintenance_cost_pkr: float = 75_000
    replacement_escalation_percent: float = 5.0
    residual_value_pkr: float = 0
    battery_warranty_years: int = 10
    inverter_warranty_years: int = 10
    panel_warranty_years: int = 25


@dataclass(frozen=True)
class FinancingAssumptions:
    purchase_mode: PurchaseMode = PurchaseMode.CASH
    down_payment_pkr: float = 0
    annual_rate_percent: float = 18.0
    term_years: int = 5
    processing_fee_pkr: float = 0
    grace_period_months: int = 0
    balloon_payment_pkr: float = 0


@dataclass(frozen=True)
class ApplianceEntry:
    appliance_id: str
    category: str
    name: str
    quantity: int
    running_power_w_each: float
    starting_power_w_each: float
    hours_per_day: float
    days_per_week: float
    active_months: tuple[int, ...] = tuple(range(1, 13))
    daytime_fraction: float = 0.5
    evening_fraction: float = 0.35
    overnight_fraction: float = 0.15
    simultaneity_group: str | None = None
    maximum_simultaneous_quantity: int | None = None
    included_in_current_use: bool = True
    included_in_future_use: bool = False
    included_in_backup: bool = False
    future_start_year: int | None = None
    backup_priority: str = "Optional"
    notes: str = ""
    # V3.1 quantity contract. ``quantity`` remains the imported/installed
    # quantity for backwards compatibility; current and future energy use the
    # explicit quantities below when supplied.
    current_quantity: int | None = None
    future_additional_quantity: int = 0
    maximum_simultaneous_starting_quantity: int | None = None

    @property
    def effective_current_quantity(self) -> int:
        if self.current_quantity is not None:
            return max(0, self.current_quantity)
        return self.quantity if self.included_in_current_use else 0

    @property
    def effective_future_additional_quantity(self) -> int:
        if self.future_additional_quantity > 0:
            return self.future_additional_quantity
        # Legacy future-only rows remain importable without double-counting a
        # row that was ambiguously checked as both current and future.
        if self.included_in_future_use and not self.included_in_current_use:
            return self.quantity
        return 0


@dataclass(frozen=True)
class LoadProfileSummary:
    connected_load_kw: float
    estimated_maximum_simultaneous_kw: float
    estimated_maximum_surge_kw: float
    average_daily_energy_kwh: float
    monthly_energy_kwh: tuple[float, ...]
    annual_energy_kwh: float
    daytime_energy_fraction: float
    evening_energy_fraction: float
    overnight_energy_fraction: float
    future_connected_load_kw: float
    future_maximum_simultaneous_kw: float
    future_maximum_surge_kw: float
    future_monthly_energy_kwh: tuple[float, ...]
    future_annual_energy_kwh: float
    future_daytime_energy_fraction: float
    future_evening_energy_fraction: float
    future_overnight_energy_fraction: float
    critical_continuous_load_kw: float
    critical_surge_load_kw: float
    future_critical_continuous_load_kw: float
    future_critical_surge_load_kw: float
    source: str
    confidence: str
    inventory_hash: str = ""
    combined_future_connected_load_kw: float = 0.0
    combined_future_maximum_simultaneous_kw: float = 0.0
    combined_future_maximum_surge_kw: float = 0.0
    combined_future_monthly_energy_kwh: tuple[float, ...] = (0.0,) * 12
    combined_future_annual_energy_kwh: float = 0.0
    combined_future_critical_continuous_load_kw: float = 0.0
    combined_future_critical_surge_load_kw: float = 0.0


@dataclass(frozen=True)
class PlanConfig:
    city: str = "Lahore"
    province: str = "Punjab"
    customer_type: CustomerType = CustomerType.HOUSEHOLD
    estimate_mode: EstimateMode = EstimateMode.QUICK
    monthly_consumption_kwh: tuple[float, ...] = (600.0,) * 12
    quick_monthly_consumption_kwh: tuple[float, ...] = (600.0,) * 12
    future_monthly_consumption_kwh: tuple[float, ...] = (0.0,) * 12
    future_load_growth_percent: float = 0.0
    future_additional_consumption_percent: float = 0.0
    appliance_entries: tuple[ApplianceEntry, ...] = ()
    future_load_priority: str = "Informational"
    future_load_start_year: int = 5
    future_connected_load_kw: float = 0.0
    future_maximum_simultaneous_kw: float = 0.0
    future_maximum_surge_kw: float = 0.0
    future_critical_load_kw: float = 0.0
    future_critical_surge_load_kw: float = 0.0
    load_profile_version: str = "load-profile-v1"
    appliance_inventory_hash: str = ""
    detailed_load_confidence: str = "Not applicable"
    load_data_source: str = "Average monthly estimate"
    consumption_growth_percent: float = 0.0
    load_profile: str = "Mixed daytime and evening use"
    custom_direct_use_percent: float = 60.0
    daytime_energy_fraction: float = 0.60
    evening_energy_fraction: float = 0.28
    overnight_energy_fraction: float = 0.12
    future_daytime_energy_fraction: float = 0.60
    future_evening_energy_fraction: float = 0.28
    future_overnight_energy_fraction: float = 0.12
    primary_goal: PrimaryGoal = PrimaryGoal.REDUCE_BILL
    decision_mode: DecisionMode = DecisionMode.RECOMMEND_SYSTEM
    recommend_size: bool = True
    selected_system_size_kw: float = 5.0
    solar_quote_pkr: float = 550_000
    inverter_quote_pkr: float = 0.0
    quote_panel_wattage: float = 550.0
    quote_panel_quantity: int = 9
    quote_included_components: tuple[str, ...] = ()
    quote_panel_brand: str = ""
    quote_inverter_brand: str = ""
    quote_battery_brand: str = ""
    quote_battery_chemistry: str = ""
    quote_panel_warranty_years: int = 25
    quote_inverter_warranty_years: int = 10
    quote_workmanship_warranty_years: int = 0
    quote_after_sales_note: str = ""
    quote_expected_generation_kwh: float = 0.0
    quote_structures_pkr: float = 0.0
    quote_installation_pkr: float = 0.0
    quote_protections_pkr: float = 0.0
    quote_monitoring_pkr: float = 0.0
    quote_taxes_pkr: float = 0.0
    quote_warranty_pkr: float = 0.0
    quote_other_charges_pkr: float = 0.0
    budget_pkr: float = 1_000_000
    current_average_monthly_bill_pkr: float = 33_000.0
    bill_target_mode: BillTargetMode = BillTargetMode.FINANCIALLY_SENSIBLE
    bill_target_requirement_mode: BillTargetRequirementMode = (
        BillTargetRequirementMode.INFORMATIONAL
    )
    target_average_monthly_bill_pkr: float = 20_000.0
    target_bill_reduction_percent: float = 40.0
    maximum_peak_month_bill_pkr: float = 0.0
    # Screening area allowance only; layout, shading and structure remain out of scope.
    roof_area_m2: float = 0
    usable_roof_percent: float = 0.0
    maximum_export_percent: float = 40.0
    battery_required: bool = False
    battery_size_kwh: float = 5.0
    battery_total_cost_pkr: float = 375_000
    battery_efficiency_percent: float = 90.0
    battery_depth_of_discharge_percent: float = 80.0
    battery_reserve_percent: float = 20.0
    battery_maximum_soc_percent: float = 100.0
    battery_minimum_soc_percent: float = 20.0
    battery_cycles_per_year: float = 300.0
    battery_degradation_percent: float = 2.0
    battery_max_discharge_kw: float = 5.0
    inverter_rating_kw: float = 5.0
    # Lifecycle escalation anchor for the supplied category schedules. It is
    # not used as a universal first-year flat rate unless manual override is on.
    import_tariff_pkr_kwh: float = 47.69
    export_rate_pkr_kwh: float = 11.0
    tariff_manual_override: bool = False
    financial_preset: str = "Base"
    analysis_years: int = 15
    discount_rate_percent: float = 10.0
    tariff_escalation_percent: float = 5.0
    export_rate_escalation_percent: float = 0.0
    maintenance_percent: float = 1.0
    maintenance_escalation_percent: float = 5.0
    panel_degradation_percent: float = 0.5
    losses: LossAssumptions = field(default_factory=LossAssumptions)
    replacements: ReplacementAssumptions = field(default_factory=ReplacementAssumptions)
    financing: FinancingAssumptions = field(default_factory=FinancingAssumptions)
    model_version: str = MODEL_VERSION
    calculation_mode: str = CALCULATION_MODE
    battery_purpose: BatteryPurpose = BatteryPurpose.NONE
    dispatch_mode: DispatchMode = DispatchMode.FINANCIAL
    backup_requirement_mode: RequirementMode = RequirementMode.NOT_REQUIRED
    budget_requirement_mode: RequirementMode = RequirementMode.PREFERENCE
    roof_requirement_mode: RequirementMode = RequirementMode.NOT_REQUIRED
    export_requirement_mode: RequirementMode = RequirementMode.PREFERENCE
    grid_import_requirement_mode: RequirementMode = RequirementMode.NOT_REQUIRED
    payback_requirement_mode: RequirementMode = RequirementMode.NOT_REQUIRED
    bill_coverage_requirement_mode: RequirementMode = RequirementMode.NOT_REQUIRED
    minimum_npv_requirement_mode: RequirementMode = RequirementMode.NOT_REQUIRED
    backup_hours_required: float = 4.0
    critical_load_kw: float = 0.8
    critical_surge_load_kw: float = 1.2
    expected_outage_soc_percent: float = 70.0
    minimum_backup_reserve_percent: float = 20.0
    battery_expected_age_years: float = 0.0
    battery_temperature_derating_percent: float = 0.0
    inverter_surge_rating_kw: float = 7.5
    battery_charge_power_kw: float = 5.0
    battery_charge_hours_per_day: float = 6.0
    battery_discharge_hours_per_day: float = 12.0
    maximum_recharge_days: float = 2.0
    grid_connection_limit_kw: float = 0.0
    maximum_grid_import_percent: float = 100.0
    maximum_payback_years: float = 15.0
    minimum_bill_coverage_percent: float = 0.0
    minimum_npv_pkr: float = 0.0
    tariff_mode: TariffMode = TariffMode.FLAT
    tariff_version: str = "tariff-lesco-2026-reference-v3"
    tariff_customer_category: str = "Residential, commercial and industrial screening"
    tariff_utility_area: str = "LESCO service area"
    tariff_effective_date: str = "2026 reference schedule"
    tariff_source_label: str = "GreenInvest 2026 LESCO reference schedule"
    tariff_source_reference: str = (
        "GreenInvest tariff reference for the 2026 calculation"
    )
    tariff_last_updated_date: str = "2026-08-25"
    tariff_confidence: str = "Reference"
    connection_load_kw: float = 5.0
    residential_connection_phase: str = "Single-phase"
    industrial_time_of_use_meter: bool = True
    fixed_monthly_charge_pkr: float = 0.0
    demand_charge_pkr_kw_month: float = 0.0
    baseline_peak_demand_kw: float = 0.0
    post_solar_peak_demand_kw: float = 0.0
    tariff_tiers: tuple[tuple[float, float], ...] = ()
    tou_peak_rate_pkr_kwh: float = 0.0
    tou_offpeak_rate_pkr_kwh: float = 0.0
    tou_peak_energy_share_percent: float = 35.0
    tax_percent: float = 0.0
    monthly_surcharge_pkr: float = 0.0
    minimum_monthly_bill_pkr: float = 0.0
    export_settlement_rule: ExportSettlementRule = (
        ExportSettlementRule.ENERGY_CHARGES_ONLY
    )
    monthly_export_credit_cap_pkr: float = 0.0
    export_credit_carry_forward: bool = False
    export_credit_eligible_components: tuple[str, ...] = ("energy",)
    export_credit_expiry_rule: str = "Expire unused credit at settlement year end"
    export_credit_payout_rule: str = "No cash payout"
    insurance_annual_pkr: float = 0.0
    other_operating_cost_annual_pkr: float = 0.0
    battery_technical_life_years: int = 12
    # Historical plans retain catalogue mode; new guided plans use market average.
    equipment_pricing_mode: str = "catalogue"
    equipment_price_tier: int = 3
    market_snapshot_id: str = ""
    market_panel_id: str = ""
    market_pv_inverter_id: str = ""
    market_hybrid_id: str = ""
    market_battery_id: str = ""
    manual_panel_rate: float = 0.0
    manual_pv_inverter_rate: float = 0.0
    manual_hybrid_rate: float = 0.0
    manual_battery_rate: float = 0.0
    additional_charge_pkr_kwh: float = 0.0
    # Retained only for historical saved-plan import compatibility. Legacy pricing
    # comes exclusively from data/default_costs.csv.
    commercial_solar_cost_per_kw_pkr: float = 0.0
    commercial_battery_cost_per_kwh_pkr: float = 0.0
    battery_fixed_installation_cost_pkr: float = 0.0
    battery_integration_cost_pkr: float = 0.0
    storage_inverter_cost_pkr: float = 0.0
    inverter_upgrade_cost_per_kw_pkr: float = 0.0
    allow_custom_commercial_storage: bool = True
    pv_inverter_rating_kw: float = 0.0
    battery_inverter_continuous_kw: float = 0.0
    battery_inverter_surge_kw: float = 0.0
    backup_circuit_continuous_kw: float = 0.0
    backup_circuit_surge_kw: float = 0.0
    system_architecture: SystemArchitecture = SystemArchitecture.SEPARATE_PV_BATTERY
    architecture_cost_pkr: float = 0.0
    bill_reconciliation_warning_threshold_percent: float = 10.0
    monthly_pv_shares: tuple[float, ...] = ()
    city_pvout_kwh_per_kw_year: float = 1500.0
    city_data_file_sha256: str = ""
    city_profile_source: str = ""
    city_profile_effective_date: str = ""
    city_monthly_profile_confidence: str = "Low"
    grid_emissions_factor_kg_co2e_per_kwh: float = 0.5
    grid_emissions_factor_source: str = "Screening assumption; verify before use"
    grid_emissions_factor_effective_date: str = "2026-07-27"
    grid_emissions_factor_confidence: str = "Low"

    @property
    def annual_consumption_kwh(self) -> float:
        return float(sum(self.monthly_consumption_kwh))

    @property
    def average_monthly_consumption_kwh(self) -> float:
        return self.annual_consumption_kwh / 12

    @property
    def effective_average_bill_target_pkr(self) -> float | None:
        if self.bill_target_mode == BillTargetMode.TARGET_AVERAGE:
            return self.target_average_monthly_bill_pkr
        if self.bill_target_mode == BillTargetMode.REDUCTION_PERCENTAGE:
            retained = 1 - self.target_bill_reduction_percent / 100
            return max(0.0, self.current_average_monthly_bill_pkr * retained)
        return None

    @property
    def effective_peak_bill_target_pkr(self) -> float | None:
        if (
            self.bill_target_mode == BillTargetMode.MAXIMUM_PEAK
            or self.maximum_peak_month_bill_pkr > 0
        ):
            return self.maximum_peak_month_bill_pkr
        return None


@dataclass(frozen=True)
class PlanIdentifiers:
    configuration_hash: str
    plan_family_id: str
    run_id: str
    parent_plan_id: str


@dataclass(frozen=True)
class ValidationMessage:
    code: str
    level: str
    field: str
    message: str
    response: str


@dataclass(frozen=True)
class MonthlyEnergy:
    month: str
    consumption_kwh: float
    generation_kwh: float
    direct_self_use_kwh: float
    solar_to_battery_kwh: float
    battery_to_load_kwh: float
    battery_losses_kwh: float
    export_kwh: float
    grid_import_kwh: float
    curtailed_solar_kwh: float = 0.0
    change_in_stored_energy_kwh: float = 0.0
    outage_unserved_energy_kwh: float = 0.0
    daytime_load_kwh: float = 0.0
    evening_load_kwh: float = 0.0
    overnight_load_kwh: float = 0.0
    daytime_grid_import_kwh: float = 0.0
    evening_grid_import_kwh: float = 0.0
    overnight_grid_import_kwh: float = 0.0
    battery_to_evening_kwh: float = 0.0
    battery_to_overnight_kwh: float = 0.0

    @property
    def load_kwh(self) -> float:
        return self.consumption_kwh

    @property
    def direct_solar_use_kwh(self) -> float:
        return self.direct_self_use_kwh

    @property
    def battery_charge_input_kwh(self) -> float:
        # ``solar_to_battery_kwh`` is stored energy delivered back to load;
        # conversion loss is a separate ledger term. Their sum is the solar
        # energy drawn into the battery path.
        return self.solar_to_battery_kwh + self.battery_losses_kwh


@dataclass(frozen=True)
class AnnualCashflow:
    year: int
    generation_kwh: float
    direct_self_use_kwh: float
    battery_to_load_kwh: float
    battery_losses_kwh: float
    export_kwh: float
    grid_import_kwh: float
    self_consumption_savings_pkr: float
    export_credit_pkr: float
    maintenance_pkr: float
    replacement_pkr: float
    gross_benefit_pkr: float
    net_benefit_pkr: float
    discounted_net_benefit_pkr: float
    bill_before_solar_pkr: float = 0.0
    bill_after_solar_pkr: float = 0.0
    grid_import_cost_pkr: float = 0.0
    avoided_grid_purchase_pkr: float = 0.0
    fixed_demand_tax_surcharge_pkr: float = 0.0
    insurance_pkr: float = 0.0
    other_operating_cost_pkr: float = 0.0
    residual_value_pkr: float = 0.0
    investment_cashflow_pkr: float = 0.0
    consumption_kwh: float = 0.0
    solar_to_battery_kwh: float = 0.0
    curtailed_solar_kwh: float = 0.0
    conversion_losses_kwh: float = 0.0


@dataclass(frozen=True)
class MonthlyBillLedger:
    month: str
    load_kwh: float
    grid_import_kwh: float
    exported_kwh: float
    baseline_energy_charge_pkr: float
    grid_import_energy_charge_pkr: float
    avoided_grid_purchase_pkr: float
    fixed_charge_before_pkr: float
    fixed_charge_after_pkr: float
    demand_charge_before_pkr: float
    demand_charge_after_pkr: float
    tax_before_pkr: float
    tax_after_pkr: float
    surcharge_before_pkr: float
    surcharge_after_pkr: float
    eligible_export_credit_pkr: float
    curtailed_export_credit_pkr: float
    bill_before_solar_pkr: float
    bill_after_solar_pkr: float
    gross_bill_reduction_pkr: float
    generated_export_credit_pkr: float = 0.0
    available_carried_credit_pkr: float = 0.0
    applied_export_credit_pkr: float = 0.0
    expired_export_credit_pkr: float = 0.0
    remaining_credit_bank_pkr: float = 0.0
    minimum_bill_adjustment_pkr: float = 0.0


@dataclass(frozen=True)
class BillingResult:
    monthly: tuple[MonthlyBillLedger, ...]
    grid_import_cost_pkr: float
    avoided_grid_purchase_pkr: float
    export_credit_pkr: float
    bill_before_solar_pkr: float
    bill_after_solar_pkr: float
    gross_bill_reduction_pkr: float
    fixed_charges_before_pkr: float
    fixed_charges_after_pkr: float
    demand_charges_before_pkr: float
    demand_charges_after_pkr: float
    taxes_before_pkr: float
    taxes_after_pkr: float
    surcharges_before_pkr: float
    surcharges_after_pkr: float
    tariff_version: str
    settlement_rule: str
    generated_export_credit_pkr: float = 0.0
    applied_export_credit_pkr: float = 0.0
    expired_export_credit_pkr: float = 0.0
    remaining_credit_bank_pkr: float = 0.0


@dataclass(frozen=True)
class FinancingResult:
    amount_financed_pkr: float
    monthly_instalment_pkr: float
    total_financing_cost_pkr: float
    first_year_net_monthly_impact_pkr: float
    debt_service_coverage: float | None
    financed_npv_pkr: float
    immediate_down_payment_pkr: float = 0.0
    processing_fee_pkr: float = 0.0
    grace_period_interest_pkr: float = 0.0
    balloon_payment_pkr: float = 0.0
    first_year_total_cash_outflow_pkr: float = 0.0
    ongoing_annual_outflow_pkr: float = 0.0


@dataclass(frozen=True)
class PlanResult:
    identifiers: PlanIdentifiers
    configuration: PlanConfig
    system_size_kw: float
    solar_cost_pkr: float
    battery_size_kwh: float
    battery_cost_pkr: float
    upfront_cost_pkr: float
    raw_pvout_kwh_per_kw_year: float
    delivered_yield_kwh_per_kw_year: float
    total_system_loss_percent: float
    monthly_energy: tuple[MonthlyEnergy, ...]
    annual_cashflows: tuple[AnnualCashflow, ...]
    first_year_generation_kwh: float
    first_year_direct_self_use_kwh: float
    first_year_battery_to_load_kwh: float
    first_year_battery_losses_kwh: float
    first_year_export_kwh: float
    first_year_grid_import_kwh: float
    first_year_bill_before_pkr: float
    first_year_bill_after_pkr: float
    first_year_bill_savings_pkr: float
    export_dependence_percent: float
    bill_coverage_percent: float
    simple_payback_years: float
    discounted_payback_years: float
    cash_npv_pkr: float
    nominal_net_savings_pkr: float
    irr_percent: float | None
    replacement_total_pkr: float
    financing: FinancingResult
    operational_carbon_self_use_tonnes: float
    operational_carbon_export_tonnes: float
    warnings: tuple[ValidationMessage, ...] = ()
    billing: BillingResult | None = None
    self_consumption_ratio_percent: float = 0.0
    solar_fraction_percent: float = 0.0
    grid_dependence_percent: float = 100.0
    export_share_percent: float = 0.0
    bill_offset_percent: float = 0.0
    first_year_net_energy_benefit_pkr: float = 0.0
    inverter_rating_kw: float = 0.0
    inverter_surge_rating_kw: float = 0.0
    battery_usable_capacity_kwh: float = 0.0
    confidence_level: str = "Low"
    pv_inverter_rating_kw: float = 0.0
    battery_inverter_continuous_kw: float = 0.0
    battery_inverter_surge_kw: float = 0.0
    backup_circuit_continuous_kw: float = 0.0
    backup_circuit_surge_kw: float = 0.0
    system_architecture: SystemArchitecture = SystemArchitecture.SEPARATE_PV_BATTERY
    architecture_cost_pkr: float = 0.0
    dc_ac_ratio: float = 0.0
    pv_clipping_loss_kwh: float = 0.0
    battery_nominal_capacity_kwh: float = 0.0
    battery_everyday_usable_capacity_kwh: float = 0.0
    battery_reserved_backup_capacity_kwh: float = 0.0
    battery_outage_start_available_kwh: float = 0.0
    irr_is_ambiguous: bool = False
    irr_warning: str = ""


@dataclass(frozen=True)
class SizingRecommendation:
    selected: PlanResult | None
    recommended: PlanResult | None
    objective: PrimaryGoal
    load_matched_size_kw: float
    budget_matched_size_kw: float
    fastest_payback_size_kw: float
    highest_npv_size_kw: float
    lowest_export_size_kw: float
    roof_constrained_size_kw: float | None
    budget_constrained_size_kw: float | None
    explanation: str
    candidate_count: int
    raw_load_matched_size_kw: float = 0.0
    catalogue_maximum_size_kw: float = 0.0
    catalogue_limited: bool = False
    grid_constrained_size_kw: float | None = None
    candidate_limit_message: str = ""
    future_ready_size_kw: float | None = None
    raw_future_ready_size_kw: float | None = None
    future_load_priority: str = "Informational"
    # Enhanced sizing recommendation fields
    export_heavy_alternative_kw: float | None = None
    export_heavy_generation_ratio: float | None = None
    export_heavy_export_share_percent: float | None = None
    export_heavy_export_kwh: float | None = None
    export_heavy_export_credit_pkr: float | None = None
    export_heavy_npv_pkr: float | None = None
    export_heavy_reduced_export_npv_pkr: float | None = None
    export_heavy_zero_export_npv_pkr: float | None = None
    export_heavy_pricing_confidence: str | None = None
    quotation_sizes_kw: tuple[float, ...] = ()
    primary_objective_label: str = ""
    sizing_category: str = "consumption_matched"
    primary_generation_ratio: float = 0.0
    primary_export_share_percent: float = 0.0
    primary_grid_dependence_percent: float = 0.0
    conservative_alternative_kw: float | None = None
    balanced_alternative_kw: float | None = None
    primary_is_export_heavy_alternative: bool = False


@dataclass(frozen=True)
class ComponentVerdict:
    key: str
    label: str
    status: ComponentStatus
    meaning: str
    evidence: str
    action: str
    changes_verdict: str


@dataclass(frozen=True)
class SolarDecision:
    status: DecisionStatus
    headline: str
    explanation: str
    recommended_size_kw: float | None
    recommended_range_kw: tuple[float, float] | None
    action: str
    evidence: list[str]
    confidence: str
    quotation_sizes_kw: tuple[float, ...] = ()


@dataclass(frozen=True)
class BatteryFinancialDecision:
    status: DecisionStatus
    headline: str
    explanation: str
    recommended_capacity_kwh: float | None
    action: str
    evidence: list[str]
    confidence: str


@dataclass(frozen=True)
class BackupDecision:
    status: DecisionStatus
    headline: str
    explanation: str
    target_hours: float
    achievable_hours: float
    required_capacity_kwh: float
    recommended_capacity_kwh: float | None
    budget_gap_pkr: float | None
    action: str
    evidence: list[str]


@dataclass(frozen=True)
class BillTargetDecision:
    status: DecisionStatus
    target_monthly_bill_pkr: float | None
    estimated_monthly_bill_pkr: float
    gap_pkr: float | None
    action: str


@dataclass(frozen=True)
class QuoteDecision:
    status: DecisionStatus
    headline: str
    explanation: str
    action: str


@dataclass(frozen=True)
class OverallConsumerDecision:
    status: OverallDecisionStatus
    headline: str
    recommended_action: str
    recommended_plan: PlanResult | None
    solar_decision: SolarDecision
    battery_financial_decision: BatteryFinancialDecision
    backup_decision: BackupDecision
    bill_target_decision: BillTargetDecision
    quote_decision: QuoteDecision
    conditions: list[str]
    next_steps: list[str]


@dataclass(frozen=True)
class DecisionResult:
    overall_verdict: OverallVerdict
    decision_code: str
    headline: str
    recommended_action: str
    recommended_configuration: str
    financial_summary: str
    main_reasons: list[str]
    main_risks: list[str]
    recommended_actions: list[str]
    confidence_level: str
    confidence_reasons: list[str]
    individual_verdicts: tuple[ComponentVerdict, ...]
    recommended_plan: PlanResult | None
    consumer_decision: OverallConsumerDecision | None = None


@dataclass(frozen=True)
class DecisionEvidence:
    rule_code: str
    component: str
    status: str
    metric_name: str
    metric_value: float | str | None
    threshold: float | str | None
    explanation: str
    source_plan_role: str
    confidence: str


@dataclass(frozen=True)
class ConfidenceDimension:
    name: str
    level: str
    reason: str
    improvement: str


@dataclass(frozen=True)
class ConfidenceResult:
    load_data: ConfidenceDimension
    solar_resource: ConfidenceDimension
    tariff: ConfidenceDimension
    equipment_cost: ConfidenceDimension
    battery_model: ConfidenceDimension
    backup_model: ConfidenceDimension
    overall: ConfidenceDimension
    monthly_solar_profile: ConfidenceDimension | None = None
    dispatch: ConfidenceDimension | None = None
    financial_assumptions: ConfidenceDimension | None = None


@dataclass(frozen=True)
class RiskItem:
    category: str
    status: str
    metric: str
    issue: str
    why_it_matters: str
    response: str
    affected_result: str = ""
    approximate_impact: str = ""


@dataclass(frozen=True)
class ConstraintResult:
    backup_hours_met: bool
    battery_energy_met: bool
    inverter_continuous_power_met: bool
    inverter_surge_power_met: bool
    battery_discharge_power_met: bool
    approximate_daily_recharge_met: bool
    roof_limit_met: bool
    budget_limit_met: bool
    grid_connection_limit_met: bool
    export_limit_met: bool
    minimum_bill_coverage_met: bool
    payback_limit_met: bool
    minimum_npv_met: bool = True
    grid_import_limit_met: bool = True
    average_bill_target_met: bool = True
    peak_bill_target_met: bool = True
    bill_target_met: bool = True
    future_inverter_continuous_met: bool = True
    future_inverter_surge_met: bool = True
    future_battery_inverter_continuous_met: bool = True
    future_battery_inverter_surge_met: bool = True
    future_annual_energy_met: bool = True


@dataclass(frozen=True)
class BackupCase:
    label: str
    starting_soc_percent: float
    available_delivered_energy_kwh: float
    estimated_hours: float
    shortfall_hours: float


@dataclass(frozen=True, slots=True)
class CandidateEvaluation:
    plan: PlanResult
    backup: BackupResult
    constraints: ConstraintResult
    failed_mandatory_constraints: tuple[str, ...]
    all_mandatory_constraints_met: bool
    confidence_level: str
    cost_basis: str
    catalogue_supported: bool
    price_source: PriceSource = PriceSource.UNPRICED
    price_version: str = ""
    price_confidence: str = "Low"
    priced: bool = True
    price_evidence: tuple[Any, ...] = ()


@dataclass(frozen=True, slots=True)
class CandidateSummary:
    configuration_hash: str
    solar_kw: float
    battery_kwh: float
    search_inverter_kw: float
    pv_inverter_kw: float
    battery_inverter_kw: float
    battery_inverter_surge_kw: float
    architecture: str
    chemistry: str
    upfront_cost_pkr: float
    average_bill_pkr: float
    peak_bill_pkr: float
    peak_month: str | None
    npv_pkr: float
    payback_years: float | None
    first_year_bill_savings_pkr: float
    first_year_generation_kwh: float
    first_year_export_kwh: float
    export_percent: float
    grid_import_percent: float
    backup_hours: float
    mandatory_met: bool
    failed_mandatory_constraints: tuple[str, ...]
    failed_preference_constraints: tuple[str, ...]
    preference_score: float
    objective_value: float
    objective_key: tuple[float, ...]
    primary_ranking_key: tuple[float, ...]
    closest_ranking_key: tuple[float, ...]
    normalized_violation_total: float
    normalized_violation_maximum: float
    priced: bool
    catalogue_supported: bool
    price_confidence: str
    budget_limit_met: bool
    bill_target_met: bool
    backup_compliant: bool
    future_ready: bool


@dataclass(frozen=True, slots=True)
class CandidateCounts:
    solar_sizes_generated: int = 0
    battery_sizes_generated: int = 0
    inverter_sizes_generated: int = 0
    naive_combinations: int = 0
    generated_candidates: int = 0
    duplicate_candidates: int = 0
    unpriced_candidates: int = 0
    physically_impossible_candidates: int = 0
    mandatory_budget_impossible_candidates: int = 0
    safely_screened_out: int = 0
    boundary_candidates_evaluated: int = 0
    safely_pruned: int = 0
    physically_eligible: int = 0
    priced_candidates: int = 0
    budget_eligible: int = 0
    fully_evaluated: int = 0
    fully_compliant: int = 0
    exact_duplicates_removed: int = 0
    mathematically_dominated: int = 0
    stage_one_rejected: int = 0
    compact_summaries_retained: int = 0
    full_evaluations_retained: int = 0


@dataclass(frozen=True)
class BillTargetResult:
    mode: BillTargetMode
    requirement_mode: BillTargetRequirementMode
    current_average_bill_pkr: float
    ledger_average_bill_before_pkr: float
    target_average_bill_pkr: float | None
    target_peak_bill_pkr: float | None
    target_metric: str | None
    target_bill_pkr: float | None
    evaluated_bill_pkr: float
    bill_target_gap_pkr: float
    peak_month: str | None
    actual_average_bill_pkr: float
    actual_peak_bill_pkr: float
    average_gap_pkr: float
    peak_gap_pkr: float
    average_target_met: bool | None
    peak_target_met: bool | None
    target_met: bool | None
    best_achievable_average_within_budget_pkr: float | None
    best_achievable_peak_within_budget_pkr: float | None
    best_achievable_peak_month: str | None
    additional_budget_needed_pkr: float | None
    target_solar_size_kw: float | None
    target_roof_area_m2: float | None
    battery_impact: str
    shortfall_message: str
    evaluation_role: str = "primary recommendation"
    evaluation_configuration_hash: str = ""


@dataclass(frozen=True)
class BillReconciliationResult:
    actual_bill_entered_pkr: float
    model_reconstructed_bill_pkr: float
    bill_reconstruction_gap_pkr: float
    bill_reconstruction_gap_percent: float
    warning_threshold_percent: float
    material_gap: bool
    warning: str
    likely_missing_effects: tuple[str, ...]
    financial_confidence: str


@dataclass(frozen=True)
class BackupAlternative:
    target_hours: float
    critical_load_kw: float
    nominal_battery_required_kwh: float
    usable_battery_energy_kwh: float
    battery_inverter_continuous_kw: float
    battery_inverter_surge_kw: float
    expected_solar_recharge_days: float | None
    estimated_project_cost_pkr: float
    additional_cost_over_solar_only_pkr: float
    within_budget: bool
    confidence: str
    load_plan_label: str
    appliances_to_remove: str


@dataclass
class RecommendationBundle:
    selected_plan: PlanResult | None
    financial_plan: PlanResult | None
    backup_compliant_plan: PlanResult | None
    combined_plan: PlanResult | None
    alternative_plans: list[PlanResult]
    conflict_messages: list[str]
    no_solution_reason: str | None
    mandatory_requirements_active: bool = False
    mandatory_compliant_plan: PlanResult | None = None
    closest_non_compliant_plan: PlanResult | None = None
    lowest_bill_plan: PlanResult | None = None
    lowest_peak_bill_plan: PlanResult | None = None
    cheapest_bill_target_plan: PlanResult | None = None
    additional_budget_required_pkr: float | None = None
    preferences_active: bool = False
    preferences_met_by_primary: bool = True
    preference_tradeoff_required: bool = False
    unmet_primary_preferences: tuple[str, ...] = ()
    closest_normalized_violation_total: float | None = None
    closest_normalized_violation_maximum: float | None = None


@dataclass(frozen=True)
class AnalysisBundle:
    config: PlanConfig
    selected: PlanResult | None
    solar_only: PlanResult | None
    selected_with_battery: PlanResult | None
    sizing: SizingRecommendation
    decision: DecisionResult
    risks: tuple[RiskItem, ...]
    validation: tuple[ValidationMessage, ...]
    recommendations: RecommendationBundle | None = None
    selected_evaluation: CandidateEvaluation | None = None
    candidate_summaries: tuple[CandidateSummary, ...] = ()
    retained_evaluations: tuple[CandidateEvaluation, ...] = ()
    confidence: ConfidenceResult | None = None
    candidate_counts: CandidateCounts = field(default_factory=CandidateCounts)
    bill_target: BillTargetResult | None = None
    quote_assessment: InstallerQuoteAssessment | None = None
    bill_reconciliation: BillReconciliationResult | None = None
    backup_ladder: tuple[BackupAlternative, ...] = ()
    cost_catalogue_metadata: Any | None = None
    load_profile_summary: LoadProfileSummary | None = None
    decision_evidence: tuple[DecisionEvidence, ...] = ()
    future_ready_plan: PlanResult | None = None
    plan_contract: AuthoritativePlanContract | None = None
    future_strategies: tuple[FutureLoadStrategy, ...] = ()
    city_data_file_sha256: str = ""


@dataclass(frozen=True)
class BackupInputs:
    essential_load_watts: float = 800
    required_hours: float = 4
    inverter_rating_kw: float = 5
    battery_size_kwh: float = 5
    usable_depth_percent: float = 80
    reserve_percent: float = 20
    efficiency_percent: float = 90
    maximum_discharge_kw: float = 5
    available_solar_recharge_kw: float = 2
    surge_load_watts: float = 1_200
    inverter_surge_rating_kw: float = 7.5
    expected_soc_percent: float = 70
    battery_degradation_percent: float = 0
    temperature_derating_percent: float = 0
    daytime_competing_load_kw: float = 0
    battery_charge_power_kw: float = 5
    worst_month_daily_solar_surplus_kwh: float = 0
    maximum_recharge_days: float = 2
    maximum_soc_percent: float = 100.0
    minimum_soc_percent: float = 20.0


@dataclass(frozen=True)
class CriticalAppliance:
    name: str
    quantity: int
    running_watts: float
    surge_watts: float
    simultaneous_use_percent: float = 100.0
    required_hours: float = 4.0
    mandatory: bool = True


@dataclass(frozen=True)
class BackupResult:
    estimated_backup_hours: float
    required_battery_capacity_kwh: float
    minimum_inverter_kw: float
    inverter_power_sufficient: bool
    battery_power_sufficient: bool
    battery_energy_sufficient: bool
    estimated_solar_recharge_hours: float | None
    verdict: str
    minimum_inverter_surge_kw: float = 0.0
    inverter_surge_sufficient: bool = True
    backup_shortfall_hours: float = 0.0
    required_delivered_energy_kwh: float = 0.0
    minimum_usable_battery_kwh: float = 0.0
    selected_usable_battery_kwh: float = 0.0
    outage_unserved_energy_kwh: float = 0.0
    full_charge_case: BackupCase | None = None
    expected_soc_case: BackupCase | None = None
    reserved_case: BackupCase | None = None
    degraded_case: BackupCase | None = None
    estimated_recharge_days: float | None = None
    approximate_daily_recharge_met: bool = False
    consecutive_outage_capability: str = "Not evaluated"
    nominal_capacity_kwh: float = 0.0
    everyday_usable_capacity_kwh: float = 0.0
    reserved_backup_capacity_kwh: float = 0.0
    outage_start_available_capacity_kwh: float = 0.0


@dataclass(frozen=True)
class FutureLoadStrategy:
    strategy_code: str
    label: str
    plan: PlanResult | None
    start_year: int
    incremental_upfront_cost_pkr: float
    foregone_value_before_start_pkr: float
    discounted_later_expansion_cost_pkr: float
    npv_pkr: float
    satisfies_future_power: bool
    explanation: str


@dataclass(frozen=True)
class AuthoritativePlanContract:
    input_configuration: PlanConfig
    optimizer_seed_plan: PlanResult
    primary_recommended_plan: PlanResult | None
    primary_display_plan: PlanResult | None
    exact_quote_plan: PlanResult | None
    mandatory_compliant_plan: PlanResult | None
    closest_non_compliant_plan: PlanResult | None
    financial_plan: PlanResult | None
    backup_compliant_plan: PlanResult | None
    future_ready_plan: PlanResult | None
    export_heavy_alternative: PlanResult | None
    display_mode: str
    status: str
    # Compatibility aliases retained for existing saved sessions and callers.
    selected_quote_plan: PlanResult | None
    backup_compliant_alternative: PlanResult | None
    future_ready_alternative: PlanResult | None
    # Evaluations are the authority for every normal consumer-facing output.
    # Plans above are retained as explicit identities and compatibility fields.
    primary_evaluation: CandidateEvaluation | None
    closest_non_compliant_evaluation: CandidateEvaluation | None
    exact_quote_evaluation: CandidateEvaluation | None


@dataclass(frozen=True, slots=True)
class SavedPlanSnapshot:
    exact_evaluation: CandidateEvaluation | None
    recommendations: RecommendationBundle | None
    decision: DecisionResult
    sizing: SizingRecommendation
    solar_only_counterfactual: PlanResult | None
    battery_counterfactual: PlanResult | None
    risks: tuple[RiskItem, ...]
    validation: tuple[ValidationMessage, ...]
    confidence: ConfidenceResult | None
    bill_target: BillTargetResult | None
    quote_assessment: InstallerQuoteAssessment | None
    bill_reconciliation: BillReconciliationResult | None
    backup_ladder: tuple[BackupAlternative, ...]
    cost_catalogue_metadata: Any | None
    load_profile_summary: LoadProfileSummary | None
    decision_evidence: tuple[DecisionEvidence, ...]
    future_ready_plan: PlanResult | None
    future_strategies: tuple[FutureLoadStrategy, ...]
    city_data_file_sha256: str


@dataclass(frozen=True, slots=True)
class SavedExactPlan:
    name: str
    kind: SavedPlanKind
    exact_configuration: PlanConfig
    exact_plan: PlanResult
    snapshot: SavedPlanSnapshot
    saved_at: str
    calculation_timestamp: str
    model_version: str
    result_schema_version: str
    catalogue_file_sha256: str
    catalogue_active_records_sha256: str
    tariff_version: str
    load_profile_hash: str
    calculation_identity: str

    @property
    def bundle(self) -> AnalysisBundle:
        """Build a non-retained compatibility view for legacy callers."""
        from greeninvest.services.saved_plan_service import (
            analysis_bundle_from_saved_plan,
        )

        return analysis_bundle_from_saved_plan(self)


@dataclass(frozen=True)
class IncrementalBatteryFinance:
    incremental_npv_pkr: float
    incremental_irr_percent: float | None
    simple_incremental_payback_years: float
    discounted_incremental_payback_years: float
    break_even_purchase_price_pkr: float
    lifetime_shifted_energy_kwh: float
    purchase_cost_per_shifted_kwh_pkr: float
    incremental_npv_ratio: float = 0.0
    equivalent_full_cycles_first_year: float = 0.0
    remaining_value_at_project_end_pkr: float = 0.0


@dataclass(frozen=True)
class LevelisedStorageCost:
    lcos_pkr_per_delivered_kwh: float
    discounted_cost_pkr: float
    discounted_delivered_energy_kwh: float
    initial_storage_cost_pkr: float
    replacement_cost_pkr: float
    financing_cost_pkr: float
    charging_opportunity_cost_pkr: float
    maintenance_cost_pkr: float
    residual_value_pkr: float
    definition: str


@dataclass(frozen=True)
class QuoteInput:
    total_quote_pkr: float
    system_size_kw: float
    panel_wattage: float
    panel_quantity: int
    inverter_rating_kw: float
    battery_size_kwh: float
    battery_cost_pkr: float
    included_components: tuple[str, ...]
    panel_warranty_years: int
    inverter_warranty_years: int
    workmanship_warranty_years: int
    panel_brand: str = ""
    inverter_brand: str = ""
    battery_brand: str = ""
    battery_chemistry: str = ""
    after_sales_note: str = ""
    inverter_cost_pkr: float = 0.0
    expected_generation_kwh: float = 0.0
    structures_pkr: float = 0.0
    installation_pkr: float = 0.0
    protections_pkr: float = 0.0
    monitoring_pkr: float = 0.0
    taxes_pkr: float = 0.0
    warranty_pkr: float = 0.0
    other_charges_pkr: float = 0.0
    pv_inverter_rating_kw: float = 0.0
    battery_inverter_continuous_kw: float = 0.0
    battery_inverter_surge_kw: float = 0.0
    system_architecture: SystemArchitecture = SystemArchitecture.UNKNOWN


@dataclass(frozen=True)
class QuoteCheckResult:
    quoted_dc_capacity_kw: float
    capacity_difference_percent: float
    cost_per_watt_pkr: float
    battery_cost_per_usable_kwh_pkr: float | None
    missing_components: tuple[str, ...]
    completeness_label: str
    warnings: tuple[str, ...]


class InstallerQuoteIssue(StrEnum):
    APPROPRIATE = "appropriate"
    OVERSIZED = "oversized"
    UNDERSIZED = "undersized"
    TOO_EXPENSIVE = "too expensive"
    INCOMPLETE = "incomplete"
    FINANCIALLY_WEAK = "financially weak"
    BACKUP_INADEQUATE = "backup-inadequate"
    REQUIRES_MORE_INFORMATION = "requires more information"


@dataclass(frozen=True)
class InstallerQuoteAssessment:
    arithmetic: QuoteCheckResult
    issues: tuple[InstallerQuoteIssue, ...]
    quote_total_pkr: float
    recommended_total_pkr: float | None
    quoted_solar_size_kw: float
    recommended_solar_size_kw: float | None
    quoted_battery_size_kwh: float
    recommended_battery_size_kwh: float | None
    quoted_inverter_size_kw: float
    recommended_inverter_size_kw: float | None
    size_difference_percent: float | None
    price_difference_pkr: float | None
    expected_generation_difference_percent: float | None
    status: ComponentStatus
    summary: str
    recommended_action: str
    quoted_pv_inverter_size_kw: float = 0.0
    quoted_battery_inverter_size_kw: float = 0.0
    quoted_architecture: SystemArchitecture = SystemArchitecture.UNKNOWN


def default_monthly_values(value: float = 600.0) -> tuple[float, ...]:
    return tuple(value for _ in MONTH_NAMES)


JsonValue = str | int | float | bool | None | list[Any] | dict[str, Any]
