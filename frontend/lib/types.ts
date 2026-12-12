export type Journey = "recommend" | "quote";

export type City = { city: string; province: string };

export type TariffSlab = {
  lower_kwh: number;
  upper_kwh: number | null;
  label: string;
  base_rate_pkr_kwh: number;
};

export type LoadTariff = {
  label: string;
  upper_load_kw: number | null;
  regular_rate_pkr_kwh: number | null;
  peak_rate_pkr_kwh: number | null;
  offpeak_rate_pkr_kwh: number | null;
  fixed_charge_pkr_kw_month: number;
};

export type Meta = {
  application_version: string;
  model_version: string;
  calculation_mode: "background" | "synchronous";
  cities: City[];
  defaults: Record<string, unknown>;
  seasonal_profiles: Record<string, number[]>;
  tariff: {
    version: string;
    official: boolean;
    effective_date: string;
    residential: {
      calculation: string;
      bands: TariffSlab[];
      fixed_charges_pkr_month: Record<string, number>;
    };
    commercial: LoadTariff[];
    industrial: LoadTariff[];
    additional_charges_notice: string;
  };
};

export type CalculationInput = {
  estimate_mode: "Quick estimate" | "Detailed appliance analysis";
  appliance_entries: import("./household").Appliance[];
  equipment_pricing_mode: "catalogue" | "average" | "tier" | "components";
  equipment_price_tier: number;
  market_snapshot_id: string;
  market_panel_id: string;
  market_pv_inverter_id: string;
  market_hybrid_id: string;
  market_battery_id: string;
  manual_panel_rate: number;
  manual_pv_inverter_rate: number;
  manual_hybrid_rate: number;
  manual_battery_rate: number;
  additional_charge_pkr_kwh: number;
  minimum_monthly_bill_pkr: number;
  city: string;
  customer_type: string;
  primary_goal: string;
  decision_mode: string;
  monthly_consumption_kwh: number[];
  quick_monthly_consumption_kwh: number[];
  current_average_monthly_bill_pkr: number;
  bill_target_mode: string;
  bill_target_requirement_mode: string;
  target_average_monthly_bill_pkr: number;
  target_bill_reduction_percent: number;
  maximum_peak_month_bill_pkr: number;
  budget_pkr: number;
  budget_requirement_mode: string;
  roof_area_m2: number;
  usable_roof_percent: number;
  roof_requirement_mode: string;
  maximum_export_percent: number;
  battery_required: boolean;
  battery_purpose: string;
  backup_requirement_mode: string;
  backup_hours_required: number;
  critical_load_kw: number;
  critical_surge_load_kw: number;
  selected_system_size_kw: number;
  solar_quote_pkr: number;
  inverter_rating_kw: number;
  battery_size_kwh: number;
  battery_total_cost_pkr: number;
  quote_panel_wattage: number;
  quote_panel_quantity: number;
  quote_panel_brand: string;
  quote_inverter_brand: string;
  quote_battery_brand: string;
  quote_battery_chemistry: string;
  quote_included_components: string[];
  import_tariff_pkr_kwh: number;
  export_rate_pkr_kwh: number;
  tariff_manual_override: boolean;
  connection_load_kw: number;
  residential_connection_phase: string;
  industrial_time_of_use_meter: boolean;
  fixed_monthly_charge_pkr: number;
  tax_percent: number;
  monthly_surcharge_pkr: number;
  analysis_years: number;
  discount_rate_percent: number;
  tariff_escalation_percent: number;
  maintenance_percent: number;
  future_additional_consumption_percent: number;
};

export type CatalogueInverterSelection = {
  role: string;
  product_name: string;
  capacity_kw: number;
  unit_capacity_kw: number | null;
  units: number | null;
  source_url: string | null;
  extrapolated: boolean;
  explanation: string;
  pricing_basis: string;
};

export type InverterSizingEvidence = {
  equipment?: CatalogueInverterSelection[];
  solar_dc_kw: number;
  pv_inverter_ac_kw: number;
  dc_ac_ratio: number | null;
  status: string;
  explanation: string;
  shared_hybrid_output: boolean;
  backup_required_continuous_kw: number | null;
  backup_required_surge_kw: number | null;
  backup_continuous_met: boolean | null;
  backup_surge_met: boolean | null;
  compatibility_verified: boolean;
  datasheet_checks: string[];
  clipping_note: string;
};

