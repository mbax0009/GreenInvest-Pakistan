"use client";

import type {
  BatteryAnalysis,
  Report,
  SensitivityResult,
  UncertaintyResult,
} from "@/lib/types";

function numeric(value: unknown, fallback = 0): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function money(value: unknown): string {
  const amount = Number(value);
  return Number.isFinite(amount)
    ? `PKR ${Math.round(amount).toLocaleString("en-PK")}`
    : "Not available";
}

function decimal(value: unknown, digits = 1): string {
  const amount = Number(value);
  return Number.isFinite(amount) ? amount.toFixed(digits) : "Not available";
}

function inputValue(value: number, unit: string): string {
  if (unit === "PKR") return money(value);
  if (unit === "PKR/kWh") return `PKR ${value.toFixed(2)}/kWh`;
  if (unit === "%") return `${value.toFixed(1)}%`;
  return `${Math.round(value).toLocaleString("en-PK")} ${unit}`;
}

function CheckState({ pass }: { pass: boolean }) {
  return <span className={`check-state ${pass ? "pass" : "fail"}`}>{pass ? "Pass" : "Fail"}</span>;
}

function DetailMetric({ label, value, note }: { label: string; value: string; note: string }) {
  return <article className="detail-metric"><small>{label}</small><strong>{value}</strong><p>{note}</p></article>;
}

