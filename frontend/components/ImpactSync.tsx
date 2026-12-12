"use client";

import { useEffect } from "react";
import { flushPendingImpactAnalyses } from "@/lib/impact-live";

/** Retries minimal completed-analysis events without delaying page rendering. */
export function ImpactSync() {
  useEffect(() => {
    const sync = () => {
      void flushPendingImpactAnalyses();
    };
    const syncWhenVisible = () => {
      if (document.visibilityState === "visible") sync();
    };

    sync();
    window.addEventListener("online", sync);
    window.addEventListener("focus", sync);
    document.addEventListener("visibilitychange", syncWhenVisible);
    return () => {
      window.removeEventListener("online", sync);
      window.removeEventListener("focus", sync);
      document.removeEventListener("visibilitychange", syncWhenVisible);
    };
  }, []);

  return null;
}