export type PlanSummary = {
  configuration_hash: string;
  system_size_kw: number;
  battery_size_kwh: number;
  inverter_rating_kw?: number;
  pv_inverter_rating_kw: number;
  battery_inverter_continuous_kw: number;
  battery_inverter_surge_kw: number;
  system_architecture: string;
  inverter_sizing?: InverterSizingEvidence;
  upfront_cost_pkr: number;
  bill_after_solar_pkr?: number;
  cash_npv_pkr: number;
  simple_payback_years: number | null;
  solar_fraction_percent?: number;
  grid_dependence_percent?: number;
  export_share_percent?: number;
};

export type BatteryScreeningCase = {
  label: string;
  starting_soc_percent: number;
  available_delivered_energy_kwh: number;
  estimated_hours: number;
  shortfall_hours: number;
};

export type BatteryAnalysis = {
  evaluation_role: string;
  formula: {
    critical_load_kw: number;
    target_hours: number;
    required_delivered_energy_kwh: number;
    efficiency_percent: number;
    temperature_derating_percent: number;
    minimum_soc_percent: number;
    maximum_soc_percent: number;
    expected_outage_soc_percent: number;
    reserve_percent: number;
    outage_soc_window_percent: number;
    everyday_soc_window_percent: number;
    minimum_usable_battery_kwh: number;
    required_nominal_battery_kwh: number;
    practical_capacity_lower_kwh: number;
    practical_capacity_upper_kwh: number;
  };
  backup: {
    estimated_backup_hours: number;
    required_battery_capacity_kwh: number;
    backup_shortfall_hours: number;
    required_delivered_energy_kwh: number;
    minimum_usable_battery_kwh: number;
    selected_usable_battery_kwh: number;
    outage_unserved_energy_kwh: number;
    nominal_capacity_kwh: number;
    everyday_usable_capacity_kwh: number;
    reserved_backup_capacity_kwh: number;
    outage_start_available_capacity_kwh: number;
    estimated_solar_recharge_hours: number | null;
    estimated_recharge_days: number | null;
    approximate_daily_recharge_met: boolean;
    consecutive_outage_capability: string;
    verdict: string;
    full_charge_case: BatteryScreeningCase | null;
    expected_soc_case: BatteryScreeningCase | null;
    reserved_case: BatteryScreeningCase | null;
    degraded_case: BatteryScreeningCase | null;
  };
  power_checks: {
    critical_continuous_load_kw: number;
    critical_surge_load_kw: number;
    minimum_inverter_continuous_kw: number;
    minimum_inverter_surge_kw: number;
    selected_inverter_continuous_kw: number;
    selected_inverter_surge_kw: number;
    battery_max_discharge_kw: number;
    continuous_power_pass: boolean;
    surge_power_pass: boolean;
    battery_discharge_pass: boolean;
    battery_energy_pass: boolean;
  };
  recharge: {
    estimated_solar_recharge_hours: number | null;
    estimated_recharge_days: number | null;
    maximum_recharge_days: number;
    battery_charge_power_kw: number;
    weak_month_daily_solar_surplus_kwh: number | null;
    recharge_pass: boolean;
    consecutive_outage_capability: string;
  };
  solar_only_plan: PlanSummary | null;
  with_battery_plan: PlanSummary | null;
  incremental_finance: {
    incremental_npv_pkr: number;
    incremental_irr_percent: number | null;
    simple_incremental_payback_years: number | null;
    discounted_incremental_payback_years: number | null;
    break_even_purchase_price_pkr: number;
    lifetime_shifted_energy_kwh: number;
    purchase_cost_per_shifted_kwh_pkr: number | null;
    incremental_npv_ratio: number;
    equivalent_full_cycles_first_year: number;
    remaining_value_at_project_end_pkr: number;
  } | null;
  lcos: {
    lcos_pkr_per_delivered_kwh: number | null;
    discounted_cost_pkr: number;
    discounted_delivered_energy_kwh: number;
    initial_storage_cost_pkr: number;
    replacement_cost_pkr: number;
    financing_cost_pkr: number;
    charging_opportunity_cost_pkr: number;
    maintenance_cost_pkr: number;
    residual_value_pkr: number;
    definition: string;
  } | null;
  export_impact: {
    solar_only_export_share_percent: number;
    with_battery_export_share_percent: number;
    export_share_reduction_percentage_points: number;
  } | null;
  cost_breakdown: {
    solar_cost_pkr: number;
    battery_cost_pkr: number;
    architecture_cost_pkr: number;
    total_upfront_cost_pkr: number;
  } | null;
  lifecycle_assumptions: {
    analysis_years: number;
    discount_rate_percent: number;
    battery_degradation_percent_per_year: number;
    battery_technical_life_years: number;
    battery_warranty_years: number;
    battery_replacement_year: number;
    battery_replacement_cost_pkr: number;
  };
};

