"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { getImpactSummary } from "@/lib/api";
import { IMPACT_UPDATED_EVENT, IMPACT_UPDATED_STORAGE_KEY } from "@/lib/impact-live";
import type { ImpactCount, ImpactSummary } from "@/lib/types";
import { ArrowIcon, ChartIcon, ShieldIcon } from "./Icons";

const FOCUS_REFRESH_INTERVAL_MS = 30_000;

function number(value: number): string {
  return Math.round(value).toLocaleString("en-PK");
}

function money(value: number): string {
  if (value >= 1_000_000_000) return `PKR ${(value / 1_000_000_000).toFixed(2)}bn`;
  if (value >= 1_000_000) return `PKR ${(value / 1_000_000).toFixed(2)}m`;
  return `PKR ${number(value)}`;
}

function countFor(rows: ImpactCount[] | undefined, label: string): number {
  return rows?.find((row) => row.label.toUpperCase() === label.toUpperCase())?.value ?? 0;
}

function updatedLabel(value: string | null): string {
  if (!value) return "No completed analysis has been recorded yet";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "Recorded totals loaded";
  return `Last recorded analysis: ${parsed.toLocaleString("en-PK", { dateStyle: "medium", timeStyle: "short" })}`;
}

function outcomeLabel(label: string): string {
  const normalized = label.toUpperCase();
  if (normalized === "INSTALL") return "Install";
  if (normalized === "CONDITIONAL") return "Needs review";
  if (normalized === "DO NOT INSTALL") return "Do not install";
  return label.replaceAll("_", " ");
}

function DistributionCard({ title, description, rows, expectedLabels, empty = "No recorded data yet." }: {
  title: string;
  description: string;
  rows?: ImpactCount[];
  expectedLabels?: string[];
  empty?: string;
}) {
  const visibleRows = rows?.length && expectedLabels
    ? expectedLabels.map((label) => ({ label, value: countFor(rows, label) }))
    : rows ?? [];
  const total = visibleRows.reduce((sum, row) => sum + row.value, 0);
  return <article className="impact-distribution">
    <div><h3>{title}</h3><p>{description}</p></div>
    {total > 0 ? <div className="impact-bars">{visibleRows.map((row) => {
      const rowPercent = row.value / total * 100;
      const outcome = expectedLabels?.includes("INSTALL");
      const percent = outcome && rowPercent > 0 && rowPercent < 0.1 ? "<0.1" :
        outcome && rowPercent > 99.9 && rowPercent < 100 ? ">99.9" :
        outcome ? Number(rowPercent.toFixed(1)) : Math.round(rowPercent);
      return <div className="impact-bar" role="img" key={row.label} aria-label={`${outcomeLabel(row.label)}: ${percent} percent`}>
        <div><span>{outcomeLabel(row.label)}</span><b>{percent}%</b></div>
        <i><span style={{ width: `${rowPercent}%` }} /></i>
      </div>;
    })}</div> : <p className="impact-empty">{empty}</p>}
  </article>;
}

