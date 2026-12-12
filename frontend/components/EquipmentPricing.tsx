"use client";

import { useEffect, useMemo, useState } from "react";
import type { CalculationInput } from "@/lib/types";

type Kind = "panel" | "pv_inverter" | "hybrid" | "battery";
type Product = { id: string; name: string; kind: Kind; price_pkr: number; capacity: number | null; unit: string; rate: number | null; source_url: string; eligible: boolean; exclusion_reason: string };
type Catalogue = { observed_at: string; snapshot_id: string; products: Product[]; tiers: { value: number; label: string }[] };
type Update = <K extends keyof CalculationInput>(key: K, value: CalculationInput[K]) => void;
const COMPONENTS: { kind: Kind; title: string; unit: string }[] = [
  { kind: "panel", title: "Solar panels", unit: "W" },
  { kind: "pv_inverter", title: "On-grid inverter", unit: "kW" },
  { kind: "hybrid", title: "Hybrid / storage inverter", unit: "kW" },
  { kind: "battery", title: "LiFePO4 battery", unit: "kWh" },
];
const money = (n: number) => `PKR ${n.toLocaleString("en-PK", { maximumFractionDigits: 2 })}`;

export function EquipmentPricing({ input, update }: { input: CalculationInput; update: Update }) {
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [error, setError] = useState("");
  const full = input.equipment_pricing_mode === "components";
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    const base = (process.env.NEXT_PUBLIC_API_BASE ?? "").replace(/\/$/, "");
    fetch(`${base}/api/pricing${full ? "" : "?summary=true"}`, { signal: controller.signal }).then(async (response) => {
      if (!response.ok) throw new Error("Price catalogue could not be loaded.");
      const data = await response.json();
      if (!data?.snapshot_id || !Array.isArray(data.tiers) || (full && !Array.isArray(data.products))) throw Error("Incomplete catalogue. Please retry.");
      if (!controller.signal.aborted) setCatalogue(data);
    }).catch((reason) => { if (!controller.signal.aborted) setError(String(reason.message)); });
    return () => controller.abort();
  }, [attempt,full]);
  useEffect(() => {
    if (catalogue && !input.market_snapshot_id) update("market_snapshot_id", catalogue.snapshot_id);
  }, [catalogue, input.market_snapshot_id, update]);

  const byKind = useMemo(() => COMPONENTS.map(({kind}) => catalogue?.products?.filter(p => p.kind === kind) ?? []),[catalogue]);
  return <section className="equipment-pricing" aria-labelledby="equipment-price-title">
    <div className="subheading"><span>Equipment budget</span><h3 id="equipment-price-title">Choose how we price your system.</h3></div>
    <p>Use a market average, choose one of five price bands, or build your own component mix. Your installer’s entered quotation is always kept intact.</p>
    <label className="field"><span>Equipment pricing</span><select aria-label="Equipment pricing" value={input.equipment_pricing_mode} onChange={(event) => update("equipment_pricing_mode", event.target.value as CalculationInput["equipment_pricing_mode"])}>
      <option value="average">Market average · recommended</option><option value="tier">Five joint price bands</option><option value="components">Choose individual components / enter prices</option><option value="catalogue">Previous catalogue · historical comparison</option>
    </select></label>
    {(!catalogue || (full && !catalogue.products)) && !error && <p role="status">Loading the dated equipment catalogue…</p>}
    {error && <p role="alert">{error} <button type="button" className="text-button" onClick={() => setAttempt(attempt + 1)}>Retry</button></p>}
    {catalogue && <>
      <p className="pricing-source-note">Prices observed {new Date(catalogue.observed_at).toLocaleDateString("en-GB")}. Sources: <a href="https://solarpanelprices.pk/" target="_blank" rel="noreferrer">Solar Panel Prices</a> and <a href="https://www.solarprice.pk/" target="_blank" rel="noreferrer">SolarPrice.pk</a>. Listed prices can change; confirm stock, taxes, delivery and installation with your supplier.</p>
      {input.market_snapshot_id && input.market_snapshot_id !== catalogue.snapshot_id && <p role="alert">Your saved draft uses older prices. <button type="button" onClick={() => update("market_snapshot_id", catalogue.snapshot_id)}>Use this price snapshot</button></p>}
      {input.equipment_pricing_mode === "tier" && <fieldset className="pricing-tiers"><legend>One price band across panels, inverters and storage</legend>{catalogue.tiers.map((tier) => <label key={tier.value} className={input.equipment_price_tier === tier.value ? "selected" : ""}><input type="radio" name="equipment-tier" value={tier.value} checked={input.equipment_price_tier === tier.value} onChange={() => update("equipment_price_tier", tier.value)} /><span>{tier.label}</span></label>)}</fieldset>}
      {full && catalogue.products && <div className="pricing-components">{COMPONENTS.map((component,index) => <ComponentChoice key={component.kind} {...component} input={input} update={update} products={byKind[index]} />)}</div>}
      <p className="pricing-source-note">For inverters, the average or band selects a real listed model near that price level and costs whole units. Unmatched capacities are explicitly extrapolated. Bands describe price, not product quality. Averages compare similar equipment capacities and give each source equal weight. Batteries with unconfirmed chemistry and off-grid or unidentified inverters remain visible for reference, but cannot inherit incompatible model assumptions. Structure, wiring, protection and installation are budgeted separately. Large banks still require an engineered compatibility and supplier quote check.</p>
    </>}
  </section>;
}

function ComponentChoice({ kind, title, unit, input, update, products }: { kind: Kind; title: string; unit: string; input: CalculationInput; update: Update; products: Product[] }) {
  const [search, setSearch] = useState("");
  const idKey = `market_${kind}_id` as const;
  const rateKey = `manual_${kind}_rate` as const;
  const selected = products.find((p) => p.id === input[idKey]);
  const visible = useMemo(() => products.filter((p) => p.id === input[idKey] || p.name.toLowerCase().includes(search.toLowerCase())), [products, input[idKey], search]);
  return <fieldset className="component-choice"><legend>{title}</legend>
    <label className="field"><span>Search {title.toLowerCase()}</span><input type="search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Type a brand, model or capacity" /></label>
    <label className="field"><span>Listed component ({products.length} listings)</span><select value={input[idKey]} onChange={(e) => { update(idKey, e.target.value); update(rateKey, 0); }}><option value="">Average for comparable capacity</option>{useMemo(() => visible.map((p) => <option key={p.id} value={p.id} disabled={!p.eligible}>{p.name} · {money(p.price_pkr)} · {new URL(p.source_url).hostname}{!p.eligible ? ` — ${p.exclusion_reason}` : ""}</option>), [visible])}</select></label>
    {selected && <p className="pricing-source-note"><a href={selected.source_url} target="_blank" rel="noreferrer">View source listing</a> · {money(selected.price_pkr)} per listed unit{selected.rate !== null ? ` · ${money(selected.rate)}/${unit}` : ""}. Whole inverter / battery units are costed when a model is selected.</p>}
    <label className="field"><span>Or enter your own price (PKR/{unit})</span><input type="number" min={0} step="any" value={input[rateKey] || ""} placeholder="Leave blank to use the choice above" onChange={(e) => update(rateKey, Math.max(0, Number(e.target.value) || 0))} /></label>
    {input[rateKey] > 0 && <p className="pricing-source-note">Your entered rate takes priority over the listing above. It prices capacity, not a particular model.</p>}
  </fieldset>;
}