export function BatteryCalculationDetails({ analysis }: { analysis: BatteryAnalysis }) {
  const formula = analysis.formula;
  const backup = analysis.backup;
  const power = analysis.power_checks;
  const recharge = analysis.recharge;
  const cases = [
    backup.full_charge_case,
    backup.expected_soc_case,
    backup.reserved_case,
    backup.degraded_case,
  ].filter((item): item is NonNullable<typeof item> => item !== null);

  return <div className="calculation-detail-stack">
    <section className="calculation-panel formula-panel" aria-labelledby="battery-formula-title">
      <div className="detail-heading"><span>Capacity calculation</span><div><h3 id="battery-formula-title">How battery capacity was calculated</h3><p>The server applies the same energy, conversion-loss and state-of-charge rules used by the recommendation engine.</p></div></div>
      <div className="formula-flow">
        <article><i>01</i><span>Backup energy at the appliances</span><strong>{formula.critical_load_kw.toFixed(2)} kW × {formula.target_hours.toFixed(1)} h = {formula.required_delivered_energy_kwh.toFixed(2)} kWh</strong></article>
        <article><i>02</i><span>Energy required before delivery losses</span><strong>{formula.required_delivered_energy_kwh.toFixed(2)} kWh ÷ {formula.efficiency_percent.toFixed(0)}% efficiency = {formula.minimum_usable_battery_kwh.toFixed(2)} kWh</strong></article>
        <article><i>03</i><span>Nameplate capacity for expected outage charge</span><strong>{formula.minimum_usable_battery_kwh.toFixed(2)} kWh ÷ {formula.outage_soc_window_percent.toFixed(0)}% SOC window = {formula.required_nominal_battery_kwh.toFixed(2)} kWh</strong></article>
        <article><i>04</i><span>Practical quotation range</span><strong>{formula.practical_capacity_lower_kwh.toFixed(0)}–{formula.practical_capacity_upper_kwh.toFixed(0)} kWh nominal</strong></article>
      </div>
      <p className="formula-note">Expected outage charge is {formula.expected_outage_soc_percent.toFixed(0)}%; minimum SOC is {formula.minimum_soc_percent.toFixed(0)}%. Temperature derating is {formula.temperature_derating_percent.toFixed(1)}% and the ordinary reserve setting is {formula.reserve_percent.toFixed(0)}%.</p>
    </section>

    <section className="calculation-panel">
      <div className="detail-heading"><span>Static backup screening</span><div><h3>Energy and power must both pass</h3><p>{backup.verdict}</p></div></div>
      <div className="detail-metric-grid">
        <DetailMetric label="Selected duration" value={`${backup.estimated_backup_hours.toFixed(1)} hours`} note={`${backup.backup_shortfall_hours.toFixed(1)} h shortfall against the stated target`} />
        <DetailMetric label="Outage energy shortfall" value={`${backup.outage_unserved_energy_kwh.toFixed(2)} kWh`} note="Energy not served in the static outage case" />
        <DetailMetric label="Selected usable capacity" value={`${backup.selected_usable_battery_kwh.toFixed(2)} kWh`} note="Ordinary cycling window above the reserve" />
        <DetailMetric label="Outage-start energy" value={`${backup.outage_start_available_capacity_kwh.toFixed(2)} kWh`} note="Stored energy before efficiency and temperature losses" />
      </div>
      <div className="check-grid" aria-label="Battery power and energy checks">
        <article><div><span>Continuous inverter</span><CheckState pass={power.continuous_power_pass} /></div><b>{power.selected_inverter_continuous_kw.toFixed(1)} kW selected</b><p>Minimum {power.minimum_inverter_continuous_kw.toFixed(1)} kW for a {power.critical_continuous_load_kw.toFixed(1)} kW critical load.</p></article>
        <article><div><span>Surge inverter</span><CheckState pass={power.surge_power_pass} /></div><b>{power.selected_inverter_surge_kw.toFixed(1)} kW selected</b><p>Minimum {power.minimum_inverter_surge_kw.toFixed(1)} kW for a {power.critical_surge_load_kw.toFixed(1)} kW surge.</p></article>
        <article><div><span>Battery discharge power</span><CheckState pass={power.battery_discharge_pass} /></div><b>{power.battery_max_discharge_kw.toFixed(1)} kW available</b><p>Must support the critical continuous load independently of battery kWh.</p></article>
        <article><div><span>Battery energy</span><CheckState pass={power.battery_energy_pass} /></div><b>{backup.nominal_capacity_kwh.toFixed(1)} kWh selected</b><p>Required nominal result: {backup.required_battery_capacity_kwh.toFixed(1)} kWh.</p></article>
      </div>
    </section>

    {cases.length > 0 && <section className="calculation-panel">
      <div className="detail-heading"><span>Outage cases</span><div><h3>Duration changes with starting charge and ageing</h3><p>These cases make the state-of-charge assumption visible instead of presenting one precise duration as guaranteed.</p></div></div>
      <div className="detail-table-wrap"><table><caption>Battery outage screening cases</caption><thead><tr><th>Case</th><th>Starting charge</th><th>Delivered energy</th><th>Estimated duration</th><th>Shortfall</th></tr></thead><tbody>{cases.map((item) => <tr key={item.label}><td>{item.label}</td><td>{item.starting_soc_percent.toFixed(1)}%</td><td>{item.available_delivered_energy_kwh.toFixed(2)} kWh</td><td>{item.estimated_hours.toFixed(2)} h</td><td>{item.shortfall_hours.toFixed(2)} h</td></tr>)}</tbody></table></div>
    </section>}

    <section className="calculation-panel">
      <div className="detail-heading"><span>Recharge adequacy</span><div><h3>Can weak-season surplus refill the outage energy?</h3><p>Battery kWh sets duration; inverter kW sets supported power; solar surplus and charge power set recovery time.</p></div></div>
      <div className="detail-metric-grid">
        <DetailMetric label="Solar recharge time" value={recharge.estimated_solar_recharge_hours === null ? "Not available" : `${recharge.estimated_solar_recharge_hours.toFixed(1)} sun-hours`} note={`Charge-power ceiling ${recharge.battery_charge_power_kw.toFixed(1)} kW`} />
        <DetailMetric label="Weak-month recovery" value={recharge.estimated_recharge_days === null ? "Not available" : `${recharge.estimated_recharge_days.toFixed(1)} days`} note={`Selected maximum ${recharge.maximum_recharge_days.toFixed(1)} days`} />
        <DetailMetric label="Weak-month surplus" value={recharge.weak_month_daily_solar_surplus_kwh === null ? "Not available" : `${recharge.weak_month_daily_solar_surplus_kwh.toFixed(2)} kWh/day`} note="Derived from the selected plan’s weakest monthly surplus" />
        <article className="detail-metric"><small>Repeat-outage check</small><strong><CheckState pass={recharge.recharge_pass} /></strong><p>{recharge.consecutive_outage_capability}</p></article>
      </div>
    </section>

    {analysis.incremental_finance && analysis.lcos && <section className="calculation-panel">
      <div className="detail-heading"><span>Battery lifecycle value</span><div><h3>Battery versus the same solar plan without storage</h3><p>Incremental finance isolates the battery decision. LCOS includes discounted replacement, maintenance, financing and charging opportunity cost.</p></div></div>
      <div className="detail-metric-grid">
        <DetailMetric label="Incremental battery NPV" value={money(analysis.incremental_finance.incremental_npv_pkr)} note={`${(analysis.incremental_finance.incremental_npv_ratio * 100).toFixed(1)}% of initial incremental battery cost`} />
        <DetailMetric label="Incremental IRR" value={analysis.incremental_finance.incremental_irr_percent === null ? "Not available" : `${analysis.incremental_finance.incremental_irr_percent.toFixed(1)}%`} note="Battery plan compared with the same solar array" />
        <DetailMetric label="Incremental payback" value={analysis.incremental_finance.simple_incremental_payback_years === null ? "Beyond analysis horizon" : `${analysis.incremental_finance.simple_incremental_payback_years.toFixed(1)} years`} note={analysis.incremental_finance.discounted_incremental_payback_years === null ? "Discounted payback is also beyond the analysis horizon" : `Discounted ${analysis.incremental_finance.discounted_incremental_payback_years.toFixed(1)} years`} />
        <DetailMetric label="Break-even purchase price" value={money(analysis.incremental_finance.break_even_purchase_price_pkr)} note="Maximum modeled initial battery premium at zero incremental NPV" />
        <DetailMetric label="Lifetime shifted energy" value={`${Math.round(analysis.incremental_finance.lifetime_shifted_energy_kwh).toLocaleString("en-PK")} kWh`} note={`${analysis.incremental_finance.equivalent_full_cycles_first_year.toFixed(0)} equivalent full cycles in year one`} />
        <DetailMetric label="Simple acquisition cost" value={analysis.incremental_finance.purchase_cost_per_shifted_kwh_pkr === null ? "Not available" : `PKR ${analysis.incremental_finance.purchase_cost_per_shifted_kwh_pkr.toFixed(1)}/kWh`} note="Initial battery premium divided by lifetime shifted energy; not LCOS" />
        <DetailMetric label="Transparent LCOS" value={analysis.lcos.lcos_pkr_per_delivered_kwh === null ? "Not available" : `PKR ${analysis.lcos.lcos_pkr_per_delivered_kwh.toFixed(1)}/kWh`} note="Discounted storage costs divided by discounted delivered energy" />
        <DetailMetric label="Residual value" value={money(analysis.incremental_finance.remaining_value_at_project_end_pkr)} note="Modeled battery value remaining at the analysis horizon" />
      </div>
      <details className="advanced-details"><summary>LCOS components and lifecycle assumptions <span>Show calculation</span></summary><p>{analysis.lcos.definition}</p><div className="detail-table-wrap"><table><thead><tr><th>LCOS component</th><th>Discounted amount</th></tr></thead><tbody><tr><td>Initial storage cost</td><td>{money(analysis.lcos.initial_storage_cost_pkr)}</td></tr><tr><td>Replacement cost</td><td>{money(analysis.lcos.replacement_cost_pkr)}</td></tr><tr><td>Maintenance cost</td><td>{money(analysis.lcos.maintenance_cost_pkr)}</td></tr><tr><td>Financing cost</td><td>{money(analysis.lcos.financing_cost_pkr)}</td></tr><tr><td>Charging opportunity cost</td><td>{money(analysis.lcos.charging_opportunity_cost_pkr)}</td></tr><tr><td>Less residual value</td><td>−{money(analysis.lcos.residual_value_pkr)}</td></tr><tr><td><b>Total discounted storage cost</b></td><td><b>{money(analysis.lcos.discounted_cost_pkr)}</b></td></tr><tr><td>Discounted delivered energy</td><td>{Math.round(analysis.lcos.discounted_delivered_energy_kwh).toLocaleString("en-PK")} kWh</td></tr></tbody></table></div><p className="formula-note">Analysis {analysis.lifecycle_assumptions.analysis_years} years · discount rate {analysis.lifecycle_assumptions.discount_rate_percent.toFixed(1)}% · degradation {analysis.lifecycle_assumptions.battery_degradation_percent_per_year.toFixed(1)}%/year · technical life {analysis.lifecycle_assumptions.battery_technical_life_years} years · warranty {analysis.lifecycle_assumptions.battery_warranty_years} years · modeled replacement year {analysis.lifecycle_assumptions.battery_replacement_year}.</p></details>
    </section>}

    {(analysis.solar_only_plan || analysis.with_battery_plan) && <section className="calculation-panel">
      <div className="detail-heading"><span>Counterfactual</span><div><h3>Same solar plan, without and with battery</h3><p>This comparison prevents solar value from being incorrectly credited to the battery.</p></div></div>
      <div className="counterfactual-grid">
        <article><span>Solar only</span><strong>{analysis.solar_only_plan ? `${analysis.solar_only_plan.system_size_kw.toFixed(1)} kW solar` : "Not available"}</strong><p>Cash NPV {analysis.solar_only_plan ? money(analysis.solar_only_plan.cash_npv_pkr) : "not available"}; export share {analysis.export_impact ? `${analysis.export_impact.solar_only_export_share_percent.toFixed(1)}%` : "not available"}.</p></article>
        <article><span>Solar + battery</span><strong>{analysis.with_battery_plan ? `${analysis.with_battery_plan.system_size_kw.toFixed(1)} kW + ${analysis.with_battery_plan.battery_size_kwh.toFixed(1)} kWh` : "Not available"}</strong><p>Cash NPV {analysis.with_battery_plan ? money(analysis.with_battery_plan.cash_npv_pkr) : "not available"}; export share {analysis.export_impact ? `${analysis.export_impact.with_battery_export_share_percent.toFixed(1)}%` : "not available"}.</p></article>
      </div>
      {analysis.cost_breakdown && <div className="cost-strip"><div><span>Solar equipment</span><b>{money(analysis.cost_breakdown.solar_cost_pkr)}</b></div><div><span>Battery</span><b>{money(analysis.cost_breakdown.battery_cost_pkr)}</b></div><div><span>Architecture allowance</span><b>{money(analysis.cost_breakdown.architecture_cost_pkr)}</b></div><div><span>Total upfront</span><b>{money(analysis.cost_breakdown.total_upfront_cost_pkr)}</b></div></div>}
    </section>}
  </div>;
}

