"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { getImpactSummary } from "@/lib/api";
import { IMPACT_UPDATED_EVENT, IMPACT_UPDATED_STORAGE_KEY } from "@/lib/impact-live";
import type { ImpactSummary } from "@/lib/types";
import { ArrowIcon } from "./Icons";

const ANIMATION_DURATION_MS = 900;
const FOCUS_REFRESH_INTERVAL_MS = 30_000;

function number(value: number): string {
  return Math.round(value).toLocaleString("en-PK");
}

function money(value: number): string {
  if (value >= 1_000_000_000) return `PKR ${(value / 1_000_000_000).toFixed(2)}bn`;
  if (value >= 1_000_000) return `PKR ${(value / 1_000_000).toFixed(2)}m`;
  return `PKR ${number(value)}`;
}

type MetricProps = {
  label: string;
  value: number | null;
  progress: number;
  format?: (value: number) => string;
  primary?: boolean;
  loading?: boolean;
};

function Metric({ label, value, progress, format = number, primary = false, loading = false }: MetricProps) {
  const finalValue = loading ? "Loading" : value === null ? "Unavailable" : format(value);
  const displayedValue = loading || value === null ? "—" : format(value * progress);
  const className = [
    "home-impact-metric",
    primary ? "home-impact-metric-primary" : "",
    loading ? "home-impact-metric-loading" : "",
  ].filter(Boolean).join(" ");

  return (
    <article className={className}>
      <small>{label}</small>
      <strong aria-label={finalValue}><span aria-hidden="true">{displayedValue}</span></strong>
    </article>
  );
}

function updatedLabel(value: string | null): string {
  if (!value) return "Recorded totals loaded";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "Recorded totals loaded";
  return `Updated ${parsed.toLocaleString("en-PK", { dateStyle: "medium", timeStyle: "short" })}`;
}

export function HomeImpactSnapshot() {
  const sectionRef = useRef<HTMLElement>(null);
  const [entered, setEntered] = useState(false);
  const [data, setData] = useState<ImpactSummary | null>(null);
  const [failed, setFailed] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [progress, setProgress] = useState(0);
  const dataRef = useRef<ImpactSummary | null>(null);
  const lastRequestedAt = useRef(0);
  const requestInFlight = useRef(false);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;

    if (!("IntersectionObserver" in window)) {
      setEntered(true);
      return;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        setEntered(true);
        observer.disconnect();
      },
      { threshold: 0.2 },
    );
    observer.observe(section);
    return () => observer.disconnect();
  }, []);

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
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      requestInFlight.current = false;
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    if (!entered) return;
    void refresh(true);
  }, [entered, refresh]);

  useEffect(() => {
    if (!entered) return;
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
  }, [entered, refresh]);

  useEffect(() => {
    if (!data) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setProgress(1);
      return;
    }

    let frame = 0;
    const startedAt = performance.now();
    const animate = (now: number) => {
      const elapsed = Math.min(1, (now - startedAt) / ANIMATION_DURATION_MS);
      setProgress(1 - Math.pow(1 - elapsed, 3));
      if (elapsed < 1) frame = window.requestAnimationFrame(animate);
    };
    frame = window.requestAnimationFrame(animate);
    return () => window.cancelAnimationFrame(frame);
  }, [data]);

  const totals = data?.totals;
  const loading = !data && !failed;
  const status = failed && data
    ? `${updatedLabel(data.updated_at)}. Showing the last recorded totals while refresh is unavailable.`
    : failed
      ? "Recorded totals are temporarily unavailable. Please try again later."
      : !entered || !data
      ? "Reading recorded aggregate screening activity…"
      : data.enabled
        ? `${updatedLabel(data.updated_at)} from the ${data.scope}. No names or contact details are collected.`
        : "Impact collection is not active on this deployment.";

  return (
    <section className="home-impact-band" ref={sectionRef} aria-labelledby="home-impact-title">
      <div className="page-width home-impact-layout">
        <header className="home-impact-copy">
          <span className="studio-label">Project activity, recorded</span>
          <h2 id="home-impact-title">What GreenInvest has assessed.</h2>
          <p>
            A snapshot of completed recommendations and quote checks. These are
            screening estimates and model configurations, not confirmed installations.
          </p>
          <Link className="button button-lime" href="/impact/">
            See detailed impact <ArrowIcon />
          </Link>
        </header>

        <div className="home-impact-ledger" aria-busy={refreshing}>
          <Metric
            label="Approximate value assessed"
            value={totals?.system_value_pkr ?? null}
            progress={progress}
            format={money}
            primary
            loading={loading}
          />
          <div className="home-impact-supporting">
            <Metric label="Configurations evaluated" value={totals?.configurations_evaluated ?? null} progress={progress} loading={loading} />
            <Metric label="Solar sizes evaluated" value={totals?.solar_sizes_evaluated ?? null} progress={progress} loading={loading} />
            <Metric label="Battery sizes evaluated" value={totals?.battery_sizes_evaluated ?? null} progress={progress} loading={loading} />
          </div>
          <p className={failed ? "home-impact-status home-impact-status-error" : "home-impact-status"} role="status" aria-live="polite">
            <i aria-hidden="true" />{refreshing && data ? "Refreshing recorded totals… " : ""}{status}
          </p>
        </div>
      </div>
    </section>
  );
}