export function ImpactDashboard() {
  const [data, setData] = useState<ImpactSummary | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const dataRef = useRef<ImpactSummary | null>(null);
  const requestInFlight = useRef(false);
  const lastRequestedAt = useRef(0);

  const refresh = useCallback(async (force = false) => {
    const now = Date.now();
    if (requestInFlight.current) return;
    if (!force && dataRef.current && now - lastRequestedAt.current < FOCUS_REFRESH_INTERVAL_MS) return;
    requestInFlight.current = true;
    lastRequestedAt.current = now;
    setRefreshing(true);
    try {
      const summary = await getImpactSummary();
      dataRef.current = summary;
      setData(summary);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The recorded totals could not be refreshed.");
    } finally {
      requestInFlight.current = false;
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void refresh(true);
  }, [refresh]);

  useEffect(() => {
    const refreshIfVisible = () => {
      if (document.visibilityState === "visible") void refresh(false);
    };
    const refreshNow = () => void refresh(true);
    const refreshFromAnotherTab = (event: StorageEvent) => {
      if (event.key === IMPACT_UPDATED_STORAGE_KEY) refreshNow();
    };
    window.addEventListener("focus", refreshIfVisible);
    document.addEventListener("visibilitychange", refreshIfVisible);
    window.addEventListener(IMPACT_UPDATED_EVENT, refreshNow);
    window.addEventListener("storage", refreshFromAnotherTab);
    return () => {
      window.removeEventListener("focus", refreshIfVisible);
      document.removeEventListener("visibilitychange", refreshIfVisible);
      window.removeEventListener(IMPACT_UPDATED_EVENT, refreshNow);
      window.removeEventListener("storage", refreshFromAnotherTab);
    };
  }, [refresh]);

  if (error && !data) return <div className="impact-state"><ShieldIcon /><h2>The recorded totals are temporarily unavailable.</h2><p>{error}</p><button type="button" className="button button-dark" onClick={() => void refresh(true)}>Try again</button><Link href="/">Return home</Link></div>;
  if (!data) return <div className="impact-state" role="status"><span className="impact-loader" /><h2>Loading recorded impact...</h2><p>Reading aggregate counts only.</p></div>;

  const totals = data.totals;
  return <>
    <div className="impact-live-status" role="status" aria-live="polite">
      <div><i aria-hidden="true" /><span><b>{data.scope === "central project store" ? "Central project records" : "Project records"}</b><small>{updatedLabel(data.updated_at)}</small></span></div>
      <button type="button" onClick={() => void refresh(true)} disabled={refreshing}>{refreshing ? "Refreshing…" : "Refresh totals"}</button>
    </div>
    {error && <div className="impact-notice impact-notice-error"><ShieldIcon /><div><b>The latest refresh did not complete.</b><p>The last successfully recorded totals remain visible. {error}</p></div></div>}
    {!data.enabled && <div className="impact-notice"><ShieldIcon /><div><b>Collection is not configured on this deployment.</b><p>The dashboard will remain empty until the operator connects durable storage. Temporary server files are never presented as reliable impact data.</p></div></div>}

    <div className="atlas-impact-section-heading"><span>01 / Assessment activity</span><h2>Work evaluated.</h2><p>System estimates and configurations screened by the calculator.</p></div>
    <section className="impact-kpis" aria-label="GreenInvest impact totals">
      <article className="impact-kpi impact-kpi-wide"><small>Approximate system value analysed</small><strong>{money(totals.system_value_pkr)}</strong><p>Sum of the selected system estimates in completed recorded analyses.</p></article>
      <article className="impact-kpi impact-kpi-primary"><small>Configurations fully evaluated</small><strong>{number(totals.configurations_evaluated)}</strong><p>Solar, inverter and storage combinations screened across recorded analyses.</p></article>
      <article className="impact-kpi"><small>Solar sizes evaluated</small><strong>{number(totals.solar_sizes_evaluated)}</strong><p>Distinct solar-capacity candidates generated and checked.</p></article>
      <article className="impact-kpi"><small>Battery sizes evaluated</small><strong>{number(totals.battery_sizes_evaluated)}</strong><p>Storage-capacity candidates tested against cost and backup needs.</p></article>
      <article className="impact-kpi"><small>Cities represented</small><strong>{number(totals.cities_represented)}</strong><p>Distinct selected cities represented in recorded analyses.</p></article>
      <article className="impact-kpi"><small>Installer quote checks</small><strong>{number(totals.quotation_analyses)}</strong><p>Completed journeys assessing a proposed installer system.</p></article>
      <article className="impact-kpi"><small>Selected solar capacity</small><strong>{number(totals.selected_solar_kw)} kW</strong><p>Total solar capacity across the selected plans recorded here.</p></article>
    </section>

    <section className="impact-statement" aria-label="Feedback impact statement">
      <span><ChartIcon /></span>
      {data.impact_statement ? <div><small>Recorded feedback</small><h2>{data.impact_statement.percent}% of consenting respondents reported that GreenInvest improved their understanding of solar options.</h2><p>Percentage among anonymous people who submitted the optional feedback form.</p></div> : <div><small>Feedback forming</small><h2>No public understanding claim yet.</h2><p>The formal percentage appears after the minimum anonymous-feedback threshold is reached.</p></div>}
    </section>

    <div className="atlas-impact-section-heading"><span>02 / Decisions & feedback</span><h2>What the records tell us.</h2><p>Recommendation shares and optional responses, with each measure kept in context.</p></div>
    <section className="impact-grid" aria-label="Analysis distributions">
      <DistributionCard title="Recommendation outcomes" description="Share of recommendations since the latest screening update. Needs review includes conditional, uncertain and incomplete assessments." rows={data.distributions.verdicts} expectedLabels={["INSTALL", "CONDITIONAL", "DO NOT INSTALL"]} empty="Percentages will appear after the first new recommendation." />
      <DistributionCard title="Residential and commercial" description="Property categories are grouped to avoid exposing small individual profiles." rows={data.distributions.customer_segments} />
      <DistributionCard title="Cities represented" description="Percentage within the most represented selected cities. No street address or location tracking is collected." rows={data.distributions.cities} />
      <DistributionCard title="Selected solar capacity" description={`${number(totals.selected_solar_kw)} kW across selected plans, grouped by capacity share.`} rows={data.distributions.solar_capacity_bands} />
      <DistributionCard title="Selected battery capacity" description={`${number(totals.selected_battery_kwh)} kWh across selected plans, grouped by capacity share.`} rows={data.distributions.battery_capacity_bands} />
      <DistributionCard title="Recommendation usefulness" description="Yes, partly and no as a percentage of optional feedback." rows={data.feedback.usefulness} expectedLabels={["yes", "partly", "no"]} empty="Feedback percentages appear after people submit the optional survey." />
      <DistributionCard title="Understanding improved" description="Yes, partly and no as a percentage of optional feedback." rows={data.feedback.improved_understanding} expectedLabels={["yes", "partly", "no"]} empty="No consenting feedback recorded yet." />
      <DistributionCard title="Considering solar" description="Yes, exploring and no as a percentage of optional feedback." rows={data.feedback.considering_solar} expectedLabels={["yes", "exploring", "no"]} empty="No consenting feedback recorded yet." />
      <DistributionCard title="Would choose a different system" description="Yes, maybe and no as a percentage of optional feedback." rows={data.feedback.different_system_intent} expectedLabels={["yes", "maybe", "no"]} empty="No consenting feedback recorded yet." />
    </section>

    <section className="impact-method">
      <div><span className="section-index">How records are verified</span><h2>Durable records, precise claims.</h2></div>
      <div className="impact-method-grid">
        <article><b>Automatic calculation record</b><p>Every completed calculator run is queued independently of feedback. Duplicate delivery retries are ignored.</p></article>
        <article><b>One recorded session</b><p>A distinct random session identifier, salted and hashed before it reaches the durable project table.</p></article>
        <article><b>Privacy boundary</b><p>No names, emails, IP addresses, user agents, account numbers, raw bills, budgets or roof details are stored in impact records.</p></article>
        <article><b>Verification boundary</b><p>The dashboard verifies stored calculator activity and consenting responses. Installation and realised-savings claims require separate evidence.</p></article>
      </div>
      <div className="impact-actions"><Link className="button button-dark" href="/calculator/?mode=recommend">Start an analysis <ArrowIcon /></Link><Link href="/">Return home</Link></div>
    </section>
  </>;
}
