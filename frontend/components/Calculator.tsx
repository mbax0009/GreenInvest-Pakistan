"use client";

import { Component, useEffect, useId, useMemo, useRef, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { Brand } from "./Brand";
import { DETAILED, QUICK, MONTHS, household, validInventory, type Appliance } from "@/lib/household";
import {
  ArrowIcon,
  BatteryIcon,
  ChartIcon,
  CheckIcon,
  DownloadIcon,
  FormIcon,
  HomeIcon,
  ShieldIcon,
  SunIcon,
} from "./Icons";
import { createCalculation, createSynchronousCalculation, getCalculation, getMeta, runSensitivity, runUncertainty } from "@/lib/api";
import { flushPendingImpactAnalyses, queueImpactAnalysis } from "@/lib/impact-live";
import type { CalculationInput, CalculationResult, City, Journey, Job, Meta, Report, SensitivityResult, UncertaintyResult } from "@/lib/types";

import type { ImpactAnalysisEvent } from '@/lib/types';

const EnergyChart = dynamic(
  () => import("./ResultCharts").then((module) => module.EnergyChart),
  { ssr: false, loading: () => <div className="chart-placeholder">Preparing chart…</div> },
);
const BillChart = dynamic(
  () => import("./ResultCharts").then((module) => module.BillChart),
  { ssr: false, loading: () => <div className="chart-placeholder">Preparing chart…</div> },
);
const SensitivityChart = dynamic(
  () => import("./ResultCharts").then((module) => module.SensitivityChart),
  { ssr: false, loading: () => <div className="chart-placeholder">Preparing sensitivity chart...</div> },
);
const UncertaintyHistogram = dynamic(
  () => import("./ResultCharts").then((module) => module.UncertaintyHistogram),
  { ssr: false, loading: () => <div className="chart-placeholder">Preparing uncertainty chart...</div> },
);

const EquipmentPricing = dynamic(() => import("./EquipmentPricing").then(m => m.EquipmentPricing));
const ImpactFeedback = dynamic(() => import("./ImpactFeedback").then(m => m.ImpactFeedback));
const InverterSizingSummary = dynamic(() => import("./InverterSizingSummary").then(m => m.InverterSizingSummary));
const AppliancePlanner = dynamic(() => import("./AppliancePlanner").then(m => m.AppliancePlanner));
const AuditCalculationDetails = dynamic(() => import("./DetailedAnalysis").then(m => m.AuditCalculationDetails));
const BatteryCalculationDetails = dynamic(() => import("./DetailedAnalysis").then(m => m.BatteryCalculationDetails));
const FinancialCalculationDetails = dynamic(() => import("./DetailedAnalysis").then(m => m.FinancialCalculationDetails));
const SensitivityCalculationDetails = dynamic(() => import("./DetailedAnalysis").then(m => m.SensitivityCalculationDetails));
const UncertaintyCalculationDetails = dynamic(() => import("./DetailedAnalysis").then(m => m.UncertaintyCalculationDetails));
const DRAFT_KEY = "greeninvest-public-draft-v5";
const RESULT_KEY = "greeninvest-public-result-v6";
const IMPACT_SESSION_KEY = "greeninvest-anonymous-session-v1";
const IMPACT_ANALYSIS_KEY = "greeninvest-impact-analysis-v1";
const IMPACT_STATUS_KEY = "greeninvest-impact-status-v1";
const IMPACT_EVENT_KEY = 'greeninvest-impact-event-v1';
const LARGE_SOLAR_LIMIT_KW = 4_000;
const LARGE_STORAGE_LIMIT_KWH = 100_000;
const LARGE_INVERTER_LIMIT_KW = 6_000;
const FALLBACK_SEASONAL_PROFILES: Record<string, number[]> = {
  Household: [0.74, 0.74, 0.80, 0.92, 1.12, 1.35, 1.42, 1.36, 1.16, 0.94, 0.78, 0.67],
  Commercial: [0.89, 0.91, 0.96, 1.02, 1.11, 1.18, 1.20, 1.18, 1.08, 0.98, 0.88, 0.81],
  Industrial: [0.91, 0.92, 0.96, 1.02, 1.10, 1.16, 1.18, 1.15, 1.07, 0.98, 0.88, 0.77],
  School: [0.91, 0.95, 1.00, 1.04, 1.08, 0.72, 0.68, 0.82, 1.12, 1.11, 1.00, 0.88],
  Office: [0.90, 0.92, 0.97, 1.02, 1.12, 1.18, 1.20, 1.18, 1.08, 0.96, 0.86, 0.81],
  Shop: [0.87, 0.89, 0.94, 1.00, 1.10, 1.18, 1.20, 1.18, 1.08, 0.99, 0.90, 0.87],
  Clinic: [0.94, 0.94, 0.97, 1.00, 1.06, 1.10, 1.11, 1.10, 1.05, 0.99, 0.92, 0.82],
  "Small industry": [0.91, 0.92, 0.96, 1.02, 1.10, 1.16, 1.18, 1.15, 1.07, 0.98, 0.88, 0.77],
  "Custom profile": Array(12).fill(1),
};

function seasonalMonthly(average: number, customerType: string, profiles = FALLBACK_SEASONAL_PROFILES): number[] {
  const values = profiles[customerType] ?? profiles.Household ?? Array(12).fill(1);
  const mean = values.reduce((total, value) => total + value, 0) / Math.max(1, values.length);
  return values.map((value) => Math.max(0, average) * value / mean);
}

function tariffCategory(customerType: string): "Residential" | "Commercial" | "Industrial" {
  if (["Commercial", "School", "Office", "Shop", "Clinic"].includes(customerType)) return "Commercial";
  if (["Industrial", "Small industry"].includes(customerType)) return "Industrial";
  return "Residential";
}

function isLargeSystemCustomer(customerType: string): boolean {
  return tariffCategory(customerType) !== "Residential";
}

const EXPLICIT_BILL_TARGET_MODES = new Set([
  "Target average monthly bill",
  "Target bill-reduction percentage",
  "Maximum acceptable peak-month bill",
]);

function billTargetRequirementFor(mode: string): "mandatory" | "informational" {
  return EXPLICIT_BILL_TARGET_MODES.has(mode) ? "mandatory" : "informational";
}

const initialInput: CalculationInput = {
  estimate_mode: QUICK,
  appliance_entries: [],
  equipment_pricing_mode: "average",
  equipment_price_tier: 3,
  market_snapshot_id: "",
  market_panel_id: "",
  market_pv_inverter_id: "",
  market_hybrid_id: "",
  market_battery_id: "",
  manual_panel_rate: 0,
  manual_pv_inverter_rate: 0,
  manual_hybrid_rate: 0,
  manual_battery_rate: 0,
  additional_charge_pkr_kwh: 0,
  minimum_monthly_bill_pkr: 0,
  city: "Lahore",
  customer_type: "Household",
  primary_goal: "Reduce electricity bill",
  decision_mode: "Recommend a system for me",
  monthly_consumption_kwh: seasonalMonthly(600, "Household"),
  quick_monthly_consumption_kwh: seasonalMonthly(600, "Household"),
  current_average_monthly_bill_pkr: 0,
  bill_target_mode: "Reduce as much as financially sensible",
  bill_target_requirement_mode: "informational",
  target_average_monthly_bill_pkr: 20000,
  target_bill_reduction_percent: 40,
  maximum_peak_month_bill_pkr: 0,
  budget_pkr: 1000000,
  budget_requirement_mode: "preference",
  roof_area_m2: 0,
  usable_roof_percent: 80,
  roof_requirement_mode: "not_required",
  maximum_export_percent: 40,
  battery_required: false,
  battery_purpose: "No battery",
  backup_requirement_mode: "not_required",
  backup_hours_required: 4,
  critical_load_kw: 0.8,
  critical_surge_load_kw: 1.2,
  selected_system_size_kw: 5,
  solar_quote_pkr: 550000,
  inverter_rating_kw: 5,
  battery_size_kwh: 5,
  battery_total_cost_pkr: 375000,
  quote_panel_wattage: 550,
  quote_panel_quantity: 9,
  quote_panel_brand: "",
  quote_inverter_brand: "",
  quote_battery_brand: "",
  quote_battery_chemistry: "",
  quote_included_components: [],
  import_tariff_pkr_kwh: 47.69,
  export_rate_pkr_kwh: 11,
  tariff_manual_override: false,
  connection_load_kw: 5,
  residential_connection_phase: "Single-phase",
  industrial_time_of_use_meter: true,
  fixed_monthly_charge_pkr: 0,
  tax_percent: 0,
  monthly_surcharge_pkr: 0,
  analysis_years: 15,
  discount_rate_percent: 10,
  tariff_escalation_percent: 5,
  maintenance_percent: 1,
  future_additional_consumption_percent: 0,
};

type Step = 0 | 1 | 2 | 3 | 4 | 5;
const CHAPTERS = [
  { label: "Your property", title: "Where will solar work for you?", copy: "Start with the place and the connection. We’ll match your solar reference and electricity tariff.", icon: HomeIcon },
  { label: "Electricity use", title: "Give your energy a shape.", copy: "Use your bills or build a room-by-room appliance list for a seasonal estimate.", icon: ChartIcon },
  { label: "Bill goal", title: "What should your bill become?", copy: "Choose the outcome that matters. An average monthly goal and a peak-month ceiling are different tests.", icon: FormIcon },
  { label: "Design limits", title: "Build within your boundaries.", copy: "Set the budget, usable space and outage protection that your system needs to respect.", icon: BatteryIcon },
  { label: "Equipment pricing", title: "Price it your way.", copy: "Use market averages, one of five price bands or a component mix that you choose yourself.", icon: SunIcon },
  { label: "Review & calculate", title: "Your brief. Ready for a decision.", copy: "Check the inputs below. You can revisit any chapter without losing your work.", icon: ShieldIcon },
] as const;
type ResultTab = "decision" | "compare" | "battery" | "bills" | "risks" | "advanced" | "evidence";

function money(value: unknown, compact = false): string {
  const number = Number(value ?? 0);
  if (!Number.isFinite(number)) return "Not available";
  if (compact && Math.abs(number) >= 1_000_000) return `PKR ${(number / 1_000_000).toFixed(2)}m`;
  return `PKR ${Math.round(number).toLocaleString("en-PK")}`;
}

function numberValue(value: unknown, fallback = 0): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function asText(value: unknown, fallback = "Not available"): string {
  return typeof value === "string" && value.trim() ? value : fallback;
}

function wait(milliseconds: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}

function anonymousId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
}

function readLocal(key: string) {
  try { return window.localStorage.getItem(key); } catch { return null; }
}
function persist(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
    return true;
  } catch { return false; }
}

function checkedInput(raw: unknown, base: CalculationInput): CalculationInput {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw Error();
  const input = {...base,...raw} as CalculationInput;
  const validMonths = (v: number[]) => Array.isArray(v) && v.length === 12 && v.every(n => Number.isFinite(n) && n >= 0);
  if (!validMonths(input.monthly_consumption_kwh) || !validMonths(input.quick_monthly_consumption_kwh)
    || !validInventory(input.appliance_entries) || !Array.isArray(input.quote_included_components)
    || Object.keys(initialInput).some(key => typeof input[key as keyof CalculationInput] !== typeof initialInput[key as keyof CalculationInput])) throw Error();
  return input;
}

class ReportBoundary extends Component<{children: React.ReactNode; edit: () => void}, {failed:boolean}> {
  state = {failed:false};
  static getDerivedStateFromError() { return {failed:true}; }
  render() {
    return this.state.failed ? <section className="atlas-workarea" role="alert"><h2>This report could not be opened.</h2>
      <p>Return to your inputs and calculate a fresh report.</p><button type="button" className="button button-dark" onClick={this.props.edit}>Edit inputs</button></section> : this.props.children;
  }
}