export function SensitivityCalculationDetails({ result }: { result: SensitivityResult }) {
  return <div className="calculation-panel">
    <div className="detail-heading"><span>Exact tested cases</span><div><h3>What changed, and how NPV responded</h3><p>Each row changes only one input. A negative change means that case reduced NPV relative to the selected plan.</p></div></div>
    <div className="detail-table-wrap"><table><caption>One-driver-at-a-time sensitivity calculation</caption><thead><tr><th>Driver</th><th>Lower tested input</th><th>Selected input</th><th>Upper tested input</th><th>Lower NPV change</th><th>Upper NPV change</th><th>Total NPV range</th></tr></thead><tbody>{result.rows.map((row) => <tr key={row.Driver}><td><b>{row.Driver}</b></td><td>{inputValue(row["Lower input"], row["Input unit"])}</td><td>{inputValue(row["Base input"], row["Input unit"])}</td><td>{inputValue(row["Upper input"], row["Input unit"])}</td><td className={row["Lower NPV change"] < 0 ? "negative" : "positive"}>{money(row["Lower NPV change"])}</td><td className={row["Upper NPV change"] < 0 ? "negative" : "positive"}>{money(row["Upper NPV change"])}</td><td>{money(row["NPV swing"])}</td></tr>)}</tbody></table></div>
  </div>;
}