export type Report = {
  model_version: string;
  calculation_timestamp: string;
  authoritative_status: string;
  configuration_hash: string | null;
  configuration: Record<string, unknown>;
  tariff_assumptions: {
    uses_consumption_slabs: boolean;
    customer_category: string;
    connected_load_kw: number;
    residential_connection_phase: string;
    industrial_time_of_use_meter: boolean;
    selection_method: string;
    disclosure: string;
    schedule: Array<{
      label: string;
      lower_kwh?: number;
      upper_kwh?: number | null;
      base_rate_pkr_kwh?: number;
      fixed_grid_charge_pkr?: number;
      upper_load_kw?: number | null;
      regular_rate_pkr_kwh?: number | null;
      peak_rate_pkr_kwh?: number | null;
      offpeak_rate_pkr_kwh?: number | null;
      fixed_charge_pkr_kw_month?: number;
    }>;
  };
  decision: {
    overall_verdict: string;
    decision_code: string;
    headline: string;
    recommended_action: string;
    recommended_configuration: string;
    financial_summary: string;
    main_reasons: string[];
    main_risks: string[];
    recommended_actions: string[];
    confidence_level: string;
    confidence_reasons: string[];
    individual_verdicts: Array<{
      key: string;
      label: string;
      status: string;
      meaning: string;
      evidence: string;
      action: string;
      changes_verdict: string;
    }>;
    consumer_decision?: {
      status: string;
      headline: string;
      recommended_action: string;
      conditions: string[];
      next_steps: string[];
      solar_decision: Record<string, unknown>;
      battery_financial_decision: Record<string, unknown>;
      backup_decision: Record<string, unknown>;
      bill_target_decision: Record<string, unknown>;
      quote_decision: Record<string, unknown>;
    } | null;
  };
  selected_plan: PlanSummary | null;
  primary_plan: (PlanSummary & {
    solar_cost_pkr: number;
    battery_cost_pkr: number;
    architecture_cost_pkr: number;
    first_year_bill_savings_pkr: number;
    first_year_bill_after_pkr: number;
    first_year_bill_before_pkr: number;
    first_year_generation_kwh: number;
    first_year_direct_self_use_kwh: number;
    first_year_battery_to_load_kwh: number;
    first_year_export_kwh: number;
    first_year_grid_import_kwh: number;
    discounted_payback_years: number | null;
    nominal_net_savings_pkr: number;
    replacement_total_pkr: number;
    irr_percent: number | null;
    irr_is_ambiguous: boolean;
    bill_offset_percent: number;
    self_consumption_ratio_percent: number;
    solar_fraction_percent: number;
    grid_dependence_percent: number;
    operational_carbon_self_use_tonnes: number;
    battery_usable_capacity_kwh: number;
    battery_everyday_usable_capacity_kwh: number;
    battery_reserved_backup_capacity_kwh: number;
    battery_outage_start_available_kwh: number;
    dc_ac_ratio: number;
    pv_clipping_loss_kwh: number;
    warnings: Array<{ code: string; level: string; field: string; message: string; response: string }>;
    export_share_percent: number;
  }) | null;
  battery_analysis?: BatteryAnalysis | null;
  bill_target: {
    mode: string;
    requirement_mode: string;
    target_metric: string | null;
    target_bill_pkr: number | null;
    evaluated_bill_pkr: number;
    bill_target_gap_pkr: number;
    peak_month: string | null;
    actual_average_bill_pkr: number;
    actual_peak_bill_pkr: number;
    target_met: boolean | null;
    best_achievable_average_within_budget_pkr: number | null;
    best_achievable_peak_within_budget_pkr: number | null;
    additional_budget_needed_pkr: number | null;
    target_solar_size_kw: number | null;
    target_roof_area_m2: number | null;
    battery_impact: string;
    shortfall_message: string;
  } | null;
  quote_assessment: {
    issues: string[];
    quote_total_pkr: number;
    recommended_total_pkr: number | null;
    quoted_solar_size_kw: number;
    recommended_solar_size_kw: number | null;
    quoted_battery_size_kwh: number;
    recommended_battery_size_kwh: number | null;
    quoted_inverter_size_kw: number;
    recommended_inverter_size_kw: number | null;
    size_difference_percent: number | null;
    price_difference_pkr: number | null;
    expected_generation_difference_percent: number | null;
    status: string;
    summary: string;
    recommended_action: string;
  } | null;
  closest_non_compliant_plan: PlanSummary | null;
  financial_plan: PlanSummary | null;
  backup_compliant_plan: PlanSummary | null;
  combined_plan: PlanSummary | null;
  failed_constraints: string[];
  candidate_counts: Record<string, number>;
  load_profile: Record<string, unknown> | null;
  confidence: Record<string, { name: string; level: string; reason: string; improvement: string }> | null;
  energy_ledger: Array<Record<string, number | string>>;
  bill_ledger: Array<Record<string, number | string>>;
  decision_evidence: Array<Record<string, unknown>>;
  risks: Array<{
    category: string;
    status: string;
    metric: string;
    issue: string;
    why_it_matters: string;
    response: string;
    affected_result: string;
    approximate_impact: string;
  }>;
  validation: Array<{
    code: string;
    level: string;
    field: string;
    message: string;
    response: string;
  }>;
  selected_price_evidence?: Record<string, unknown> | null;
  sizing?: Record<string, unknown>;
  recommendation_context?: {
    conflict_messages: string[];
    no_solution_reason: string | null;
    mandatory_requirements_active: boolean;
    additional_budget_required_pkr: number | null;
    preferences_active: boolean;
    preferences_met_by_primary: boolean;
    preference_tradeoff_required: boolean;
    unmet_primary_preferences: string[];
    lowest_bill_plan: PlanSummary | null;
    lowest_peak_bill_plan: PlanSummary | null;
    cheapest_bill_target_plan: PlanSummary | null;
  } | null;
  bill_reconciliation?: {
    actual_bill_entered_pkr: number;
    model_reconstructed_bill_pkr: number;
    bill_reconstruction_gap_pkr: number;
    bill_reconstruction_gap_percent: number;
    warning_threshold_percent: number;
    material_gap: boolean;
    warning: string;
    likely_missing_effects: string[];
    financial_confidence: string;
  } | null;
  backup_ladder?: Array<{
    target_hours: number;
    critical_load_kw: number;
    nominal_battery_required_kwh: number;
    usable_battery_energy_kwh: number;
    battery_inverter_continuous_kw: number;
    battery_inverter_surge_kw: number;
    expected_solar_recharge_days: number | null;
    estimated_project_cost_pkr: number;
    additional_cost_over_solar_only_pkr: number;
    within_budget: boolean;
    confidence: string;
    load_plan_label: string;
    appliances_to_remove: string;
  }>;
  future_strategies?: Array<{
    strategy_code: string;
    label: string;
    plan: PlanSummary | null;
    start_year: number;
    incremental_upfront_cost_pkr: number;
    foregone_value_before_start_pkr: number;
    discounted_later_expansion_cost_pkr: number;
    npv_pkr: number;
    satisfies_future_power: boolean;
    explanation: string;
  }>;
  limitations: string[];
};