function anonymousSessionId(): string {
  const existing = readLocal(IMPACT_SESSION_KEY);
  if (existing) return existing;
  const created = anonymousId();
  persist(IMPACT_SESSION_KEY, created);
  return created;
}

function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}

function Field({ label, note, children }: { label: string; note?: string; children: React.ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{note && <small>{note}</small>}</label>;
}

function NumberField({ label, value, onChange, min = 0, max, step = 1, prefix, suffix, note }: {
  label: string; value: number; onChange: (value: number) => void; min?: number; max?: number; step?: number; prefix?: string; suffix?: string; note?: string;
}) {
  return <Field label={label} note={note}><div className="number-control">{prefix && <b aria-hidden="true">{prefix}</b>}<input type="number" aria-label={label} aria-description={[prefix, suffix, note].filter(Boolean).join(". ")} value={value} min={min} max={max} step={step} onChange={(event) => onChange(numberValue(event.target.value))} />{suffix && <b aria-hidden="true">{suffix}</b>}</div></Field>;
}

function CitySearch({ cities, value, onChange }: { cities: City[]; value: string; onChange: (city: string) => void }) {
  const listboxId = useId();
  const [query, setQuery] = useState(value);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => setQuery(value), [value]);

  const matches = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("en");
    if (!needle) return cities.slice(0, 8);
    return cities
      .map((item) => {
        const city = item.city.toLocaleLowerCase("en");
        const province = item.province.toLocaleLowerCase("en");
        const score = city === needle ? 0 : city.startsWith(needle) ? 1 : city.includes(needle) ? 2 : province.startsWith(needle) ? 3 : province.includes(needle) ? 4 : 99;
        return { item, score };
      })
      .filter(({ score }) => score < 99)
      .sort((left, right) => left.score - right.score || left.item.city.localeCompare(right.item.city))
      .slice(0, 8)
      .map(({ item }) => item);
  }, [cities, query]);

  const choose = (city: City) => {
    onChange(city.city);
    setQuery(city.city);
    setOpen(false);
    setActiveIndex(0);
  };
  const selected = cities.find((item) => item.city === value);

  return <div className="field city-field">
    <label htmlFor={`${listboxId}-input`}>City</label>
    <div className="city-combobox">
      <input
        id={`${listboxId}-input`}
        type="search"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={listboxId}
        aria-activedescendant={open && matches[activeIndex] ? `${listboxId}-${activeIndex}` : undefined}
        autoComplete="off"
        value={query}
        placeholder="Search city or province"
        onFocus={() => setOpen(true)}
        onChange={(event) => {
          const next = event.target.value;
          setQuery(next);
          setOpen(true);
          setActiveIndex(0);
          const exact = cities.find((item) => item.city.toLocaleLowerCase("en") === next.trim().toLocaleLowerCase("en"));
          if (exact) onChange(exact.city);
        }}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setOpen(true);
            setActiveIndex((current) => Math.min(Math.max(0, matches.length - 1), current + 1));
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setActiveIndex((current) => Math.max(0, current - 1));
          } else if (event.key === "Enter" && open && matches[activeIndex]) {
            event.preventDefault();
            choose(matches[activeIndex]);
          } else if (event.key === "Escape") {
            setQuery(value);
            setOpen(false);
          }
        }}
        onBlur={() => window.setTimeout(() => {
          setQuery(value);
          setOpen(false);
        }, 120)}
      />
      {open && cities.length > 0 && <div className="city-options" id={listboxId} role="listbox" aria-label="Matching Pakistan cities">
        {matches.length > 0 ? matches.map((item, index) => <button
          type="button"
          id={`${listboxId}-${index}`}
          role="option"
          aria-selected={item.city === value}
          className={index === activeIndex ? "active" : ""}
          key={`${item.city}-${item.province}`}
          onMouseDown={(event) => event.preventDefault()}
          onMouseEnter={() => setActiveIndex(index)}
          onClick={() => choose(item)}
        ><b>{item.city}</b><span>{item.province}</span></button>) : <p>No matching city. Try a nearby city or province.</p>}
      </div>}
    </div>
    <small>{selected ? `Using the ${selected.city}, ${selected.province} solar reference.` : "Start typing a city or province, then choose a result."}</small>
  </div>;
}

function Choice({ selected, icon, title, copy, onClick }: { selected: boolean; icon: React.ReactNode; title: string; copy: string; onClick: () => void }) {
  return <button type="button" className={`choice ${selected ? "selected" : ""}`} onClick={onClick} aria-pressed={selected}><span className="choice-icon">{icon}</span><span><b>{title}</b><small>{copy}</small></span>{selected && <CheckIcon className="choice-check" />}</button>;
}

function StatusBadge({ value }: { value: string }) {
  const upper = value.toUpperCase();
  const tone = /NOT APPLICABLE|NOT AVAILABLE|INFORMATIONAL|NOT REQUIRED|^N\/A$/.test(upper) ? "neutral"
    : /\bNO\b|\bNOT MET\b|FAIL|OVER BUDGET|REJECT/.test(upper) ? "risk"
      : /CONDITION|MAYBE|CHECK|REVIEW|LOW|MODERATE|UNCERTAIN/.test(upper) ? "warning" : "good";
  return <span className={`status-badge ${tone}`}><i />{value}</span>;
}

function Metric({ label, value, note }: { label: string; value: string; note: string }) {
  return <article className="result-metric"><small>{label}</small><strong>{value}</strong><p>{note}</p></article>;
}

function PlanComparisonCard({ label, role, plan }: { label: string; role: string; plan: Report["selected_plan"] }) {
  if (!plan) return <article className="plan-card unavailable"><span>{role}</span><h3>{label}</h3><p>No distinct plan was produced for this role under the active constraints.</p></article>;
  return <article className="plan-card"><span>{role}</span><h3>{label}</h3><strong>{plan.system_size_kw.toFixed(1)} kW solar{plan.battery_size_kwh > 0 ? ` + ${plan.battery_size_kwh.toFixed(1)} kWh battery` : ""}</strong><dl><div><dt>Upfront</dt><dd>{money(plan.upfront_cost_pkr)}</dd></div><div><dt>Future bill</dt><dd>{plan.bill_after_solar_pkr === undefined ? "Not available" : `${money(plan.bill_after_solar_pkr / 12)}/month`}</dd></div><div><dt>Cash NPV</dt><dd>{money(plan.cash_npv_pkr)}</dd></div><div><dt>Payback</dt><dd>{plan.simple_payback_years === null ? "Beyond horizon" : `${plan.simple_payback_years.toFixed(1)} years`}</dd></div></dl></article>;
}

