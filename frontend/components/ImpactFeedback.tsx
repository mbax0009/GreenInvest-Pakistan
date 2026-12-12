"use client";

import Link from "next/link";
import { useState } from "react";
import { submitImpactFeedback } from "@/lib/api";
import type { ImpactFeedback as ImpactFeedbackPayload } from "@/lib/types";
import { ArrowIcon, CheckIcon, ShieldIcon } from "./Icons";

import type { ImpactAnalysisEvent } from '@/lib/types';

const threeWay = [
  { value: "yes", label: "Yes" },
  { value: "partly", label: "Partly" },
  { value: "no", label: "No" },
] as const;

function Question({ label, value, options, onChange }: {
  label: string;
  value: string;
  options: ReadonlyArray<{ value: string; label: string }>;
  onChange: (value: string) => void;
}) {
  return <fieldset className="feedback-question">
    <legend>{label}</legend>
    <div className="feedback-options">{options.map((option) => <button
      key={option.value}
      type="button"
      className={value === option.value ? "selected" : ""}
      aria-pressed={value === option.value}
      onClick={() => onChange(option.value)}
    >{option.label}</button>)}</div>
  </fieldset>;
}

export function ImpactFeedback({ analysisId, analysisEvent, collectionEnabled }: {
  analysisId: string | null;
  analysisEvent: ImpactAnalysisEvent | null;
  collectionEnabled: boolean | null;
}) {
  const [usefulness, setUsefulness] = useState("");
  const [considering, setConsidering] = useState("");
  const [understanding, setUnderstanding] = useState("");
  const [differentSystem, setDifferentSystem] = useState("");
  const [comments, setComments] = useState("");
  const [consent, setConsent] = useState(false);
  const [status, setStatus] = useState<"idle" | "sending" | "sent">("idle");
  const [error, setError] = useState("");

  const complete = Boolean(usefulness && considering && understanding && differentSystem && consent && analysisId);

  async function submit() {
    if (!complete || !analysisId) return;
    setStatus("sending");
    setError("");
    try {
      const response = await submitImpactFeedback({
        analysis_id: analysisId,
        usefulness: usefulness as ImpactFeedbackPayload["usefulness"],
        considering_solar: considering as ImpactFeedbackPayload["considering_solar"],
        improved_understanding: understanding as ImpactFeedbackPayload["improved_understanding"],
        different_system_intent: differentSystem as ImpactFeedbackPayload["different_system_intent"],
        comments,
        consent_anonymous_evaluation: consent,
        analysis: analysisEvent ?? undefined,
      });
      if (!response.owner_received) {
        throw new Error(
          response.message || 'Feedback has not reached the project owner. Reconnect and try again.',
        );
      }
      if (!response.enabled || !response.recorded) {
        throw new Error("Anonymous feedback collection is not available on this deployment.");
      }
      setStatus("sent");
    } catch (reason) {
      setStatus("idle");
      setError(reason instanceof Error ? reason.message : "Feedback could not be saved.");
    }
  }

  return <section className="feedback-panel" aria-labelledby="feedback-title">
    <div className="feedback-intro">
      <span className="section-index section-index-light">Optional feedback</span>
      <h2 id="feedback-title">Was this recommendation useful?</h2>
      <p>Your completed calculation already contributes a minimal anonymous project record whether or not you answer this optional survey. If you submit feedback, your Yes, Partly and No choices also contribute to aggregate percentages. No name, email, IP address, bill, or account number is requested.</p>
    </div>

    {status === "sent" ? <div className="feedback-thanks" role="status">
      <span><CheckIcon /></span>
      <div><h3>Thank you. Your anonymous feedback reached the GreenInvest project owner.</h3><p>Public totals use aggregate responses only and never show individual comments.</p></div>
      <Link href="/impact/">View impact dashboard <ArrowIcon /></Link>
    </div> : <div className="feedback-form">
      <Question label="Was this recommendation useful?" value={usefulness} options={threeWay} onChange={setUsefulness} />
      {usefulness && <div className="feedback-followup">
      <Question label="Are you currently considering solar?" value={considering} options={[
        { value: "yes", label: "Yes" }, { value: "exploring", label: "Exploring" }, { value: "no", label: "No" },
      ]} onChange={setConsidering} />
      <Question label="Did GreenInvest help you understand your options?" value={understanding} options={threeWay} onChange={setUnderstanding} />
      <Question label="Will you obtain or install a different system because of this analysis?" value={differentSystem} options={[
        { value: "yes", label: "Yes" }, { value: "maybe", label: "Maybe" }, { value: "no", label: "No" },
      ]} onChange={setDifferentSystem} />
      <label className="feedback-comments"><span>Optional comments</span><textarea
        rows={4}
        maxLength={1500}
        value={comments}
        onChange={(event) => setComments(event.target.value)}
        placeholder="What became clearer, or what still needs work? Please do not include names, account numbers, addresses or other identifying details."
      /><small>{comments.length.toLocaleString()} / 1,500 characters</small></label>
      <label className="feedback-consent"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} /><span><b>I give permission to use this anonymous feedback for project evaluation.</b><small>Only the choices above and optional comment are stored with this analysis. You can leave without submitting.</small></span></label>
      {collectionEnabled === false && <div className="feedback-unavailable"><ShieldIcon /><span><b>Collection is unavailable here.</b><small>This deployment has no durable anonymous impact store. Your answers have not been sent.</small></span></div>}
      {error && <div className="form-error" role="alert">{error}</div>}
      <div className="feedback-submit"><button className="button button-lime" type="button" disabled={!complete || status === "sending" || collectionEnabled !== true} onClick={submit}>{status === "sending" ? "Sending feedback..." : "Submit anonymous feedback"} <ArrowIcon /></button><Link href="/impact/">See aggregate impact</Link></div>
      </div>}
    </div>}
  </section>;
}