export type SensitivityRow = {
  Driver: string;
  "Input unit": string;
  "Base input": number;
  "Lower input": number;
  "Upper input": number;
  "Lower multiplier": number;
  "Upper multiplier": number;
  "Lower-case NPV": number;
  "Base NPV": number;
  "Upper-case NPV": number;
  "Lower NPV change": number;
  "Upper NPV change": number;
  "NPV swing": number;
};

export type SensitivityResult = {
  rows: SensitivityRow[];
  top_driver: SensitivityRow | null;
  base_npv_pkr: number | null;
  download_csv: string;
  warning: string;
};

export type UncertaintySummary = {
  requested_runs: number;
  valid_runs: number;
  failed_runs: number;
  random_seed: number;
  positive_npv_frequency_percent: number | null;
  standard_error_percentage_points: number | null;
  confidence_interval_low_percent: number | null;
  confidence_interval_high_percent: number | null;
  convergence_indicator: string;
  payback_within_target_frequency_percent: number | null;
  npv_p10_pkr: number | null;
  npv_median_pkr: number | null;
  npv_p90_pkr: number | null;
  annual_bill_p10_pkr: number | null;
  annual_bill_median_pkr: number | null;
  annual_bill_p90_pkr: number | null;
  leading_drivers: string[];
  driver_correlations: Array<{
    driver: string;
    correlation: number;
    direction: string;
  }>;
  battery_npv: { p10_pkr: number; median_pkr: number; p90_pkr: number } | null;
  warning: string;
};

