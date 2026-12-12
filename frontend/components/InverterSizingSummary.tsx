import type { PlanSummary } from "@/lib/types";
import { BatteryIcon, FormIcon, SunIcon } from "./Icons";

export function InverterSizingSummary({ plan, diagnosticOnly }: { plan: PlanSummary | null | undefined; diagnosticOnly: boolean }) {
  const evidence = plan?.inverter_sizing;
  const hasBattery = Boolean(plan && plan.battery_size_kwh > 0);
  const sharedHybrid = hasBattery && plan?.system_architecture === "Single hybrid inverter";
  const ratio = plan && plan.system_size_kw > 0 && plan.pv_inverter_rating_kw > 0
    ? plan.system_size_kw / plan.pv_inverter_rating_kw : null;
  const capacity = (value: number | undefined, unit = "kW") => value === undefined ? "—" : `${value.toLocaleString("en-PK", { maximumFractionDigits: 1, minimumFractionDigits: 1 })} ${unit}`;
  return <section className="inverter-sizing-summary" aria-label={diagnosticOnly ? "Diagnostic system configuration" : "Recommended system configuration"}>
    <div className={`atlas-system-diagram atlas-capacity-cards ${hasBattery && !sharedHybrid ? "atlas-capacity-four" : ""}`}>
      <div><span className="atlas-system-icon"><SunIcon /></span><strong>{capacity(plan?.system_size_kw, "kWp DC")}</strong><b>Solar array</b><small>Panel nameplate capacity</small></div>
      <div><span className="atlas-system-icon"><FormIcon /></span><strong>{capacity(plan?.pv_inverter_rating_kw, "kW AC")}</strong><b>{sharedHybrid ? "Shared hybrid inverter" : "PV inverter"}</b><small>{sharedHybrid ? "One shared PV / battery AC output" : "Solar conversion output"}</small></div>
      {hasBattery && !sharedHybrid && <div><span className="atlas-system-icon"><FormIcon /></span><strong>{capacity(plan?.battery_inverter_continuous_kw, "kW AC")}</strong><b>Battery inverter</b><small>{capacity(plan?.battery_inverter_surge_kw)} surge · separate backup output</small></div>}
      <div><span className="atlas-system-icon"><BatteryIcon /></span><strong>{hasBattery ? capacity(plan?.battery_size_kwh, "kWh") : "No battery"}</strong><b>Battery storage</b><small>Stored energy, not inverter power</small></div>
    </div>
    {plan && <div className="inverter-sizing-explanation">
      <div><span className="section-index">{ratio === null ? "PV capacity" : `DC / AC ratio · ${ratio.toFixed(2)}`}</span><h3>How the inverter is sized</h3></div>
      <p><b>Architecture:</b> {plan.system_architecture}. Larger capacities may represent an aggregate inverter bank rather than one device.</p>
      <p>{evidence?.explanation ?? (ratio === null ? "A solar DC/AC ratio needs a positive array and inverter capacity." : `${capacity(plan.system_size_kw, "kWp DC")} panels and ${capacity(plan.pv_inverter_rating_kw, "kW AC")} output give a ${ratio.toFixed(2)} DC/AC ratio. Automatic recommendations select compatible listed inverter capacities and label unmatched estimates. Recalculate this saved report to apply the current policy. Confirm the exact inverter's permitted PV input power and string limits.`)}</p>
      {hasBattery && evidence?.backup_required_continuous_kw !== null && evidence?.backup_required_continuous_kw !== undefined && <p><b>Backup power check:</b> {capacity(evidence.backup_required_continuous_kw)} continuous and {capacity(evidence.backup_required_surge_kw ?? undefined)} surge required from your protected loads, including the model's margins. Continuous: {evidence.backup_continuous_met ? "meets screening requirement" : "does not meet requirement"}; surge: {evidence.backup_surge_met ? "meets screening requirement" : "does not meet requirement"}.</p>}
      {(evidence?.equipment?.length ?? 0) > 0 && <div className="catalogue-inverter-selection"><h3>Inverter equipment and price reference</h3>{evidence?.equipment?.map(item => <article key={item.role}><p><b>{item.role}: {item.product_name}</b>{item.extrapolated && <strong className="catalogue-estimate-label"> · Extrapolated estimate</strong>}</p><p>{item.explanation}</p><p><small>{item.pricing_basis} {item.source_url && <a href={item.source_url} target="_blank" rel="noreferrer">View source listing</a>}</small></p></article>)}</div>}
      {!evidence && <p className="inverter-legacy-note">This saved report predates the explicit inverter-sizing checks. Recalculate to apply the current sizing policy; the saved figures above have not been changed.</p>}
      <details><summary>Confirm before choosing the actual inverter</summary>
        <p>{evidence?.status ? `${evidence.status}. ` : ""}Capacity screening does not verify product compatibility. A smaller AC rating can be suitable only within the exact manufacturer's limits.</p>
        <ul>{(evidence?.datasheet_checks ?? ["Maximum permitted PV input power, cold string voltage and MPPT/current limits", "Temperature-derated continuous output and surge duration", "Battery voltage, BMS current and inverter compatibility"]).map(check => <li key={check}>{check}</li>)}</ul>
        <p>{evidence?.clipping_note ?? "Monthly screening cannot establish exact hourly clipping losses."}</p>
      </details>
    </div>}
  </section>;
}