export function UncertaintyCalculationDetails({ result }: { result: UncertaintyResult }) {
  const correlations = result.summary.driver_correlations ?? [];
  const preview = result.runs_preview.slice(0, 20);
  const battery = result.summary.battery_npv;
  return <div className="calculation-detail-stack">
    {battery && <section className="calculation-panel"><div className="detail-heading"><span>Battery uncertainty</span><div><h3>Incremental battery NPV across simulated cases</h3><p>This isolates battery economics from the solar array in every valid run.</p></div></div><div className="quantile-strip"><div><span>Downside P10</span><b>{money(battery.p10_pkr)}</b></div><div><span>Median</span><b>{money(battery.median_pkr)}</b></div><div><span>Upside P90</span><b>{money(battery.p90_pkr)}</b></div></div></section>}
    {correlations.length > 0 && <section className="calculation-panel"><div className="detail-heading"><span>Sampled drivers</span><div><h3>Which uncertain inputs moved NPV most?</h3><p>Correlation describes association inside these simulated cases; it is not proof of causation.</p></div></div><div className="driver-list">{correlations.map((item) => <article key={item.driver}><div><b>{item.driver.replaceAll("_", " ")}</b><span>{item.correlation >= 0 ? "+" : ""}{item.correlation.toFixed(2)}</span></div><div className="driver-track"><i style={{ width: `${Math.min(100, Math.abs(item.correlation) * 100)}%` }} /></div><p>{item.direction}</p></article>)}</div></section>}
    {preview.length > 0 && <details className="advanced-details calculation-panel"><summary>Preview reproducible simulation runs <span>First {preview.length} of {result.summary.valid_runs.toLocaleString()} valid/attempted rows</span></summary><div className="detail-table-wrap"><table><caption>Monte Carlo run preview</caption><thead><tr><th>Run</th><th>Cash NPV</th><th>Payback</th><th>Annual bill</th><th>Upfront cost</th><th>Export share</th><th>Battery NPV</th></tr></thead><tbody>{preview.map((row, index) => <tr key={`${String(row.run)}-${index}`}><td>{String(row.run ?? index + 1)}</td><td>{money(row.npv_pkr)}</td><td>{row.simple_payback_years === null || row.simple_payback_years === undefined ? "Beyond horizon" : `${decimal(row.simple_payback_years)} y`}</td><td>{money(row.annual_bill_after_solar_pkr)}</td><td>{money(row.upfront_cost_pkr)}</td><td>{decimal(row.export_share_percent)}%</td><td>{money(row.incremental_battery_npv_pkr)}</td></tr>)}</tbody></table></div></details>}
  </div>;
}