export type UncertaintyResult = {
  summary: UncertaintySummary;
  npv_values: number[];
  runs_preview: Array<Record<string, unknown>>;
  assumption_definitions: Array<Record<string, unknown>>;
  downloads: { runs_csv: string; sampled_inputs_csv: string };
};

export type ImpactStatus = {
  enabled: boolean;
  available?: boolean;
  scope: string;
  provider?: string | null;
  schema_version: number;
  message: string;
  recorded?: boolean;
  owner_received?: boolean;
  delivery?: 'central' | 'local' | 'unavailable';
};

export type ImpactAnalysisEvent = {
  analysis_id: string;
  session_id: string;
  city: string;
  customer_type: string;
  journey: Journey;
  verdict: string;
  selected_solar_kw: number;
  selected_battery_kwh: number;
  system_value_pkr: number;
  solar_sizes_evaluated: number;
  battery_sizes_evaluated: number;
  configurations_evaluated: number;
};

export type ImpactFeedback = {
  analysis_id: string;
  usefulness: "yes" | "partly" | "no";
  considering_solar: "yes" | "exploring" | "no";
  improved_understanding: "yes" | "partly" | "no";
  different_system_intent: "yes" | "maybe" | "no";
  comments: string;
  consent_anonymous_evaluation: boolean;
  analysis?: ImpactAnalysisEvent;
};

export type ImpactCount = { label: string; value: number };

export type ImpactSummary = ImpactStatus & {
  updated_at: string | null;
  minimum_feedback_sample: number;
  totals: {
    completed_analyses: number;
    anonymous_sessions: number;
    cities_represented: number;
    quotation_analyses: number;
    system_value_pkr: number;
    solar_sizes_evaluated: number;
    battery_sizes_evaluated: number;
    configurations_evaluated: number;
    selected_solar_kw: number;
    selected_battery_kwh: number;
    battery_backed_plans: number;
    feedback_responses: number;
  };
  distributions: {
    cities?: ImpactCount[];
    customer_segments?: ImpactCount[];
    verdicts?: ImpactCount[];
    solar_capacity_bands?: ImpactCount[];
    battery_capacity_bands?: ImpactCount[];
  };
  feedback: {
    usefulness?: ImpactCount[];
    considering_solar?: ImpactCount[];
    improved_understanding?: ImpactCount[];
    different_system_intent?: ImpactCount[];
  };
  impact_statement: null | {
    percent: number;
    numerator: number;
    denominator: number;
    text: string;
  };
};

export type OwnerFeedbackRecord = {
  submitted_at: string;
  city: string;
  customer_segment: string;
  journey: Journey;
  verdict: string;
  selected_solar_kw: number;
  selected_battery_kwh: number;
  system_value_pkr: number;
  usefulness: 'yes' | 'partly' | 'no';
  considering_solar: 'yes' | 'exploring' | 'no';
  improved_understanding: 'yes' | 'partly' | 'no';
  different_system_intent: 'yes' | 'maybe' | 'no';
  comments: string;
};

export type OwnerImpactPayload = {
  summary: ImpactSummary;
  feedback: ImpactStatus & {
    total_filtered: number;
    limit: number;
    offset: number;
    records: OwnerFeedbackRecord[];
  };
};

export type CalculationResult = {
  report: Report;
  downloads: {
    configuration_json: string;
    report_json?: string;
    summary_csv: string;
    concise_report_markdown: string;
    saved_exact_plan_json: string | null;
  };
};

export type Job = {
  job_id: string;
  status: "queued" | "running" | "complete" | "failed";
  stage: string;
  progress_detail: string;
  elapsed_seconds: number;
  cached: boolean;
  error?: string;
  result?: CalculationResult;
};
