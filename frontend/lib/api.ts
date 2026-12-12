import type { CalculationInput, ImpactAnalysisEvent, ImpactFeedback, ImpactStatus, ImpactSummary, Job, Meta, SensitivityResult, UncertaintyResult } from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_API_BASE ?? "").replace(/\/$/, "");

async function jsonRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    signal: AbortSignal.timeout(init?.method === "POST" ? 600_000 : 30_000),
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  const body = await response.json().catch(() => null);
  if (response.ok && (!body || typeof body !== "object")) throw new Error("The service returned an incomplete response. Please retry.");
  if (!response.ok) {
    const fallback = response.status === 504
      ? "This detailed calculation took longer than the service allows. Your draft is safe; please try again or remove optional expert overrides."
      : "The request could not be completed.";
    const detail = typeof body?.detail === "string" ? body.detail : fallback;
    throw new Error(detail);
  }
  return body as T;
}

export function getMeta(): Promise<Meta> {
  return jsonRequest<Meta>("/api/meta");
}

export function createCalculation(config: CalculationInput): Promise<Job> {
  return jsonRequest<Job>("/api/calculations", {
    method: "POST",
    body: JSON.stringify({ config }),
  });
}

export function createSynchronousCalculation(config: CalculationInput): Promise<Job> {
  return jsonRequest<Job>("/api/calculations/sync", {
    method: "POST",
    body: JSON.stringify({ config }),
  });
}

export function getCalculation(jobId: string): Promise<Job> {
  return jsonRequest<Job>(`/api/calculations/${encodeURIComponent(jobId)}`);
}

export function runSensitivity(config: Record<string, unknown>): Promise<SensitivityResult> {
  return jsonRequest<SensitivityResult>("/api/analysis/sensitivity", {
    method: "POST",
    body: JSON.stringify({ config }),
  });
}

export function runUncertainty(
  config: Record<string, unknown>,
  simulations: number,
  randomSeed: number,
): Promise<UncertaintyResult> {
  return jsonRequest<UncertaintyResult>("/api/analysis/uncertainty", {
    method: "POST",
    body: JSON.stringify({ config, simulations, random_seed: randomSeed }),
  });
}

export function recordImpactAnalysis(event: ImpactAnalysisEvent): Promise<ImpactStatus> {
  return jsonRequest<ImpactStatus>("/api/impact/analyses", {
    method: "POST",
    body: JSON.stringify(event),
    keepalive: true,
  });
}

export function submitImpactFeedback(feedback: ImpactFeedback): Promise<ImpactStatus> {
  return jsonRequest<ImpactStatus>("/api/impact/feedback", {
    method: "POST",
    body: JSON.stringify(feedback),
  });
}

export function getImpactSummary(): Promise<ImpactSummary> {
  return jsonRequest<ImpactSummary>("/api/impact/summary", { cache: "no-store" });
}