function TariffScheduleTable({ report }: { report: Report }) {
  const tariff = report.tariff_assumptions;
  if (tariff.schedule.length === 0) return null;
  if (tariff.customer_category === "Residential") {
    return <div className="detail-table-wrap"><table><caption>Progressive residential energy bands</caption><thead><tr><th>Monthly band</th><th>Energy rate</th><th>Selected fixed charge</th></tr></thead><tbody>{tariff.schedule.map((row) => <tr key={row.label}><td>{row.label}</td><td>PKR {numeric(row.base_rate_pkr_kwh).toFixed(2)}/kWh</td><td>{money(row.fixed_grid_charge_pkr)}</td></tr>)}</tbody></table></div>;
  }
  return <div className="detail-table-wrap"><table><caption>{tariff.customer_category} connected-load schedule</caption><thead><tr><th>Category</th><th>Regular</th><th>Peak</th><th>Off-peak</th><th>Fixed / kW / month</th></tr></thead><tbody>{tariff.schedule.map((row) => <tr key={row.label}><td>{row.label}</td><td>{row.regular_rate_pkr_kwh === null || row.regular_rate_pkr_kwh === undefined ? "—" : `PKR ${row.regular_rate_pkr_kwh.toFixed(2)}`}</td><td>{row.peak_rate_pkr_kwh === null || row.peak_rate_pkr_kwh === undefined ? "—" : `PKR ${row.peak_rate_pkr_kwh.toFixed(2)}`}</td><td>{row.offpeak_rate_pkr_kwh === null || row.offpeak_rate_pkr_kwh === undefined ? "—" : `PKR ${row.offpeak_rate_pkr_kwh.toFixed(2)}`}</td><td>{money(row.fixed_charge_pkr_kw_month)}</td></tr>)}</tbody></table></div>;
}

