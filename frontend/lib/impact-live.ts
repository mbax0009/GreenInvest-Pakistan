import { recordImpactAnalysis } from "@/lib/api";
import type { ImpactAnalysisEvent, ImpactStatus } from "@/lib/types";

export const IMPACT_UPDATED_EVENT = "greeninvest:impact-updated";
export const IMPACT_UPDATED_STORAGE_KEY = "greeninvest-impact-updated-at-v1";
export const IMPACT_PENDING_STORAGE_KEY = "greeninvest-impact-pending-v1";

const MAX_PENDING_ANALYSES = 100;
let flushInFlight: Promise<ImpactFlushResult> | null = null;

export type ImpactFlushResult = {
  delivered: number;
  pending: number;
  status: ImpactStatus | null;
};

export function announceImpactUpdate(): void {
  if (typeof window === "undefined") return;
  const recordedAt = String(Date.now());
  try {
    window.localStorage.setItem(IMPACT_UPDATED_STORAGE_KEY, recordedAt);
  } catch {
    // Storage can be unavailable in strict privacy modes; the same-tab event still works.
  }
  window.dispatchEvent(new CustomEvent(IMPACT_UPDATED_EVENT, { detail: recordedAt }));
}

function readPendingAnalyses(): ImpactAnalysisEvent[] {
  if (typeof window === "undefined") return [];
  try {
    const value = JSON.parse(window.localStorage.getItem(IMPACT_PENDING_STORAGE_KEY) ?? "[]");
    if (!Array.isArray(value)) return [];
    return value.filter((event): event is ImpactAnalysisEvent => (
      Boolean(event)
      && typeof event === "object"
      && typeof event.analysis_id === "string"
      && typeof event.session_id === "string"
    )).slice(-MAX_PENDING_ANALYSES);
  } catch {
    return [];
  }
}

function writePendingAnalyses(events: ImpactAnalysisEvent[]): void {
  if (typeof window === "undefined") return;
  try {
    if (events.length === 0) {
      window.localStorage.removeItem(IMPACT_PENDING_STORAGE_KEY);
      return;
    }
    window.localStorage.setItem(
      IMPACT_PENDING_STORAGE_KEY,
      JSON.stringify(events.slice(-MAX_PENDING_ANALYSES)),
    );
  } catch {
    // A calculation must remain usable even when browser storage is restricted.
  }
}

export function queueImpactAnalysis(event: ImpactAnalysisEvent): void {
  const pending = readPendingAnalyses().filter(
    (candidate) => candidate.analysis_id !== event.analysis_id,
  );
  pending.push(event);
  writePendingAnalyses(pending);
}

/**
 * Sends completed anonymous calculation records independently of the optional
 * feedback form. The server hashes the random identifiers and ignores retries.
 */
export function flushPendingImpactAnalyses(): Promise<ImpactFlushResult> {
  if (flushInFlight) return flushInFlight;
  flushInFlight = (async () => {
    const pending = readPendingAnalyses();
    if (pending.length === 0) return { delivered: 0, pending: 0, status: null };

    const remaining: ImpactAnalysisEvent[] = [];
    let delivered = 0;
    let status: ImpactStatus | null = null;
    for (let index = 0; index < pending.length; index += 1) {
      const event = pending[index];
      try {
        status = await recordImpactAnalysis(event);
        const reachedProjectStore = status.owner_received === true
          || (status.recorded === true && status.delivery === "central");
        if (reachedProjectStore) {
          delivered += 1;
        } else {
          remaining.push(event);
        }
      } catch {
        // A network failure normally affects the remaining batch too. Preserve
        // every unsent event and try again when the browser comes back online.
        remaining.push(...pending.slice(index));
        break;
      }
    }
    writePendingAnalyses(remaining);
    if (delivered > 0) announceImpactUpdate();
    return { delivered, pending: remaining.length, status };
  })().finally(() => {
    flushInFlight = null;
  });
  return flushInFlight;
}