function ResultView({ currentModel, result, onEdit, analysisId, analysisEvent, collectionEnabled }: { currentModel?: string; result: CalculationResult; onEdit: () => void; analysisId: string | null; analysisEvent: ImpactAnalysisEvent | null; collectionEnabled: boolean | null }) {
  const [tab, setTab] = useState<ResultTab>("decision");
  const [sensitivity, setSensitivity] = useState<SensitivityResult | null>(null);
  const [uncertainty, setUncertainty] = useState<UncertaintyResult | null>(null);
  const [simulations, setSimulations] = useState(300);
  const [randomSeed, setRandomSeed] = useState(() => {
    const hash = result.report.configuration_hash;
    return hash ? Number.parseInt(hash.slice(0, 8), 16) % 2_147_483_648 : 12345;
  });
  const [analysisLoading, setAnalysisLoading] = useState<"sensitivity" | "uncertainty" | null>(null);
  const [analysisError, setAnalysisError] = useState("");
  useEffect(() => {
    const syncHash = () => {
      const requested = window.location.hash.slice(1);
      if (["decision", "compare", "battery", "bills", "risks", "advanced", "evidence"].includes(requested)) {
        setTab(requested as ResultTab);
      }
    };
    syncHash();
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);
  const report = result.report;
  const plan = report.primary_plan ?? report.selected_plan ?? report.closest_non_compliant_plan;
  const consumer = report.decision.consumer_decision;
  const verdict = consumer?.status ?? report.decision.overall_verdict;
  const tone = verdict.includes("NO") ? "risk" : verdict.includes("CONDITION") || verdict.includes("MAYBE") ? "warning" : "good";
  const monthlyBills = report.bill_ledger.map((row) => ({
    month: String(row.month).slice(0, 3),
    before: numberValue(row.bill_before_solar_pkr),
    after: numberValue(row.bill_after_solar_pkr),
  }));
  const energy = report.energy_ledger.map((row) => ({
    month: String(row.month).slice(0, 3),
    use: numberValue(row.consumption_kwh),
    solar: numberValue(row.generation_kwh),
    grid: numberValue(row.grid_import_kwh),
  }));
  const selected = report.primary_plan;
  const diagnosticOnly = !report.primary_plan;

  async function calculateSensitivity() {
    setAnalysisLoading("sensitivity");
    setAnalysisError("");
    try {
      setSensitivity(await runSensitivity(report.configuration));
    } catch (reason) {
      setAnalysisError(reason instanceof Error ? reason.message : "Sensitivity analysis could not be completed.");
    } finally {
      setAnalysisLoading(null);
    }
  }

  async function calculateUncertainty() {
    setAnalysisLoading("uncertainty");
    setAnalysisError("");
    try {
      setUncertainty(await runUncertainty(report.configuration, simulations, randomSeed));
    } catch (reason) {
      setAnalysisError(reason instanceof Error ? reason.message : "Uncertainty analysis could not be completed.");
    } finally {
      setAnalysisLoading(null);
    }
  }

  const reportChapters: { id: ResultTab; label: string; icon: typeof SunIcon }[] = [
    { id: "decision", label: "Recommendation", icon: SunIcon },
    { id: "compare", label: "Compare plans", icon: ChartIcon },
    { id: "battery", label: "Battery & backup", icon: BatteryIcon },
    { id: "bills", label: "Bills & energy", icon: FormIcon },
    { id: "risks", label: `Risks (${report.risks?.length ?? report.decision.main_risks.length})`, icon: ShieldIcon },
    { id: "advanced", label: "Sensitivity & Monte Carlo", icon: ChartIcon },
    { id: "evidence", label: "Evidence & downloads", icon: DownloadIcon },
  ];
  const openReportChapter = (next: ResultTab) => {
    setTab(next);
    window.history.replaceState(null, "", `#${next}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    window.requestAnimationFrame(() => { document.getElementById("report-chapter")?.focus({ preventScroll: true }); window.scrollTo({ top: 0, behavior: "instant" }); });
  };
  return <section className="results atlas-report" aria-live="polite">
    <header className="workspace-header results-header">
      <div><span className="eyebrow"><i />Your completed decision report</span><h1>My solar decision</h1></div>
      <div className="header-actions"><button type="button" className="button button-quiet" onClick={onEdit}>Edit inputs</button><button type="button" className="button button-dark" onClick={() => download("greeninvest-report.md", result.downloads.concise_report_markdown, "text/markdown")}>Export report <DownloadIcon /></button><span className="atlas-report-tag">Screening estimate</span></div>
    </header>

    <div className="atlas-report-layout">
      <aside className="atlas-report-index"><span className="atlas-guide-kicker">Explore your report</span>
        <nav className="result-tabs atlas-report-chapters" aria-label="Decision result sections">{reportChapters.map((chapter, index) => <button key={chapter.id} type="button" aria-label={chapter.label} aria-pressed={tab === chapter.id} className={tab === chapter.id ? "active" : ""} onClick={() => openReportChapter(chapter.id)}><span aria-hidden="true">{String(index + 1).padStart(2, "0")}</span><chapter.icon /><b>{chapter.label}</b><ArrowIcon /></button>)}</nav>
        <div className="atlas-report-reference"><ShieldIcon /><span>A decision aid, not a final engineering design. Keep your report and confirm site conditions with your installer.</span></div>
      </aside>
      <div className="atlas-report-content" id="report-chapter" tabIndex={-1}>
      {tab === "decision" && <>
    {currentModel && report.model_version !== currentModel && <div className="studio-diagnostic-note"><ShieldIcon/><p>This saved report uses an earlier decision model. <button type="button" className="text-button" onClick={onEdit}>Review inputs and recalculate</button> to use the current checks.</p></div>}
    <div className="atlas-overview-heading"><span>Your recommended pathway</span><span>{String(report.configuration.city ?? "Pakistan")}</span></div>
    <article className={`verdict verdict-${tone}`}>
      <div className="verdict-summary"><span className="eyebrow eyebrow-light"><i />Your overall decision</span>
        <strong className="verdict-word">{verdict === "YES" ? "INSTALL" : verdict === "NO" ? "DO NOT INSTALL" : verdict}</strong>
        <h2>{consumer?.headline ?? report.decision.headline}</h2>
        <p>{report.decision.recommended_configuration}</p>
      </div>
      <div className="verdict-next"><span>Recommended next step</span><p>{consumer?.recommended_action ?? report.decision.recommended_action}</p></div>
    </article>

    {verdict.includes("CONDITION") && !!consumer?.conditions?.length && <section className="verdict-checks" aria-label="Conditions to resolve">
      <h3>What needs checking</h3>
      <ul>{consumer.conditions.map((reason,i) => <li key={i}>{reason}</li>)}</ul>
    </section>}
    {verdict === "YES" && <section className="verdict-checks positive">
      <h3>Why this plan qualifies</h3>
      <p>{asText(consumer?.solar_decision?.explanation,"The plan meets the active screening requirements.")}</p>
      <p>Evidence confidence · {report.decision.confidence_level}. Check the site and final installed price before committing.</p>
    </section>}
    {diagnosticOnly && <div className="studio-diagnostic-note"><ShieldIcon /><p><b>No primary recommendation meets the active requirements.</b> Any configuration shown below is a diagnostic comparison, not a compliant installation recommendation. Review the failed constraints before proceeding.</p></div>}
    <InverterSizingSummary plan={plan} diagnosticOnly={diagnosticOnly} />

    <div className="studio-outcomes">
      <article className="studio-investment"><span>Estimated upfront investment</span><strong>{plan ? money(plan.upfront_cost_pkr, true) : "—"}</strong><p>Screening estimate. Confirm equipment, installation and applicable taxes in an itemised quote.</p></article>
      <article className="studio-bill-outcome"><span>Average future bill</span><strong>{plan?.bill_after_solar_pkr !== undefined ? money(plan.bill_after_solar_pkr / 12) : "—"}<small> / month</small></strong><p>Peak month: <b>{report.bill_target ? money(report.bill_target.actual_peak_bill_pkr) : monthlyBills.length ? money(Math.max(...monthlyBills.map((row) => row.after))) : "—"}</b>. An average target and a peak-month limit are different tests.</p>{report.bill_target && <div className={`studio-target-status ${report.bill_target.target_met === false ? "warning" : ""}`}><b>{report.bill_target.target_met === null ? "Informational bill outcome" : report.bill_target.target_met ? "Bill target met" : "Bill target not met"}</b><span>{report.bill_target.shortfall_message || report.bill_target.target_metric || "See Bills & energy for the charge assumptions."}</span></div>}</article>
    </div>

    </>}

    {tab === "decision" && <div className="result-section">
      <div className="result-two-column">
        <div><span className="section-index">Decision rationale</span><h2>What drove this answer</h2><div className="reason-list">{report.decision.main_reasons.map((reason, index) => <article key={`${reason}-${index}`}><span>{String(index + 1).padStart(2, "0")}</span><p>{reason}</p></article>)}</div></div>
        <aside className="next-steps"><span className="section-index section-index-light">Do this next</span><h3>Move forward with evidence.</h3><ol>{(consumer?.next_steps?.length ? consumer.next_steps : report.decision.recommended_actions).map((action) => <li key={action}><CheckIcon />{action}</li>)}</ol></aside>
      </div>
      <div className="component-grid atlas-component-decisions"><div className="atlas-input-heading"><span><ShieldIcon /></span><h3>Each part of your decision</h3></div>{report.decision.individual_verdicts.map((item) => <details className="component-card" key={item.key}><summary><StatusBadge value={item.status} /><div><h3>{item.label}</h3><p>{item.meaning}</p></div><span className="atlas-expand" aria-hidden="true">+</span></summary><dl><div><dt>Evidence</dt><dd>{item.evidence}</dd></div><div><dt>Do this</dt><dd>{item.action}</dd></div><div><dt>Could change</dt><dd>{item.changes_verdict}</dd></div></dl></details>)}</div>
    </div>}

    {tab === "compare" && <div className="result-section">
      <div className="section-heading compact"><span className="section-index">Plan comparison</span><div><h2>See the trade-offs, not just the winner</h2><p>The engine evaluates financial value, backup, bill targets, budget, roof and mandatory constraints separately. Identical cards mean one plan serves more than one role.</p></div></div>
      <div className="plan-grid">
        <PlanComparisonCard label="Primary recommendation" role="Your answer" plan={report.primary_plan} />
        <PlanComparisonCard label="Best financial value" role="Financial role" plan={report.financial_plan} />
        <PlanComparisonCard label="Backup-compliant option" role="Backup role" plan={report.backup_compliant_plan} />
        <PlanComparisonCard label="Combined compromise" role="Combined role" plan={report.combined_plan} />
        <PlanComparisonCard label="Closest non-compliant" role="Diagnostic only" plan={report.closest_non_compliant_plan} />
        <PlanComparisonCard label="Lowest modeled bill" role="Bill role" plan={report.recommendation_context?.lowest_bill_plan ?? null} />
      </div>
      {report.quote_assessment && <article className="quote-assessment"><div><StatusBadge value={report.quote_assessment.status} /><span>Installer quote verdict</span></div><h3>{report.quote_assessment.summary}</h3><p>{report.quote_assessment.recommended_action}</p><div className="sizing-strip"><div><span>Quoted solar</span><b>{report.quote_assessment.quoted_solar_size_kw.toFixed(1)} kW</b></div><div><span>Recommended solar</span><b>{report.quote_assessment.recommended_solar_size_kw === null ? "Not available" : `${report.quote_assessment.recommended_solar_size_kw.toFixed(1)} kW`}</b></div><div><span>Quoted total</span><b>{money(report.quote_assessment.quote_total_pkr)}</b></div><div><span>Price difference</span><b>{report.quote_assessment.price_difference_pkr === null ? "Not available" : money(report.quote_assessment.price_difference_pkr)}</b></div></div>{report.quote_assessment.issues.length > 0 && <p className="quote-issues">Issues found: {report.quote_assessment.issues.join(", ")}.</p>}</article>}
      {(report.failed_constraints.length > 0 || (report.recommendation_context?.conflict_messages.length ?? 0) > 0) && <div className="constraint-panel"><h3>Constraint conflicts the engine found</h3><ul>{[...report.failed_constraints, ...(report.recommendation_context?.conflict_messages ?? [])].map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>{report.recommendation_context?.additional_budget_required_pkr ? <p>Approximate additional budget required: <b>{money(report.recommendation_context.additional_budget_required_pkr)}</b></p> : null}</div>}
      {report.sizing && <div className="sizing-strip"><div><span>Load matched</span><b>{numberValue(report.sizing.load_matched_size_kw).toFixed(1)} kW</b></div><div><span>Fastest payback</span><b>{numberValue(report.sizing.fastest_payback_size_kw).toFixed(1)} kW</b></div><div><span>Highest NPV</span><b>{numberValue(report.sizing.highest_npv_size_kw).toFixed(1)} kW</b></div><div><span>Lowest export</span><b>{numberValue(report.sizing.lowest_export_size_kw).toFixed(1)} kW</b></div></div>}
      {(report.future_strategies?.length ?? 0) > 0 && <div className="future-panel"><div className="section-heading compact"><span className="section-index">Future load</span><div><h2>Expansion strategies</h2><p>Options for expected future air conditioners, EVs, equipment or household growth.</p></div></div><div className="plan-grid">{report.future_strategies?.map((strategy) => <article className="plan-card" key={strategy.strategy_code}><StatusBadge value={strategy.satisfies_future_power ? "Future power met" : "Power check needed"} /><h3>{strategy.label}</h3><strong>{strategy.start_year > 0 ? `Expand in year ${strategy.start_year}` : "Build now"}</strong><p>{strategy.explanation}</p><dl><div><dt>Strategy NPV</dt><dd>{money(strategy.npv_pkr)}</dd></div><div><dt>Incremental upfront</dt><dd>{money(strategy.incremental_upfront_cost_pkr)}</dd></div></dl></article>)}</div></div>}
    </div>}

    {tab === "battery" && <div className="result-section">
      <div className="section-heading compact"><span className="section-index">Storage decision</span><div><h2>Battery and outage protection</h2><p>Storage is separated from the solar verdict so a useful solar plan is not confused with a weak battery purchase.</p></div></div>
      <div className="evidence-panels">
        <article><span>Battery value</span><h3>{asText(consumer?.battery_financial_decision.status)}</h3><p>{asText(consumer?.battery_financial_decision.explanation)}</p></article>
        <article><span>Backup outcome</span><h3>{asText(consumer?.backup_decision.status)}</h3><p>{asText(consumer?.backup_decision.explanation)}</p></article>
        <article><span>Target duration</span><h3>{numberValue(consumer?.backup_decision.target_hours).toFixed(1)} hours</h3><p>Achievable estimate: {numberValue(consumer?.backup_decision.achievable_hours).toFixed(1)} hours under modeled conditions.</p></article>
      </div>
      {selected && selected.battery_size_kwh > 0 && <div className="battery-capacity-strip"><div><span>Nominal battery</span><b>{selected.battery_size_kwh.toFixed(1)} kWh</b></div><div><span>Everyday usable</span><b>{selected.battery_everyday_usable_capacity_kwh.toFixed(1)} kWh</b></div><div><span>Reserved backup</span><b>{selected.battery_reserved_backup_capacity_kwh.toFixed(1)} kWh</b></div><div><span>Available at outage start</span><b>{selected.battery_outage_start_available_kwh.toFixed(1)} kWh</b></div></div>}
      {report.battery_analysis && <BatteryCalculationDetails analysis={report.battery_analysis} />}
      {(report.backup_ladder?.length ?? 0) > 0 && <div className="backup-options"><h3>Backup options evaluated</h3><p>Compare the battery and inverter needed at different outage durations. These remain monthly screening estimates.</p><div className="tariff-table-wrap"><table><thead><tr><th>Load plan</th><th>Target</th><th>Battery</th><th>Battery inverter</th><th>Project cost</th><th>Budget</th></tr></thead><tbody>{report.backup_ladder?.map((option, index) => <tr key={`${option.load_plan_label}-${option.target_hours}-${index}`}><td>{option.load_plan_label}{option.appliances_to_remove ? <small>Remove: {option.appliances_to_remove}</small> : null}</td><td>{option.target_hours.toFixed(1)} h at {option.critical_load_kw.toFixed(1)} kW</td><td>{option.nominal_battery_required_kwh.toFixed(1)} kWh</td><td>{option.battery_inverter_continuous_kw.toFixed(1)} kW / {option.battery_inverter_surge_kw.toFixed(1)} kW surge</td><td>{money(option.estimated_project_cost_pkr)}</td><td><StatusBadge value={option.within_budget ? "Within budget" : "Over budget"} /></td></tr>)}</tbody></table></div></div>}
      {energy.length > 0 && <ChartCard title="Monthly demand, solar and grid energy" description="A monthly screening view—not an hourly outage simulation."><EnergyChart data={energy} /></ChartCard>}
    </div>}

    {tab === "bills" && <div className="result-section">
      <div className="section-heading compact"><span className="section-index">Expected outcome</span><div><h2>Your bill, month by month</h2><p>The estimate uses the displayed tariff assumptions. Other bill items can make the utility total higher.</p></div></div>
      {selected && <div className="result-metrics financial-metrics"><Metric label="First-year bill saving" value={money(selected.first_year_bill_savings_pkr)} note="Modeled annual reduction" /><Metric label="Cash NPV" value={money(selected.cash_npv_pkr)} note={`Over ${numberValue(report.configuration.analysis_years, 15)} years`} /><Metric label="Simple payback" value={selected.simple_payback_years === null ? "Beyond horizon" : `${selected.simple_payback_years.toFixed(1)} years`} note="Undiscounted screening payback" /><Metric label="IRR" value={selected.irr_percent === null ? "Not available" : `${selected.irr_percent.toFixed(1)}%`} note={selected.irr_is_ambiguous ? "Multiple or ambiguous cash-flow roots" : "Cash-project internal rate of return"} /><Metric label="Bill offset" value={`${selected.bill_offset_percent.toFixed(1)}%`} note={`${selected.grid_dependence_percent.toFixed(1)}% grid dependence`} /></div>}
      {report.bill_target && <article className={`bill-target ${report.bill_target.target_met === false ? "warning" : "good"}`}><div><StatusBadge value={report.bill_target.target_met === null ? "Informational" : report.bill_target.target_met ? "Target met" : "Target not met"} /><h3>{report.bill_target.target_metric ?? "Bill outcome"}</h3><p>{report.bill_target.shortfall_message || report.bill_target.battery_impact}</p></div><dl><div><dt>Evaluated bill</dt><dd>{money(report.bill_target.evaluated_bill_pkr)}</dd></div><div><dt>Actual modeled average</dt><dd>{money(report.bill_target.actual_average_bill_pkr)}</dd></div><div><dt>Actual modeled peak</dt><dd>{money(report.bill_target.actual_peak_bill_pkr)}{report.bill_target.peak_month ? ` · ${report.bill_target.peak_month}` : ""}</dd></div>{report.bill_target.additional_budget_needed_pkr !== null && <div><dt>Additional budget</dt><dd>{money(report.bill_target.additional_budget_needed_pkr)}</dd></div>}</dl></article>}
      {monthlyBills.length > 0 && <ChartCard title="Utility bill before and after solar" description="The gap is modeled bill reduction, not a guaranteed saving."><BillChart data={monthlyBills} /></ChartCard>}
      <div className="tariff-warning"><ShieldIcon /><div><b>Expect additional utility charges</b><p>Taxes, fuel-price and quarterly adjustments, duties, surcharges, service charges, arrears and other regulatory items may be added to your bill unless you entered them manually.</p></div></div>
      {!report.bill_reconciliation && !diagnosticOnly && <p className="pricing-source-note">No actual bill was compared. The baseline uses your electricity units and tariff.</p>}
      {report.bill_reconciliation && <article className={`reconciliation ${report.bill_reconciliation.material_gap ? "warning" : "good"}`}><div><span>Bill cross-check</span><h3>{report.bill_reconciliation.material_gap ? "Your entered bill and the tariff reconstruction differ materially" : "Your entered bill is reasonably aligned with the tariff reconstruction"}</h3><p>{asText(report.bill_reconciliation.warning)}</p></div><dl><div><dt>Entered</dt><dd>{money(report.bill_reconciliation.actual_bill_entered_pkr)}</dd></div><div><dt>Reconstructed</dt><dd>{money(report.bill_reconciliation.model_reconstructed_bill_pkr)}</dd></div><div><dt>Gap</dt><dd>{numberValue(report.bill_reconciliation.bill_reconstruction_gap_percent).toFixed(1)}%</dd></div></dl></article>}
      <FinancialCalculationDetails report={report} />
    </div>}

    {tab === "risks" && <div className="result-section">
      <div className="section-heading compact"><span className="section-index">Risk register</span><div><h2>What could change this answer</h2><p>Every item states the issue, the affected result and a practical response. Status is always written in text, never communicated by colour alone.</p></div></div>
      <div className="risk-grid">{(report.risks?.length ? report.risks : report.decision.main_risks.map((issue) => ({ category: "Decision risk", status: "Review", metric: "Screening result", issue, why_it_matters: issue, response: "Confirm this point with measured data or an itemised installer proposal.", affected_result: "Recommendation", approximate_impact: "" }))).map((risk, index) => <article className="risk-card" key={`${risk.category}-${index}`}><div><StatusBadge value={risk.status} /><span>{risk.category}</span></div><strong>{risk.metric}</strong><dl><div><dt>What is wrong</dt><dd>{risk.issue}</dd></div><div><dt>Why it matters</dt><dd>{risk.why_it_matters}</dd></div><div><dt>Affected result</dt><dd>{risk.affected_result || risk.metric}</dd></div><div><dt>Suggested response</dt><dd>{risk.response}</dd></div>{risk.approximate_impact && <div><dt>Recalculated impact</dt><dd>{risk.approximate_impact}</dd></div>}</dl></article>)}</div>
      {(report.validation?.length ?? 0) > 0 && <div className="validation-panel"><h3>Input checks</h3><p>Warnings do not stop the calculation; errors do.</p>{report.validation.map((item) => <article className={`validation-${item.level}`} key={`${item.code}-${item.field}`}><StatusBadge value={item.level} /><div><b>{item.message}</b><p>{item.response}</p></div></article>)}</div>}
      <div className="tariff-warning"><ShieldIcon /><div><b>Known model boundary</b><p>This is a monthly screening model. It checks appliance surge and inverter ratings, but it does not simulate hourly battery state of charge or actual outage timing.</p></div></div>
    </div>}

    {tab === "advanced" && <div className="result-section">
      <div className="section-heading compact"><span className="section-index">Advanced analysis</span><div><h2>Stress-test the exact selected plan</h2><p>These tools run only when you ask, so the normal recommendation stays fast. They support a screening decision; they do not turn a monthly model into an engineering design.</p></div></div>
      <div className="analysis-launch-grid">
        <article className="analysis-launch"><span>One driver at a time</span><h3>Sensitivity analysis</h3><p>Changes tariff, export value, quotation, demand, solar resource, shading and battery cost, then ranks the NPV range.</p><button type="button" className="button button-dark" onClick={calculateSensitivity} disabled={analysisLoading !== null}>{analysisLoading === "sensitivity" ? "Running sensitivity..." : "Run sensitivity analysis"}</button></article>
        <article className="analysis-launch"><span>Documented distributions</span><h3>Monte Carlo uncertainty</h3><p>Runs reproducible cases across resource, use, tariffs, exports, costs, degradation, replacement timing and financing.</p><div className="simulation-controls"><Field label="Simulated cases" note="100 to 5,000. More cases take longer."><input type="number" min={100} max={5000} step={100} value={simulations} onChange={(event) => setSimulations(Math.min(5000, Math.max(100, Math.round(numberValue(event.target.value, 300)))))} /></Field><Field label="Random seed" note="Keep this value to reproduce the same cases."><input type="number" min={0} max={2147483647} step={1} value={randomSeed} onChange={(event) => setRandomSeed(Math.min(2147483647, Math.max(0, Math.round(numberValue(event.target.value, 12345)))))} /></Field></div><button type="button" className="button button-dark" onClick={calculateUncertainty} disabled={analysisLoading !== null}>{analysisLoading === "uncertainty" ? `Running ${simulations.toLocaleString()} cases...` : "Run Monte Carlo simulation"}</button></article>
      </div>
      {analysisLoading && <div className="analysis-progress" role="status"><span /><div><b>{analysisLoading === "sensitivity" ? "Testing the main assumptions" : `Running ${simulations.toLocaleString()} documented cases`}</b><p>This analysis is separate from your saved recommendation. Please keep this page open.</p></div></div>}
      {analysisError && <div className="form-error" role="alert">{analysisError}</div>}
      {sensitivity && <div className="analysis-result"><div className="section-heading compact"><span className="section-index">Sensitivity result</span><div><h2>The widest tested NPV ranges</h2><p>A wide range identifies an assumption that deserves stronger evidence before purchase.</p></div></div>{sensitivity.rows.length > 0 && <ChartCard title="NPV under lower, selected and upper cases" description="Only one input changes at a time."><SensitivityChart data={sensitivity.rows} /></ChartCard>}<div className="analysis-summary"><b>{sensitivity.top_driver?.Driver ?? "No driver"} has the widest tested range</b><span>{sensitivity.top_driver ? money(sensitivity.top_driver["NPV swing"]) : "Not available"}</span><p>{sensitivity.warning}</p></div><button type="button" className="download-card standalone" onClick={() => download("greeninvest-sensitivity.csv", sensitivity.download_csv, "text/csv")}><DownloadIcon /><span><b>Download sensitivity results</b><small>Every tested driver and NPV case.</small></span><ArrowIcon /></button></div>}
      {sensitivity && <SensitivityCalculationDetails result={sensitivity} />}
      {uncertainty && <div className="analysis-result"><div className="section-heading compact"><span className="section-index">Monte Carlo result</span><div><h2>Range across {uncertainty.summary.valid_runs.toLocaleString()} valid cases</h2><p>Estimated frequencies across stated screening distributions, not guaranteed probabilities or forecasts.</p></div></div><div className="result-metrics analysis-metrics"><Metric label="Positive NPV frequency" value={uncertainty.summary.positive_npv_frequency_percent === null ? "Not available" : `${uncertainty.summary.positive_npv_frequency_percent.toFixed(1)}%`} note={`Approx. 95% interval ${numberValue(uncertainty.summary.confidence_interval_low_percent).toFixed(1)}%–${numberValue(uncertainty.summary.confidence_interval_high_percent).toFixed(1)}%`} /><Metric label="Downside NPV (P10)" value={money(uncertainty.summary.npv_p10_pkr)} note="10th-percentile screened outcome" /><Metric label="Median NPV" value={money(uncertainty.summary.npv_median_pkr)} note="Middle screened outcome" /><Metric label="Upside NPV (P90)" value={money(uncertainty.summary.npv_p90_pkr)} note="90th-percentile screened outcome" /><Metric label="Valid / failed" value={`${uncertainty.summary.valid_runs.toLocaleString()} / ${uncertainty.summary.failed_runs.toLocaleString()}`} note={uncertainty.summary.convergence_indicator} /></div>{uncertainty.npv_values.length > 0 && <ChartCard title="Distribution of screened cash NPV" description={`Random seed ${uncertainty.summary.random_seed}; ${uncertainty.summary.requested_runs.toLocaleString()} requested cases.`}><UncertaintyHistogram values={uncertainty.npv_values} /></ChartCard>}<div className="analysis-summary"><b>What the range says</b><span>Payback within target: {uncertainty.summary.payback_within_target_frequency_percent === null ? "Not available" : `${uncertainty.summary.payback_within_target_frequency_percent.toFixed(1)}%`}</span><p>Post-solar annual bill P10 / median / P90: {money(uncertainty.summary.annual_bill_p10_pkr)} / {money(uncertainty.summary.annual_bill_median_pkr)} / {money(uncertainty.summary.annual_bill_p90_pkr)}.</p>{uncertainty.summary.leading_drivers.length > 0 && <p>Leading sampled NPV drivers: {uncertainty.summary.leading_drivers.map((driver) => driver.replaceAll("_", " ")).join(", ")}.</p>}<p>{uncertainty.summary.warning}</p></div><div className="download-grid"><DownloadCard title="All simulated cases" note="Complete reproducible run table." onClick={() => download("greeninvest-uncertainty-runs.csv", uncertainty.downloads.runs_csv, "text/csv")} /><DownloadCard title="All sampled inputs" note="Every random input used in each case." onClick={() => download("greeninvest-sampled-inputs.csv", uncertainty.downloads.sampled_inputs_csv, "text/csv")} /></div><details className="advanced-details"><summary>Uncertainty distributions and rationale <span>{uncertainty.assumption_definitions.length} documented drivers</span></summary><div className="tariff-table-wrap"><table><thead><tr><th>Variable</th><th>Distribution</th><th>Range</th><th>Rationale</th></tr></thead><tbody>{uncertainty.assumption_definitions.map((row, index) => <tr key={`${String(row.Variable)}-${index}`}><td>{String(row.Variable)}</td><td>{String(row.Distribution)}</td><td>{String(row.Lower)} / {String(row.Central)} / {String(row.Upper)}</td><td>{String(row.Rationale)}</td></tr>)}</tbody></table></div></details></div>}
      {uncertainty && <UncertaintyCalculationDetails result={uncertainty} />}
    </div>}

    {tab === "evidence" && <div className="result-section">
      <div className="section-heading compact"><span className="section-index">Audit trail</span><div><h2>Evidence you can keep</h2><p>Download the assumptions and exact result before comparing installer proposals.</p></div></div>
      {report.confidence && <div className="confidence-grid">{Object.values(report.confidence).filter(Boolean).map((item) => <article key={item.name}><StatusBadge value={`${item.level} confidence`} /><h3>{item.name}</h3><p>{item.reason}</p><span>Improve it</span><small>{item.improvement}</small></article>)}</div>}
      <div className="audit-strip"><div><span>Generated candidates</span><b>{numberValue(report.candidate_counts.generated_candidates).toLocaleString()}</b></div><div><span>Fully evaluated</span><b>{numberValue(report.candidate_counts.fully_evaluated).toLocaleString()}</b></div><div><span>Fully compliant</span><b>{numberValue(report.candidate_counts.fully_compliant).toLocaleString()}</b></div><div><span>Retained evidence</span><b>{numberValue(report.candidate_counts.full_evaluations_retained).toLocaleString()}</b></div></div>
      <AuditCalculationDetails report={report} />
      <div className="download-grid">
        <DownloadCard title="Plain-language report" note="Easy to read or share." onClick={() => download("greeninvest-report.md", result.downloads.concise_report_markdown, "text/markdown")} />
        <DownloadCard title="Full evidence report" note="Complete machine-readable result." onClick={() => download("greeninvest-evidence.json", result.downloads.report_json ?? JSON.stringify(report, null, 2), "application/json")} />
        <DownloadCard title="Configuration" note="Every assumption used." onClick={() => download("greeninvest-configuration.json", result.downloads.configuration_json, "application/json")} />
        <DownloadCard title="Summary table" note="Open in a spreadsheet." onClick={() => download("greeninvest-summary.csv", result.downloads.summary_csv, "text/csv")} />
        {result.downloads.saved_exact_plan_json && <DownloadCard title="Exact saved plan" note="Frozen result with integrity evidence." onClick={() => download("greeninvest-saved-plan.json", result.downloads.saved_exact_plan_json ?? "", "application/json")} />}
      </div>
      <div className="limitations"><h3>What this estimate does not replace</h3><ul>{report.limitations.map((item) => <li key={item}>{item}</li>)}</ul><p>Reference: {report.configuration_hash ?? "No primary configuration"} · Model {report.model_version}</p></div>
    </div>}

    {tab === "decision" && <ImpactFeedback analysisId={analysisId} analysisEvent={analysisEvent} collectionEnabled={collectionEnabled} />}
      </div>
    </div>
  </section>;
}

function ChartCard({ title, description, children }: { title: string; description: string; children: React.ReactNode }) {
  return <article className="chart-card"><div><h3>{title}</h3><p>{description}</p></div>{children}</article>;
}

function DownloadCard({ title, note, onClick }: { title: string; note: string; onClick: () => void }) {
  return <button type="button" className="download-card" onClick={onClick}><DownloadIcon /><span><b>{title}</b><small>{note}</small></span><ArrowIcon /></button>;
}

export function Calculator() {
  const [mode, setMode] = useState<Journey>("recommend");
  const [modeResolved, setModeResolved] = useState(false);
  const [step, setStep] = useState<Step>(0);
  const [input, setInput] = useState<CalculationInput>({ ...initialInput });
  const [monthlyDetail, setMonthlyDetail] = useState(false);
  const [storageIssue,setStorageIssue] = useState(false);
  const detailed = input.estimate_mode === DETAILED;
  const inventory = useMemo(() => household(input.appliance_entries), [input.appliance_entries]);
  const effective = detailed ? { ...input, monthly_consumption_kwh: inventory.months,
    critical_load_kw: inventory.running, critical_surge_load_kw: inventory.surge } : input;
  const [meta, setMeta] = useState<Meta | null>(null);
  const [expertOverrides, setExpertOverrides] = useState("{}");
  const [job, setJob] = useState<Job | null>(null);
  const [result, setResult] = useState<CalculationResult | null>(null);
  const [analysisId, setAnalysisId] = useState<string | null>(null);
  const [impactEvent, setImpactEvent] = useState<ImpactAnalysisEvent | null>(null);
  const [impactCollectionEnabled, setImpactCollectionEnabled] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  const [restored, setRestored] = useState(false);
  const alive = useRef(true);

  useEffect(() => {
    const resolvedMode: Journey = new URLSearchParams(window.location.search).get("mode") === "quote" ? "quote" : "recommend";
    setMode(resolvedMode);
    setInput((current) => ({ ...current, decision_mode: resolvedMode === "quote" ? "Check an installer quotation" : "Recommend a system for me" }));
    setModeResolved(true);
  }, []);

  useEffect(() => {
    if (!modeResolved) return;
    alive.current = true;
    const restoredMode = new URLSearchParams(window.location.search).get("mode") === "quote" ? "quote" : "recommend";
    try {
      const stored = readLocal(DRAFT_KEY);
      if (stored) {
        const { monthEditor, ...values } = JSON.parse(stored);
        const merged = checkedInput(values, initialInput);
        merged.decision_mode = restoredMode === "quote" ? "Check an installer quotation" : "Recommend a system for me";
        setMonthlyDetail(!!monthEditor);
        const months = merged.monthly_consumption_kwh;
        const wasFlattenedByV4 = monthEditor === undefined && merged.estimate_mode !== DETAILED
          && merged.customer_type !== "Custom profile"
          && months.every((value) => Math.abs(value - months[0]) < 0.001);
        if (EXPLICIT_BILL_TARGET_MODES.has(merged.bill_target_mode)) {
          // Earlier web builds silently stored explicit bill limits as
          // informational. Migrate those drafts so a stated maximum is a real
          // guardrail instead of a label the recommendation may exceed.
          merged.bill_target_requirement_mode = "mandatory";
        }
        if (wasFlattenedByV4) {
          merged.monthly_consumption_kwh = seasonalMonthly(months[0], merged.customer_type);
          merged.quick_monthly_consumption_kwh = merged.monthly_consumption_kwh;
        }
        setInput(merged);
      }
    } catch { setError("The saved draft was unreadable. Please check the default inputs."); }
    try {
      const storedResult = readLocal(RESULT_KEY);
      if (storedResult) setResult(JSON.parse(storedResult) as CalculationResult);
      setAnalysisId(readLocal(IMPACT_ANALYSIS_KEY));
      const storedImpactEvent = readLocal(IMPACT_EVENT_KEY);
      if (storedImpactEvent) {
        setImpactEvent(JSON.parse(storedImpactEvent) as ImpactAnalysisEvent);
      }
      const storedImpactStatus = readLocal(IMPACT_STATUS_KEY);
      if (storedImpactStatus !== null) setImpactCollectionEnabled(storedImpactStatus === "enabled");
    } catch { /* A corrupt browser draft should never block the calculator. */ }
    setRestored(true);
    getMeta().then((data) => { if (alive.current) setMeta(data); }).catch((reason: Error) => { if (alive.current) setError(reason.message); });
    return () => { alive.current = false; };
  }, [modeResolved]);

  useEffect(() => {
    if (!restored) return;
    const save = () => setStorageIssue(!persist(DRAFT_KEY, JSON.stringify({...input,monthEditor:monthlyDetail})));
    const timer = window.setTimeout(save, 160);
    window.addEventListener("pagehide", save);
    return () => { clearTimeout(timer); window.removeEventListener("pagehide",save); };
  }, [input, monthlyDetail, restored]);

  useEffect(() => {
    if (result) return;
    const syncHash = () => {
      const requested = window.location.hash.slice(1);
      if (["battery", "compare", "risks"].includes(requested)) setStep(3);
      if (["advanced", "evidence"].includes(requested)) setStep(4);
      if (requested === "bills") setStep(1);
    };
    syncHash();
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, [result]);

  const averageUse = effective.monthly_consumption_kwh.reduce((total,value) => total+value,0) / 12;
  const update = <K extends keyof CalculationInput>(key: K, value: CalculationInput[K]) => setInput((current) => ({ ...current, [key]: value }));
  const updateBillTargetMode = (mode: string) => setInput((current) => ({
    ...current,
    bill_target_mode: mode,
    bill_target_requirement_mode: billTargetRequirementFor(mode),
  }));
  const updateAverage = (value: number) => {
    const monthly = seasonalMonthly(value, input.customer_type, meta?.seasonal_profiles);
    setInput((current) => ({ ...current, monthly_consumption_kwh: monthly, quick_monthly_consumption_kwh: monthly }));
  };
  const updateCustomerType = (customerType: string) => setInput((current) => {
    if (monthlyDetail || detailed) return { ...current, customer_type: customerType };
    const average = current.monthly_consumption_kwh.reduce((total, value) => total + value, 0) / 12;
    const monthly = seasonalMonthly(average, customerType, meta?.seasonal_profiles);
    return { ...current, customer_type: customerType, monthly_consumption_kwh: monthly, quick_monthly_consumption_kwh: monthly };
  });
  const updateMonth = (index: number, value: number) => setInput((current) => {
    const monthly = [...current.monthly_consumption_kwh];
    monthly[index] = Math.max(0, value);
    return { ...current, monthly_consumption_kwh: monthly, quick_monthly_consumption_kwh: monthly };
  });

  function changeJourney(journey: Journey) {
    setMode(journey);
    setStep(0);
    setError("");
    setInput((current) => ({ ...current, decision_mode: journey === "quote" ? "Check an installer quotation" : "Recommend a system for me" }));
    window.history.replaceState(null, "", `?mode=${journey}`);
  }

  async function calculate() {
    if (job) return;
    if (input.bill_target_mode === "Target bill-reduction percentage" && input.current_average_monthly_bill_pkr <= 0)
      return setError("Enter a current monthly bill in Bill goal to calculate a percentage reduction.");
    if (detailed && !inventory.yearly) return setError("Add a current appliance in Electricity use or select a bill-based estimate.");
    if (detailed && input.backup_requirement_mode !== "not_required" && !inventory.running)
      return setError("Mark at least one appliance to keep on during outages, or turn off backup in Design limits.");
    setError("");
    setResult(null);
    let overrides: Record<string, unknown> = {};
    try {
      overrides = JSON.parse(expertOverrides) as Record<string, unknown>;
      if (!overrides || Array.isArray(overrides) || typeof overrides !== "object") throw new Error();
    } catch {
      setError("Expert configuration overrides must be a valid JSON object.");
      return;
    }
    try {
      const calculationInput = { ...effective, appliance_entries: detailed ? input.appliance_entries : [], ...overrides } as CalculationInput;
      let current: Job;
      if (meta?.calculation_mode === "synchronous") {
        setJob({
          job_id: "direct-calculation",
          status: "running",
          stage: "Screening system configurations",
          progress_detail: "Running the complete decision engine in one secure request.",
          elapsed_seconds: 0,
          cached: false,
        });
        current = await createSynchronousCalculation(calculationInput);
        if (!alive.current) return;
        setJob(current);
      } else {
        setJob({ job_id: "submitting-calculation", status: "queued", stage: "Preparing your decision", progress_detail: "Submitting your inputs to the calculation engine.", elapsed_seconds: 0, cached: false });
        current = await createCalculation(calculationInput);
        if (!alive.current) return;
        setJob(current);
        const deadline = Date.now() + 10 * 60_000;
        while (current.status === "queued" || current.status === "running") {
          if (Date.now() > deadline) throw new Error("The calculation timed out. Your inputs are still here. Please retry.");
          await wait(650);
          if (!alive.current) return;
          current = await getCalculation(current.job_id);
          if (!alive.current) return;
          setJob(current);
        }
      }
      if (current.status === "failed") throw new Error(current.error ?? "The calculation could not be completed.");
      if (!current.result) throw new Error("The calculation completed without a report.");
      if (!alive.current) return;
      setResult(current.result);
      persist(RESULT_KEY, JSON.stringify(current.result));
      const completedAnalysisId = anonymousId();
      setAnalysisId(completedAnalysisId);
      setImpactCollectionEnabled(null);
      persist(IMPACT_ANALYSIS_KEY, completedAnalysisId);
      const completedReport = current.result.report;
      const completedPlan = completedReport.primary_plan ?? completedReport.selected_plan ?? completedReport.closest_non_compliant_plan;
      const completedVerdict = completedReport.decision.consumer_decision?.status ?? completedReport.decision.overall_verdict;
      const completedImpactEvent: ImpactAnalysisEvent = {
        analysis_id: completedAnalysisId,
        session_id: anonymousSessionId(),
        city: String(calculationInput.city || 'Not specified'),
        customer_type: String(calculationInput.customer_type || 'Custom profile'),
        journey: mode,
        verdict: completedVerdict,
        selected_solar_kw: numberValue(completedPlan?.system_size_kw),
        selected_battery_kwh: numberValue(completedPlan?.battery_size_kwh),
        system_value_pkr: numberValue(completedPlan?.upfront_cost_pkr),
        solar_sizes_evaluated: numberValue(completedReport.candidate_counts.solar_sizes_generated),
        battery_sizes_evaluated: numberValue(completedReport.candidate_counts.battery_sizes_generated),
        configurations_evaluated: numberValue(completedReport.candidate_counts.fully_evaluated),
      };
      setImpactEvent(completedImpactEvent);
      persist(
        IMPACT_EVENT_KEY,
        JSON.stringify(completedImpactEvent),
      );
      queueImpactAnalysis(completedImpactEvent);
      void flushPendingImpactAnalyses().then(({ status }) => {
        if (!status) return;
        if (!alive.current) return;
        setImpactCollectionEnabled(status.enabled);
        persist(IMPACT_STATUS_KEY, status.enabled ? "enabled" : "disabled");
      }).catch(() => {
        if (!alive.current) return;
        setImpactCollectionEnabled(false);
        persist(IMPACT_STATUS_KEY, "disabled");
      });
      window.scrollTo({ top: 0, behavior: "instant" });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The calculation could not be completed.");
    } finally {
      setJob(null);
    }
  }

  async function importPlan(file: File) {
    try {
      const payload = JSON.parse(await file.text()) as Record<string, unknown>;
      const config = (payload.exact_configuration ?? payload.configuration ?? payload) as Partial<CalculationInput>;
      // Old imports must not silently inherit the current draft's new price mix.
      const pricingKeys = ["equipment_price_tier", "market_snapshot_id", "market_panel_id", "market_pv_inverter_id", "market_hybrid_id", "market_battery_id", "manual_panel_rate", "manual_pv_inverter_rate", "manual_hybrid_rate", "manual_battery_rate", "additional_charge_pkr_kwh"] as const;
      const pricingDefaults = Object.fromEntries(pricingKeys.map((key) => [key, initialInput[key]]));
      const imported = checkedInput(config, {...input, ...pricingDefaults, estimate_mode:QUICK, appliance_entries:[]});
      imported.equipment_pricing_mode = config.equipment_pricing_mode ?? "catalogue";
      if (imported.estimate_mode === DETAILED) imported.monthly_consumption_kwh = imported.quick_monthly_consumption_kwh;
      else imported.quick_monthly_consumption_kwh = imported.monthly_consumption_kwh;
      setInput(imported);
      setMonthlyDetail(true);
      setError("");
    } catch {
      setError("That file is not a readable GreenInvest configuration or saved plan.");
    }
  }

  function editInputs() {
    persist(RESULT_KEY,null);
    setResult(null);
    window.history.replaceState(null, "", `?mode=${mode}`);
  }
  if (result) return <WorkspaceShell hasResult><ReportBoundary edit={editInputs}><ResultView currentModel={meta?.model_version} result={result} analysisId={analysisId} analysisEvent={impactEvent} collectionEnabled={impactCollectionEnabled} onEdit={editInputs}/></ReportBoundary></WorkspaceShell>;

  const goToChapter = (next: Step) => {
    setStep(next);
    window.requestAnimationFrame(() => {
      document.getElementById("chapter-heading")?.focus({ preventScroll: true });
      window.scrollTo({ top: 0, behavior: "instant" });
    });
  };
  return <WorkspaceShell>
    <section className="calculator atlas-calculator" inert={job ? true : undefined}>
      <aside className="atlas-guide">
        <span className="atlas-guide-kicker">{mode === "quote" ? "Your installer quote, considered" : "Your solar decision"}</span>
        <h2>Good decisions<br />start with you.</h2>
        <p>A few focused chapters. One considered answer for your property, your use and your priorities.</p>
        <nav className="atlas-chapters" aria-label="Calculator progress">
          {CHAPTERS.map((chapter, index) => <button type="button" key={chapter.label} aria-label={chapter.label} aria-current={step === index ? "step" : undefined} className={step === index ? "active" : ""} onClick={() => goToChapter(index as Step)}><span>{String(index + 1).padStart(2, "0")}</span><div><b>{chapter.label}</b>{step === index && <small>Current chapter</small>}</div><chapter.icon /></button>)}
        </nav>
        <div className="atlas-guide-bottom"><span>Choose your starting point</span><div className="studio-journey-switch" aria-label="Calculation journey"><button type="button" aria-pressed={mode === "recommend"} onClick={() => changeJourney("recommend")}>Recommend a system</button><button type="button" aria-pressed={mode === "quote"} onClick={() => changeJourney("quote")}>Check an installer quote</button></div><p><ShieldIcon />{storageIssue ? "Storage unavailable. Keep this page open." : "Your draft stays on this device."}</p></div>
      </aside>
      <div className="atlas-workarea">
        <header className="atlas-question"><div><span>Chapter {String(step + 1).padStart(2, "0")} / 06</span><span>{mode === "quote" ? "Quote check" : "System recommendation"}</span></div><h1 id="chapter-heading" tabIndex={-1}>{CHAPTERS[step].title}</h1><p>{CHAPTERS[step].copy}</p></header>
        <div className={`atlas-inputs atlas-inputs-${step}`}>
          {step === 0 && <ContextStep mode={mode} input={input} meta={meta} update={update} updateCustomerType={updateCustomerType} />}
          {step === 1 && <EnergyStep inventory={inventory} change={rows => update("appliance_entries",rows)} choose={mode => {
            update("estimate_mode",mode === "devices" ? DETAILED : QUICK);
            if (mode !== "devices") setMonthlyDetail(mode === "months");
            setError("");
          }} input={input} averageUse={averageUse} monthlyDetail={monthlyDetail} updateAverage={updateAverage} updateMonth={updateMonth} />}
          {step === 2 && <BillGoalStep input={input} update={update} updateBillTargetMode={updateBillTargetMode} meta={meta} />}
          {step === 3 && <GuardrailsStep input={effective} update={update} expertOverrides={expertOverrides} setExpertOverrides={setExpertOverrides} importPlan={importPlan} />}
          {step === 4 && <EquipmentPricing input={input} update={update} />}
          {step === 5 && <ReviewStep input={effective} mode={mode} averageUse={averageUse} onEdit={goToChapter} expertOverrides={expertOverrides} />}
        </div>
        {error && <div className="form-error" role="alert">{error}</div>}
        <div className="form-nav atlas-form-nav">
          {step > 0 ? <button type="button" className="button button-quiet" onClick={() => goToChapter((step - 1) as Step)}>Back</button> : <span className="atlas-private-note">No name or account number needed.</span>}
          <small>Chapter {step + 1} of 6</small>
          {step < 5 ? <button type="button" className="button button-dark" onClick={() => goToChapter((step + 1) as Step)}>Continue <ArrowIcon /></button> : <button type="button" className="button button-calculate" onClick={calculate}><SunIcon />Calculate my decision</button>}
        </div>
      </div>
    </section>
    {job && <CalculationProgress job={job} />}
  </WorkspaceShell>;
}

function WorkspaceShell({ hasResult = false, children }: { hasResult?: boolean; children: React.ReactNode }) {
  return <div className={`workspace-shell studio-workspace atlas-workspace ${hasResult ? "atlas-report-workspace" : ""}`}>
    <main className="workspace-main"><header className="studio-product-bar"><Brand /><span>Decision studio <i />{hasResult ? "Your report" : "Guided workspace"}</span></header>{children}<footer className="studio-workspace-footer"><span>GreenInvest Pakistan · Screening support, not a final engineering design.</span><Link href="/impact/">View project impact <ArrowIcon /></Link></footer></main>
  </div>;
}

function ContextStep({ mode, input, meta, update, updateCustomerType }: { mode: Journey; input: CalculationInput; meta: Meta | null; update: <K extends keyof CalculationInput>(key: K, value: CalculationInput[K]) => void; updateCustomerType: (value: string) => void }) {
  const category = tariffCategory(input.customer_type);
  const largeSystem = isLargeSystemCustomer(input.customer_type);
  return <div className="step-content">
    <div className="atlas-input-heading"><span>01</span><h2>Your setting</h2></div>
    <div className="atlas-property-types" role="group" aria-label="Common property categories">{[{ value: "Household", label: "Home", note: "Everyday living", icon: HomeIcon }, { value: "Commercial", label: "Business", note: "Commercial use", icon: ChartIcon }, { value: "Industrial", label: "Industry", note: "Larger operations", icon: FormIcon }].map((property) => <button type="button" key={property.value} aria-pressed={input.customer_type === property.value} onClick={() => updateCustomerType(property.value)}><property.icon /><b>{property.label}</b><span>{property.note}</span>{input.customer_type === property.value && <CheckIcon className="atlas-property-check" />}</button>)}</div>
    <div className="field-grid">
      <CitySearch cities={meta?.cities ?? []} value={input.city} onChange={(city) => update("city", city)} />
      <Field label="Property type"><select value={input.customer_type} onChange={(event) => updateCustomerType(event.target.value)}>{["Household", "Commercial", "Industrial", "School", "Office", "Shop", "Clinic", "Small industry", "Custom profile"].map((item) => <option key={item}>{item}</option>)}</select></Field>
    </div>
    <div className="atlas-input-heading"><span>02</span><h2>Your electricity connection</h2></div>
    <div className="tariff-context-card"><span className="section-index">{category} tariff</span>{category === "Residential" ? <Field label="Connection phase" note="Sets the supplied fixed monthly charge: PKR 75 single-phase or PKR 150 three-phase."><select value={input.residential_connection_phase} onChange={(event) => update("residential_connection_phase", event.target.value)}><option>Single-phase</option><option>Three-phase</option></select></Field> : <><NumberField label="Sanctioned / connected load" value={input.connection_load_kw} onChange={(value) => update("connection_load_kw", value)} suffix="kW" min={0.1} max={10_000} step={input.connection_load_kw >= 100 ? 10 : 0.5} note="Use the kW figure on the bill. It selects the commercial or industrial category and fixed charge." /><p className="large-system-note"><b>Large-project screening enabled.</b> GreenInvest can evaluate up to 4 MW solar, 100 MWh storage and 6 MW of continuous battery-inverter capacity using restrained volume pricing.</p></>}{category === "Industrial" && <label className="toggle-row"><input type="checkbox" checked={input.industrial_time_of_use_meter} onChange={(event) => update("industrial_time_of_use_meter", event.target.checked)} /><span><b>Time-of-use meter</b><small>Use the supplied peak and off-peak rates. Turn this off to use the listed regular industrial rate.</small></span></label>}</div>
    {mode === "quote" && <div className="quote-box"><div className="subheading"><span>Installer proposal</span><h3>What have you been offered?</h3></div><div className="field-grid three"><NumberField label="Quoted solar size" value={input.selected_system_size_kw} onChange={(value) => update("selected_system_size_kw", value)} suffix="kW" max={LARGE_SOLAR_LIMIT_KW} step={largeSystem ? 10 : 0.1} /><NumberField label="Total solar quote" value={input.solar_quote_pkr} onChange={(value) => update("solar_quote_pkr", value)} prefix="PKR" step={largeSystem ? 1_000_000 : 10_000} /><NumberField label="Inverter rating" value={input.inverter_rating_kw} onChange={(value) => update("inverter_rating_kw", value)} suffix="kW" max={LARGE_INVERTER_LIMIT_KW} step={largeSystem ? 10 : 0.1} /></div><div className="field-grid"><NumberField label="Panel wattage" value={input.quote_panel_wattage} onChange={(value) => update("quote_panel_wattage", value)} suffix="W" step={5} /><NumberField label="Panel quantity" value={input.quote_panel_quantity} onChange={(value) => update("quote_panel_quantity", Math.round(value))} step={1} /></div><div className="field-grid"><NumberField label="Quoted battery capacity" value={input.battery_required ? input.battery_size_kwh : 0} onChange={(value) => { update("battery_size_kwh", value); update("battery_required", value > 0); update("battery_purpose", value > 0 ? "Financial savings and backup" : "No battery"); }} suffix="kWh" max={LARGE_STORAGE_LIMIT_KWH} step={largeSystem ? 100 : 0.5} note="Leave at zero for a solar-only proposal." /><NumberField label="Battery component quote" value={input.battery_required ? input.battery_total_cost_pkr : 0} onChange={(value) => update("battery_total_cost_pkr", value)} prefix="PKR" step={largeSystem ? 1_000_000 : 10_000} /></div><div className="field-grid three"><Field label="Panel brand"><input value={input.quote_panel_brand} onChange={(event) => update("quote_panel_brand", event.target.value)} placeholder="Optional" /></Field><Field label="Inverter brand"><input value={input.quote_inverter_brand} onChange={(event) => update("quote_inverter_brand", event.target.value)} placeholder="Optional" /></Field><Field label="Battery brand"><input value={input.quote_battery_brand} onChange={(event) => update("quote_battery_brand", event.target.value)} placeholder="Optional" /></Field></div></div>}
  </div>;
}

function EnergyStep({ inventory, change, choose, input, averageUse, monthlyDetail, updateAverage, updateMonth }: { input: CalculationInput; averageUse: number; monthlyDetail: boolean; inventory: ReturnType<typeof household>; change: (rows: Appliance[]) => void; choose: (mode: "devices" | "months" | "typical") => void; updateAverage: (value: number) => void; updateMonth: (index: number, value: number) => void }) {
  const peakUse = Math.max(...input.monthly_consumption_kwh, 1);
  return <div className="step-content">
    <div className="segmented energy-modes">
      {([["typical","Typical month"],["months","12-month detail"],["devices","Appliances"]] as const).map(([mode,label]) => {
        const active = mode === (input.estimate_mode === DETAILED ? "devices" : monthlyDetail ? "months" : "typical");
        return <button key={mode} type="button" aria-pressed={active} className={active ? "active" : ""} onClick={() => choose(mode)}>{label}</button>;
      })}
    </div>
    {input.estimate_mode === DETAILED ? <AppliancePlanner rows={input.appliance_entries} change={change} summary={inventory}/> : !monthlyDetail ? <><NumberField label="Average monthly electricity use" value={Math.round(averageUse)} onChange={updateAverage} suffix="units (kWh)" step={10} note="We preserve this exact 12-month average and shape winter and summer use for your property type." /><div className="seasonal-preview"><div><span>Seasonal profile applied</span><b>{input.customer_type}</b><p>Lower and higher months are generated around your {Math.round(averageUse).toLocaleString()}-unit average. Open 12-month detail to change any month.</p></div><div className="season-bars" aria-label={`Monthly profile averaging ${Math.round(averageUse)} units`}>{MONTHS.map((month, index) => <span key={month} title={`${month}: ${Math.round(input.monthly_consumption_kwh[index])} kWh`}><i style={{ height: `${Math.max(12, input.monthly_consumption_kwh[index] / peakUse * 100)}%` }} /><small>{month}</small><b>{Math.round(input.monthly_consumption_kwh[index])}</b></span>)}</div></div></> : <><div className="detail-summary"><b>12-month average: {Math.round(averageUse).toLocaleString()} units</b><span>These values replace the automatic {input.customer_type.toLowerCase()} seasonal shape.</span></div><div className="month-grid">{MONTHS.map((month, index) => <NumberField key={month} label={month} value={Number(input.monthly_consumption_kwh[index].toFixed(1))} onChange={(value) => updateMonth(index, value)} suffix="kWh" step={10} />)}</div></>}
  </div>;
}

function BillGoalStep({ input, update, updateBillTargetMode, meta }: { input: CalculationInput; update: <K extends keyof CalculationInput>(key: K, value: CalculationInput[K]) => void; updateBillTargetMode: (mode: string) => void; meta: Meta | null }) {
  const category = tariffCategory(input.customer_type);
  const loadSchedule = category === "Commercial" ? meta?.tariff.commercial : meta?.tariff.industrial;
  return <div className="step-content">
    <div className="atlas-input-heading"><span>01</span><h2>Your current bill</h2></div>
    <Field label="Current average monthly bill" note={input.bill_target_mode === "Target bill-reduction percentage" ? "Required for a percentage target." : "Optional. Leave blank to estimate from units and tariff. Enter a recent bill to check the estimate."}>
      <div className="number-control"><b aria-hidden="true">PKR</b><input type="number" aria-label="Current average monthly bill" min={0} step="any"
        placeholder="Use tariff estimate" value={input.current_average_monthly_bill_pkr || ""}
        onChange={event => update("current_average_monthly_bill_pkr",Math.max(0,Number(event.target.value)||0))}/></div>
    </Field>
    {input.current_average_monthly_bill_pkr === 33000 && <p className="pricing-source-note">Earlier versions filled in PKR 33,000 as an example. Keep it only if it matches your bill. <button type="button" className="text-button" onClick={() => update("current_average_monthly_bill_pkr",0)}>Use tariff estimate</button></p>}
    <div className="atlas-input-heading"><span>02</span><h2>The outcome you want</h2></div>
    <Field label="What matters most?"><select value={input.primary_goal} onChange={(event) => update("primary_goal", event.target.value)}>{["Reduce electricity bill", "Fastest payback", "Maximise long-term savings", "Reduce export dependence", "Obtain backup during outages", "Remain within a fixed budget"].map((item) => <option key={item}>{item}</option>)}</select></Field>
    <Field label="Desired bill outcome"><select value={input.bill_target_mode} onChange={(event) => updateBillTargetMode(event.target.value)}>{["Reduce as much as financially sensible", "Target average monthly bill", "Target bill-reduction percentage", "Maximum acceptable peak-month bill", "I am not sure"].map((item) => <option key={item}>{item}</option>)}</select></Field>
    {input.bill_target_mode === "Target average monthly bill" && <NumberField label="Target average monthly bill" value={input.target_average_monthly_bill_pkr} onChange={(value) => update("target_average_monthly_bill_pkr", value)} prefix="PKR" step={1000} />}
    {input.bill_target_mode === "Target bill-reduction percentage" && <NumberField label="Target reduction" value={input.target_bill_reduction_percent} onChange={(value) => update("target_bill_reduction_percent", value)} suffix="%" max={100} />}
    {input.bill_target_mode === "Maximum acceptable peak-month bill" && <NumberField label="Maximum peak-month bill" value={input.maximum_peak_month_bill_pkr} onChange={(value) => update("maximum_peak_month_bill_pkr", value)} prefix="PKR" step={1000} />}
    {EXPLICIT_BILL_TARGET_MODES.has(input.bill_target_mode) && <p className="target-limit-note"><ShieldIcon /><span><b>This is a hard limit.</b> If no valid system can meet it within your other mandatory constraints, GreenInvest will say so instead of recommending a plan above the limit.</span></p>}
    <details className="tariff-details"><summary>LESCO {category.toLowerCase()} tariff used in this estimate <span>View supplied schedule</span></summary>{category === "Residential" ? <><div className="tariff-table-wrap"><table><thead><tr><th>Progressive monthly band</th><th>Rate</th></tr></thead><tbody>{meta?.tariff.residential.bands.map((band) => <tr key={band.label}><td>{band.label}</td><td>Rs. {band.base_rate_pkr_kwh.toFixed(2)}/kWh</td></tr>)}</tbody></table></div><p><b>Fixed monthly charge:</b> Rs. {(meta?.tariff.residential.fixed_charges_pkr_month[input.residential_connection_phase] ?? 75).toLocaleString()} for the selected {input.residential_connection_phase.toLowerCase()} connection. Each band applies only to the units inside it.</p></> : <><div className="tariff-table-wrap"><table><thead><tr><th>Connected-load category</th><th>Regular</th><th>Peak</th><th>Off-peak</th><th>Fixed / kW / month</th></tr></thead><tbody>{loadSchedule?.map((row) => <tr key={row.label}><td>{row.label}</td><td>{row.regular_rate_pkr_kwh === null ? "—" : `Rs. ${row.regular_rate_pkr_kwh.toFixed(2)}`}</td><td>{row.peak_rate_pkr_kwh === null ? "—" : `Rs. ${row.peak_rate_pkr_kwh.toFixed(2)}`}</td><td>{row.offpeak_rate_pkr_kwh === null ? "—" : `Rs. ${row.offpeak_rate_pkr_kwh.toFixed(2)}`}</td><td>Rs. {row.fixed_charge_pkr_kw_month.toLocaleString()}</td></tr>)}</tbody></table></div><p><b>Your connected load:</b> {input.connection_load_kw.toLocaleString()} kW. GreenInvest automatically selects the matching category and multiplies its fixed charge by this load.</p></>}<p><b>Base tariff only.</b> {meta?.tariff.additional_charges_notice ?? "Your actual bill can include additional taxes, adjustments, duties, surcharges and service charges."}</p></details>
  </div>;
}

function GuardrailsStep({ input, update, expertOverrides, setExpertOverrides, importPlan }: { input: CalculationInput; update: <K extends keyof CalculationInput>(key: K, value: CalculationInput[K]) => void; expertOverrides: string; setExpertOverrides: (value: string) => void; importPlan: (file: File) => void }) {
  const backup = input.backup_requirement_mode !== "not_required";
  const largeSystem = isLargeSystemCustomer(input.customer_type);
  return <div className="step-content">
    <div className="atlas-input-heading"><span>01</span><h2>Budget & recurring charges</h2></div>
    <details className="advanced-details"><summary>Match recurring charges on your electricity bill <span>Optional</span></summary>
      <p>Copy applicable recurring charges from a recent bill. Defaults remain zero until you enter them; GreenInvest does not guess taxes or force its estimate to match your bill. Do not include arrears, late-payment penalties or one-off charges. Actual fuel and quarterly adjustments can vary by billing period.</p>
      <div className="field-grid three">
        <NumberField label="Tax on modelled bill subtotal" value={input.tax_percent} onChange={(value) => update("tax_percent", value)} suffix="%" step={0.1} max={100} note="Simplified percentage on energy, fixed, demand and recurring adjustments. Do not enter a tax-inclusive rate and the same tax again." />
        <NumberField label="Other recurring fixed charges" value={input.monthly_surcharge_pkr} onChange={(value) => update("monthly_surcharge_pkr", value)} prefix="PKR/month" />
        <NumberField label="Additional recurring unit charges" value={input.additional_charge_pkr_kwh} onChange={(value) => update("additional_charge_pkr_kwh", value)} suffix="PKR/kWh" step={0.01} note="Positive adjustments only, applied to imported units after solar. Not offset by energy-only export credits." />
        <NumberField label="Minimum monthly payable bill" value={input.minimum_monthly_bill_pkr} onChange={(value) => update("minimum_monthly_bill_pkr", value)} prefix="PKR" />
      </div>
    </details>
    <div className="field-grid"><NumberField label="Maximum comfortable budget" value={input.budget_pkr} onChange={(value) => update("budget_pkr", value)} prefix="PKR" step={largeSystem ? 5_000_000 : 50_000} /><Field label="Budget importance"><select value={input.budget_requirement_mode} onChange={(event) => update("budget_requirement_mode", event.target.value)}><option value="preference">Preference</option><option value="mandatory">Mandatory limit</option><option value="not_required">Not a constraint</option></select></Field></div>
    <div className="subheading"><span>Available space</span><h3>How much usable roof do you have?</h3></div>
    <div className="field-grid three"><NumberField label="Total roof area" value={input.roof_area_m2} onChange={(value) => { update("roof_area_m2", value); if (value > 0 && input.roof_requirement_mode === "not_required") update("roof_requirement_mode", "preference"); }} suffix="m²" step={largeSystem ? 100 : 1} note="For large projects, include usable rooftop or ground-mount site area; leave at zero if unknown." /><NumberField label="Usable roof share" value={input.usable_roof_percent} onChange={(value) => update("usable_roof_percent", value)} suffix="%" min={0} max={100} /><Field label="Roof-space importance"><select value={input.roof_requirement_mode} onChange={(event) => update("roof_requirement_mode", event.target.value)}><option value="not_required">Unknown / not a constraint</option><option value="preference">Use as a guide</option><option value="mandatory">Mandatory limit</option></select></Field></div>
    <div className="subheading"><span>Outage protection</span><h3>Do you need battery backup?</h3></div>
    <div className="choice-grid"><Choice selected={!backup} icon={<SunIcon />} title="Solar decision only" copy="A battery can still be compared for value." onClick={() => { update("backup_requirement_mode", "not_required"); update("battery_required", false); update("battery_purpose", "No battery"); }} /><Choice selected={backup} icon={<BatteryIcon />} title="Include outage backup" copy="Size storage around essential loads and hours." onClick={() => { update("backup_requirement_mode", "preference"); update("battery_required", true); update("battery_purpose", "Financial savings and backup"); }} /></div>
    {backup && <div className="field-grid three"><NumberField label="Desired backup" value={input.backup_hours_required} onChange={(value) => update("backup_hours_required", value)} suffix="hours" step={0.5} />{input.estimate_mode === DETAILED ? <p>From marked appliances · {input.critical_load_kw.toFixed(3)} kW running · {input.critical_surge_load_kw.toFixed(3)} kW starting. Edit the list in Electricity use.</p> : <><NumberField label="Essential running load" value={input.critical_load_kw} onChange={(value) => update("critical_load_kw", value)} suffix="kW" max={4_800} step={largeSystem ? 10 : 0.1} /><NumberField label="Starting / surge load" value={input.critical_surge_load_kw} onChange={(value) => update("critical_surge_load_kw", value)} suffix="kW" max={8_000} step={largeSystem ? 10 : 0.1} /></>}</div>}
    {input.estimate_mode === DETAILED ? <p>Set future additions for each device in Electricity use.</p> : <NumberField label="Expected future electricity growth" value={input.future_additional_consumption_percent} onChange={(value) => update("future_additional_consumption_percent", value)} suffix="%" max={300} note="Use this for expected EVs, air conditioners, machinery or household growth." />}
<details className="advanced-details"><summary>Advanced financial and tariff assumptions <span>Optional</span></summary><div className="field-grid three"><NumberField label="Analysis period" value={input.analysis_years} onChange={(value) => update("analysis_years", Math.round(value))} suffix="years" min={1} max={30} /><NumberField label="Discount rate" value={input.discount_rate_percent} onChange={(value) => update("discount_rate_percent", value)} suffix="%" step={0.5} /><NumberField label="Tariff escalation" value={input.tariff_escalation_percent} onChange={(value) => update("tariff_escalation_percent", value)} suffix="%" step={0.5} /></div><label className="toggle-row"><input type="checkbox" checked={input.tariff_manual_override} onChange={(event) => update("tariff_manual_override", event.target.checked)} /><span><b>Use my manual tariff</b><small>Override the supplied LESCO residential, commercial, or industrial schedule with values from your bill.</small></span></label>{input.tariff_manual_override && <div className="field-grid three"><NumberField label="Import rate" value={input.import_tariff_pkr_kwh} onChange={(value) => update("import_tariff_pkr_kwh", value)} suffix="PKR/kWh" step={0.1} /><NumberField label="Fixed charge" value={input.fixed_monthly_charge_pkr} onChange={(value) => update("fixed_monthly_charge_pkr", value)} prefix="PKR" /><p className="pricing-source-note">Tax and recurring adjustments are set in “Match recurring charges on your electricity bill” above.</p></div>}<Field label="Expert configuration overrides (JSON)" note="Optional. Any valid PlanConfig fields entered here override the guided inputs, preserving access to the complete calculation model."><textarea rows={8} value={expertOverrides} onChange={(event) => setExpertOverrides(event.target.value)} spellCheck={false} /></Field><label className="file-import"><DownloadIcon /><span><b>Import a GreenInvest configuration or saved plan</b><small>Your file stays in this browser until you calculate.</small></span><input type="file" accept="application/json,.json" onChange={(event) => { const file = event.target.files?.[0]; if (file) void importPlan(file); }} /></label></details>
  </div>;
}

function ReviewStep({ input, mode, averageUse, onEdit, expertOverrides }: { input: CalculationInput; mode: Journey; averageUse: number; onEdit: (step: Step) => void; expertOverrides: string }) {
  const category = tariffCategory(input.customer_type);
  const target = input.bill_target_mode === "Target average monthly bill"
    ? `${money(input.target_average_monthly_bill_pkr)} average`
    : input.bill_target_mode === "Maximum acceptable peak-month bill"
      ? `${money(input.maximum_peak_month_bill_pkr)} peak limit`
      : input.bill_target_mode === "Target bill-reduction percentage"
        ? `${input.target_bill_reduction_percent}% reduction`
        : "Financially sensible reduction";
  const chapters: { step: Step; title: string; rows: [string, string][] }[] = [
    { step: 0, title: "Your property", rows: [["Location", `${input.city} · ${input.customer_type}`], ["Connection", `${category} · ${category === "Residential" ? input.residential_connection_phase : `${input.connection_load_kw} kW`}`], ...(mode === "quote" ? [["Installer proposal", `${input.selected_system_size_kw} kW solar · ${money(input.solar_quote_pkr)}`] as [string, string]] : [])] },
    { step: 1, title: "Electricity use", rows: [["Source",input.estimate_mode === DETAILED ? `Appliances · ${input.appliance_entries.length} entries` : "Bill estimate"], ["Monthly average", `${Math.round(averageUse).toLocaleString()} units`], ["Annual demand", `${Math.round(averageUse * 12).toLocaleString()} kWh`]] },
    { step: 2, title: "Bill goal", rows: [["Current bill", input.current_average_monthly_bill_pkr > 0 ? `${money(input.current_average_monthly_bill_pkr)} / month` : "Estimated from tariff"], ["Desired outcome", target], ["Primary priority", input.primary_goal]] },
    { step: 3, title: "Design limits", rows: [["Budget", `${money(input.budget_pkr)} · ${input.budget_requirement_mode.replaceAll("_", " ")}`], ["Roof / site", input.roof_area_m2 > 0 ? `${input.roof_area_m2.toLocaleString()} m² · ${input.usable_roof_percent}% usable` : "Not provided"], ["Outage backup", input.backup_requirement_mode === "not_required" ? "Not required" : `${input.backup_hours_required} hours · ${input.critical_load_kw} kW essential load`], ["Future growth",input.estimate_mode === DETAILED ? "By appliance" : `${input.future_additional_consumption_percent}%`]] },
    { step: 4, title: "Equipment pricing", rows: [["Price approach", input.equipment_pricing_mode === "tier" ? `Joint price band ${input.equipment_price_tier} / 5` : input.equipment_pricing_mode === "components" ? "Your component mix / entered rates" : input.equipment_pricing_mode === "catalogue" ? "Historical catalogue comparison" : "Current market average"], ["Price snapshot", input.market_snapshot_id || "Will load when pricing is visited"]] },
  ];
  return <div className="atlas-review">
    <div className="atlas-review-lead"><CheckIcon /><div><b>{mode === "quote" ? "Ready to assess your installer’s proposal." : "Ready to compare your solar options."}</b><p>The engine checks your requirements separately. If no plan satisfies a mandatory limit, the report will say so.</p></div></div>
    {chapters.map((chapter) => <article className="atlas-review-chapter" key={chapter.step}><header><h2><span>{String(chapter.step + 1).padStart(2, "0")}</span>{chapter.title}</h2><button type="button" onClick={() => onEdit(chapter.step)} aria-label={`Edit ${chapter.title.toLowerCase()}`}>Edit <ArrowIcon /></button></header><dl>{chapter.rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl></article>)}
    {expertOverrides.trim() && <p className="atlas-review-warning"><ShieldIcon />Expert JSON overrides are active. They take priority over guided inputs; check them in Design limits before calculating.</p>}
    <p className="atlas-review-privacy"><ShieldIcon />A completed analysis may add anonymous project counts. No name, account number or raw bill is collected. Feedback is separate and optional.</p>
  </div>;
}

function CalculationProgress({ job }: { job: Job }) {
  const [liveElapsed, setLiveElapsed] = useState(job.elapsed_seconds);

  useEffect(() => {
    const startedAt = Date.now() - job.elapsed_seconds * 1000;
    setLiveElapsed(job.elapsed_seconds);
    const timer = window.setInterval(() => {
      setLiveElapsed((Date.now() - startedAt) / 1000);
    }, 250);
    return () => window.clearInterval(timer);
  }, [job.job_id, job.elapsed_seconds]);

  const elapsed = Math.max(job.elapsed_seconds, liveElapsed);
  return <div className="calculation-overlay" role="status" aria-live="polite"><div className="calculation-card"><div className="atlas-progress-mark" aria-hidden="true"><SunIcon /></div><span className="section-index">Finding your energy pathway</span><h2>{job.stage}</h2><p>Comparing real solar, inverter and storage configurations against the brief you created.</p><div className="progress-track" aria-hidden="true"><span /></div><div className="progress-meta"><span>Elapsed {elapsed.toFixed(1)}s</span><span>{job.cached ? "Matched recent result" : job.progress_detail || "Waiting for the engine’s next update"}</span></div><small>This is live calculation activity, not a predicted finish time. Your result opens as soon as it is ready.</small><div className="atlas-progress-stages" aria-label="What this calculation considers"><span>Your electricity<b>Seasonal use & tariff</b></span><span>Your requirements<b>Bill goal, budget & backup</b></span><span>Your investment<b>Cost & long-term value</b></span></div></div></div>;
}