export function FinancialCalculationDetails({ report }: { report: Report }) {
  const plan = report.primary_plan;
  if (!plan) return null;
  const config = report.configuration;
  return <div className="calculation-detail-stack">
    <section className="calculation-panel"><div className="detail-heading"><span>Cost and lifecycle detail</span><div><h3>Where the project value comes from</h3><p>These values are calculated for the authoritative primary plan and include modeled replacements.</p></div></div><div className="cost-strip"><div><span>Solar equipment</span><b>{money(plan.solar_cost_pkr)}</b></div><div><span>Battery equipment</span><b>{money(plan.battery_cost_pkr)}</b></div><div><span>Architecture allowance</span><b>{money(plan.architecture_cost_pkr)}</b></div><div><span>Replacement total</span><b>{money(plan.replacement_total_pkr)}</b></div></div><div className="detail-metric-grid"><DetailMetric label="Discounted payback" value={plan.discounted_payback_years === null ? "Beyond horizon" : `${plan.discounted_payback_years.toFixed(1)} years`} note="Payback after discounting future cash benefits" /><DetailMetric label="Nominal net savings" value={money(plan.nominal_net_savings_pkr)} note="Undiscounted lifecycle cash benefits less costs" /><DetailMetric label="Self-consumption" value={`${plan.self_consumption_ratio_percent.toFixed(1)}%`} note={`${plan.export_share_percent.toFixed(1)}% of generation exported`} /><DetailMetric label="Operational carbon avoided" value={`${plan.operational_carbon_self_use_tonnes.toFixed(1)} tCO₂e`} note="Self-used solar only, using the stated grid factor" /><DetailMetric label="PV DC/AC ratio" value={plan.dc_ac_ratio.toFixed(2)} note={`${Math.round(plan.pv_clipping_loss_kwh).toLocaleString("en-PK")} kWh first-year clipping`} /><DetailMetric label="First-year generation" value={`${Math.round(plan.first_year_generation_kwh).toLocaleString("en-PK")} kWh`} note={`${Math.round(plan.first_year_grid_import_kwh).toLocaleString("en-PK")} kWh still bought from grid`} /></div></section>
    {report.energy_ledger.length > 0 && <details className="advanced-details calculation-panel"><summary>Monthly energy accounting <span>{report.energy_ledger.length} months</span></summary><div className="detail-table-wrap"><table><caption>Monthly energy ledger</caption><thead><tr><th>Month</th><th>Use</th><th>Solar</th><th>Direct solar</th><th>Battery to load</th><th>Grid import</th><th>Export</th><th>Battery loss</th></tr></thead><tbody>{report.energy_ledger.map((row, index) => <tr key={`${String(row.month)}-${index}`}><td>{String(row.month)}</td><td>{decimal(row.consumption_kwh)} kWh</td><td>{decimal(row.generation_kwh)} kWh</td><td>{decimal(row.direct_self_use_kwh)} kWh</td><td>{decimal(row.battery_to_load_kwh)} kWh</td><td>{decimal(row.grid_import_kwh)} kWh</td><td>{decimal(row.export_kwh)} kWh</td><td>{decimal(row.battery_losses_kwh)} kWh</td></tr>)}</tbody></table></div></details>}
    {report.bill_ledger.length > 0 && <details className="advanced-details calculation-panel"><summary>Monthly bill accounting <span>Show charges, credits and tax</span></summary><div className="detail-table-wrap"><table><caption>Monthly bill ledger</caption><thead><tr><th>Month</th><th>Energy before solar</th><th>Fixed + demand + tax + surcharge before</th><th>Grid energy after solar</th><th>Applied export credit</th><th>Minimum-bill adjustment</th><th>Bill before</th><th>Bill after</th><th>Reduction</th></tr></thead><tbody>{report.bill_ledger.map((row, index) => {
      const nonEnergyBefore = numeric(row.fixed_charge_before_pkr) + numeric(row.demand_charge_before_pkr) + numeric(row.tax_before_pkr) + numeric(row.surcharge_before_pkr);
      return <tr key={`${String(row.month)}-${index}`}><td>{String(row.month)}</td><td>{money(row.baseline_energy_charge_pkr)}</td><td>{money(nonEnergyBefore)}</td><td>{money(row.grid_import_energy_charge_pkr)}</td><td>{money(row.applied_export_credit_pkr ?? row.eligible_export_credit_pkr)}</td><td>{money(row.minimum_bill_adjustment_pkr)}</td><td>{money(row.bill_before_solar_pkr)}</td><td>{money(row.bill_after_solar_pkr)}</td><td>{money(row.gross_bill_reduction_pkr)}</td></tr>;
    })}</tbody></table></div><p className="formula-note">Bills can still include fixed charges, demand charges, taxes, surcharges and minimum-bill adjustments. Export credits may not offset every component, and actual utility invoices can include other regulated or utility-specific items.</p></details>}
    <details className="advanced-details calculation-panel"><summary>Tariff and settlement assumptions <span>Reference schedule</span></summary><div className="detail-metric-grid"><DetailMetric label="Lifecycle import-rate anchor" value={`PKR ${decimal(config.import_tariff_pkr_kwh, 2)}/kWh`} note={`${evidenceValue(config.tariff_mode)} mode · ${evidenceValue(config.tariff_version)}`} /><DetailMetric label="Export rate" value={`PKR ${decimal(config.export_rate_pkr_kwh, 2)}/kWh`} note={evidenceValue(config.export_settlement_rule)} /><DetailMetric label="Tariff connection" value={report.tariff_assumptions.customer_category} note={report.tariff_assumptions.customer_category === "Residential" ? report.tariff_assumptions.residential_connection_phase : `${decimal(report.tariff_assumptions.connected_load_kw)} kW connected load`} /><DetailMetric label="Added bill items" value={`${decimal(config.tax_percent, 1)}% modeled tax`} note={`${money(config.monthly_surcharge_pkr)} monthly surcharge · ${money(config.minimum_monthly_bill_pkr)} minimum bill`} /></div><TariffScheduleTable report={report} /><p className="formula-note"><b>{report.tariff_assumptions.selection_method}.</b> {report.tariff_assumptions.disclosure}</p><p className="formula-note">Source: {evidenceValue(config.tariff_source_label)} · Effective date: {evidenceValue(config.tariff_effective_date)} · Last updated: {evidenceValue(config.tariff_last_updated_date)}. Compare the applicable category and rates with a recent electricity bill before purchase.</p></details>
  </div>;
}

function evidenceValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "Not available";
  if (typeof value === "number") return Number.isInteger(value) ? value.toLocaleString("en-PK") : value.toFixed(2);
  return String(value);
}

export function AuditCalculationDetails({ report }: { report: Report }) {
  const price = report.selected_price_evidence ?? null;
  const priceComponents = Array.isArray(price?.components) ? price.components as Array<Record<string, unknown>> : [];
  const load = report.load_profile;
  return <div className="calculation-detail-stack">
    {load && <section className="calculation-panel"><div className="detail-heading"><span>Load evidence</span><div><h3>Demand and appliance profile used</h3><p>The optimizer uses energy, continuous power and surge power as separate constraints.</p></div></div><div className="detail-metric-grid"><DetailMetric label="Annual electricity use" value={`${Math.round(numeric(load.annual_energy_kwh)).toLocaleString("en-PK")} kWh`} note={`${decimal(load.average_daily_energy_kwh)} kWh average per day`} /><DetailMetric label="Connected load" value={`${decimal(load.connected_load_kw)} kW`} note={`${decimal(load.estimated_maximum_simultaneous_kw)} kW simultaneous estimate`} /><DetailMetric label="Maximum surge" value={`${decimal(load.estimated_maximum_surge_kw)} kW`} note="Used for inverter surge screening" /><DetailMetric label="Critical backup load" value={`${decimal(load.critical_continuous_load_kw)} kW`} note={`${decimal(load.critical_surge_load_kw)} kW critical surge`} /></div><p className="formula-note">Source: {evidenceValue(load.source)} · Confidence: {evidenceValue(load.confidence)} · Inventory identity: {evidenceValue(load.inventory_hash)}</p></section>}
    {report.decision_evidence.length > 0 && <details className="advanced-details calculation-panel" open><summary>Decision-rule evidence <span>{report.decision_evidence.length} checks</span></summary><div className="detail-table-wrap"><table><caption>Rules used to construct the consumer verdict</caption><thead><tr><th>Component</th><th>Status</th><th>Metric</th><th>Value</th><th>Threshold</th><th>Explanation</th><th>Confidence</th></tr></thead><tbody>{report.decision_evidence.map((row, index) => <tr key={`${String(row.rule_code)}-${index}`}><td>{evidenceValue(row.component)}</td><td>{evidenceValue(row.status)}</td><td>{evidenceValue(row.metric_name)}</td><td>{evidenceValue(row.metric_value)}</td><td>{evidenceValue(row.threshold)}</td><td>{evidenceValue(row.explanation)}</td><td>{evidenceValue(row.confidence)}</td></tr>)}</tbody></table></div></details>}
    {price && <details className="advanced-details calculation-panel"><summary>Equipment price evidence <span>{priceComponents.length} components</span></summary><p>Role: {evidenceValue(price.role)} · Source: {evidenceValue(price.source)} · Version: {evidenceValue(price.version)} · Confidence: {evidenceValue(price.confidence)}.</p><p>{evidenceValue(price.basis)}</p>{priceComponents.length > 0 && <div className="detail-table-wrap"><table><thead><tr><th>Equipment</th><th>Size</th><th>Price</th><th>Source</th><th>Confidence</th></tr></thead><tbody>{priceComponents.map((row, index) => <tr key={`${evidenceValue(row.equipment_type)}-${index}`}><td>{evidenceValue(row.equipment_type ?? row.component)}</td><td>{evidenceValue(row.requested_size ?? row.size)} {evidenceValue(row.size_unit ?? row.unit)}</td><td>{money(row.total_price_pkr ?? row.price_pkr)}</td><td>{evidenceValue(row.source)}</td><td>{evidenceValue(row.confidence)}</td></tr>)}</tbody></table></div>}</details>}
    <details className="advanced-details calculation-panel"><summary>Full candidate audit <span>{Object.keys(report.candidate_counts).length} counters</span></summary><div className="candidate-audit-grid">{Object.entries(report.candidate_counts).map(([key, value]) => <article key={key}><span>{key.replaceAll("_", " ")}</span><b>{numeric(value).toLocaleString("en-PK")}</b></article>)}</div></details>
  </div>;
}
