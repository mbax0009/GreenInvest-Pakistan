"use client";

import { useEffect, useRef, useState } from "react";
import { annual, countNow, household, MONTHS, type Appliance } from "@/lib/household";
import { BatteryIcon, HomeIcon, SunIcon } from "./Icons";
import "./appliances.css";

type Preset = [name: string, watts: number, starting: number, hours: number, day: number, evening: number];
const presets: Record<string,Preset[]> = {
  "Cooling & heating": [
    ["Ceiling fan",75,100,10,40,30], ["Inverter fan",35,45,10,40,30], ["Pedestal fan",60,90,6,40,30],
    ["Air conditioner",1200,1800,6,35,30], ["Air cooler",180,250,8,50,40], ["Room heater",1500,1500,3,20,70],
    ["Electric geyser",2000,2000,1,70,30], ["Exhaust fan",35,50,3,60,40],
  ],
  "Lighting & electronics": [
    ["LED bulb",10,10,6,10,75], ["Tube light",20,20,6,15,75], ["Television",90,90,4,30,65],
    ["Wi-Fi router",12,12,24,50,25], ["Laptop",60,60,5,60,35], ["Desktop computer",250,250,5,50,45],
    ["Phone charger",15,15,2,50,30], ["Security cameras",40,40,24,50,25], ["Game console",180,180,2,30,65],
  ],
  "Kitchen": [
    ["Refrigerator",150,600,8,50,25], ["Deep freezer",200,800,8,50,25], ["Microwave",1200,1200,.25,50,50],
    ["Electric kettle",1800,1800,.2,70,30], ["Air fryer",1500,1500,.5,40,60], ["Oven",2000,2000,.5,50,50],
    ["Induction hob",1800,1800,1,60,40], ["Blender",400,600,.1,80,20], ["Water dispenser",400,500,3,60,30],
    ["Dishwasher",1200,1500,1,40,60],
  ],
  "Water, laundry & other": [
    ["Water pump",750,2250,1,80,20], ["Washing machine",500,1000,1,90,10], ["Clothes dryer",2000,2400,1,80,20],
    ["Iron",1000,1000,.5,60,40], ["Vacuum cleaner",900,1200,.25,90,10], ["EV charger",3300,3300,3,20,20],
  ],
};
const all = Object.values(presets).flat();
const fullYear = MONTHS.map((_,i) => i+1);
const fmt = new Intl.NumberFormat("en-PK",{maximumFractionDigits:1});
const id = () => globalThis.crypto?.randomUUID?.() ?? Date.now().toString(36) + Math.random().toString(36).slice(2);

function Editor({ row, close, save }: { row?: Appliance; close: () => void; save: (a: Appliance) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preset,setPreset] = useState("");
  const [months,setMonths] = useState(row?.active_months ?? fullYear);
  const [error,setError] = useState("");
  const template = all.find(a => a[0] === preset);
  const original = preset ? undefined : row;
  useEffect(() => { dialog.current?.showModal(); }, []);
  const field = (name:string, label:string, value:number | undefined, min:number, max:number, step="any", placeholder="") =>
    <label>{label}<input type="number" name={name} defaultValue={value} required={!placeholder} min={min} max={max} step={step} placeholder={placeholder} /></label>;

  return <dialog className="ap-dialog" ref={dialog} onCancel={close} aria-labelledby="ap-title">
    <form onSubmit={e => {
      e.preventDefault();
      const data = new FormData(e.currentTarget);
      const str = (key:string) => String(data.get(key) ?? "").trim();
      const num = (key:string) => Number(str(key));
      const qty = num("qty"), run = str("run") ? num("run") : qty + num("future"), start = str("start") ? num("start") : 1;
      if (!str("name")) return setError("Give this appliance a name.");
      if (num("starting") < num("power")) return setError("Starting watts must be at least the running watts.");
      if (num("day")+num("evening") > 100) return setError("Daytime and evening use together cannot exceed 100%.");
      if (!months.length) return setError("Choose at least one active month.");
      if (start > run || run > qty + num("future")) return setError("Check the quantities. Starting together cannot exceed running together or the total number of units.");
      save({
        ...row, appliance_id: row?.appliance_id ?? id(), category: str("room") || "Whole home", name: str("name"),
        quantity: Math.max(1,qty), current_quantity: qty, included_in_current_use: qty > 0,
        running_power_w_each: num("power"), starting_power_w_each: num("starting"),
        hours_per_day: num("hours"), days_per_week: num("days"), active_months: months,
        daytime_fraction: num("day")/100, evening_fraction: num("evening")/100,
        overnight_fraction: (100-num("day")-num("evening"))/100,
        maximum_simultaneous_quantity: str("run") ? run : qty + num("future"),
        maximum_simultaneous_starting_quantity: start, included_in_backup: data.has("backup"),
        backup_priority: str("priority"), notes: str("notes"), simultaneity_group: str("group") || null,
        future_additional_quantity: num("future"), future_start_year: num("future") ? num("year") : null,
        included_in_future_use: num("future") > 0,
      } as Appliance);
    }}>
      <header><h2 id="ap-title">{row ? "Edit appliance" : "Add appliance"}</h2><button type="button" onClick={close} aria-label="Close editor">×</button></header>
      <div className="ap-body">
        {!row && <label>Choose a starting point<select autoFocus value={preset} onChange={e => setPreset(e.target.value)}>
          <option value="">Custom appliance</option>
          {Object.entries(presets).map(([group,items]) => <optgroup key={group} label={group}>{items.map(([name]) => <option key={name}>{name}</option>)}</optgroup>)}
        </select></label>}
        <p>Presets are examples. Check your device label and use the hours it actually draws power, especially for a fridge or AC.</p>
        <div className="ap-grid">
          <label key={"n"+preset}>Appliance name<input name="name" required maxLength={90} placeholder="e.g. Inverter AC" defaultValue={original?.name ?? preset}/></label>
          <label>Room or area<input name="room" list="ap-rooms" maxLength={60} placeholder="Whole home" defaultValue={row?.category}/></label>
          <datalist id="ap-rooms">{["Bedroom","Lounge","Kitchen","Study","Bathroom","Laundry","Outdoors","Whole home"].map(room => <option key={room}>{room}</option>)}</datalist>
        </div>
        <div className="ap-grid thirds" key={preset}>
          {field("qty","Quantity",row ? countNow(row) : 1,1,10000,"1")}
          {field("power","Running W each",original?.running_power_w_each ?? template?.[1],.01,1000000)}
          {field("starting","Starting W each",original?.starting_power_w_each ?? template?.[2],.01,1000000)}
          {field("hours","Hours / day",original?.hours_per_day ?? template?.[3] ?? 1,.001,24)}
          {field("days","Days / week",row?.days_per_week ?? 7,.01,7)}
          {field("run","Run together",row?.maximum_simultaneous_quantity ?? undefined,1,10000,"1","All units")}
        </div>
        <fieldset><legend>Active months</legend>
          <div className="ap-seasons">{[["All year",fullYear],["Summer",[4,5,6,7,8,9]],["Winter",[11,12,1,2]]].map(([label,list]) =>
            <button type="button" key={String(label)} onClick={() => setMonths(list as number[])}>{String(label)}</button>)}</div>
          <div className="ap-months">{MONTHS.map((m,i) => <button type="button" key={m} aria-pressed={months.includes(i+1)}
            onClick={() => setMonths(months.includes(i+1) ? months.filter(n => n!==i+1) : [...months,i+1].sort((a,b)=>a-b))}>{m}</button>)}</div>
        </fieldset>
        <label className="ap-check"><input name="backup" type="checkbox" defaultChecked={row?.included_in_backup}/>Keep on during outages</label>
        <details open={!!error}><summary>Usage timing, backup priority and future additions</summary>
          <div className="ap-grid" key={"t"+preset}>
            {field("day","Daytime %",original ? +(original.daytime_fraction*100).toFixed(6) : template?.[4] ?? 50,0,100)}
            {field("evening","Evening %",original ? +(original.evening_fraction*100).toFixed(6) : template?.[5] ?? 35,0,100)}
          </div>
          <p>The remaining share is overnight. Give appliances the same exclusive group only if they never run together.</p>
          <div className="ap-grid">
            {field("start","Start together",row?.maximum_simultaneous_starting_quantity ?? 1,1,10000,"1")}
            <label>Backup priority<select name="priority" defaultValue={row?.backup_priority ?? "Essential"}>{["Critical","Essential","Important","Optional"].map(p => <option key={p}>{p}</option>)}</select></label>
            {field("future","Additional units",row?.future_additional_quantity ?? 0,0,10000,"1")}
            {field("year","Add in year",row?.future_start_year ?? 2,1,50,"1")}
            <label>Exclusive group<input name="group" maxLength={60} defaultValue={row?.simultaneity_group ?? ""}/></label>
            <label>Model or notes (no personal details)<input name="notes" maxLength={250} defaultValue={row?.notes}/></label>
          </div>
        </details>
      </div>
      <footer>{error && <p role="alert">{error}</p>}<button type="button" onClick={close}>Cancel</button><button type="submit" className="ap-primary">{row ? "Save changes" : "Add to home"}</button></footer>
    </form>
  </dialog>;
}

export function AppliancePlanner({rows, change, summary}: { rows: Appliance[]; change: (rows:Appliance[]) => void; summary: ReturnType<typeof household> }) {
  const [editing,edit] = useState<number | null>(null);
  const [deleted,remove] = useState<{row:Appliance;index:number} | null>(null);
  const [room,filter] = useState("");
  const rooms = Array.from(new Set(rows.map(a => a.category)));
  const active = rooms.includes(room) ? room : "";
  const peak = Math.max(...summary.months,1);
  return <section className="ap" aria-label="Appliance planner">
    <div className="ap-overview">
      <div><span><HomeIcon/> {summary.quantity} appliance{summary.quantity === 1 ? "" : "s"} · {rooms.length} area{rooms.length === 1 ? "" : "s"}</span>
        <strong>{fmt.format(summary.yearly/12)} <small>kWh / month</small></strong>
        <span>{fmt.format(summary.yearly)} kWh per year</span>
      </div>
      <div className="ap-bars" aria-label="Monthly electricity consumption">{summary.months.map((n,i) =>
        <span key={i} title={MONTHS[i]+" · "+fmt.format(n)+" kWh"} aria-label={MONTHS[i]+" "+fmt.format(n)+" kWh"}>
          <i style={{height: Math.max(2,n/peak*74)+"%"}}/>{MONTHS[i]}</span>)}</div>
    </div>
    <div className="ap-toolbar"><h2>Your appliances</h2><button className="ap-primary" onClick={() => edit(-1)} type="button">+ Add appliance</button></div>
    {deleted && <p role="status">{deleted.row.name} removed. <button type="button" onClick={() => {
      const next = rows.slice(); next.splice(deleted.index,0,deleted.row); change(next); remove(null);
    }}>Undo</button></p>}
    {!rows.length && <div className="ap-empty"><SunIcon/><b>Start with one room</b><p>Choose a device or enter your own. Add different schedules as separate rows. Your bill-based estimate stays available in the other tabs.</p></div>}
    {rooms.length > 1 && <select aria-label="Filter by room" value={active} onChange={e => filter(e.target.value)}><option value="">All rooms</option>{rooms.map(r => <option key={r}>{r}</option>)}</select>}
    {rows.map((a,i) => active && active !== a.category ? null : <article key={a.appliance_id}>
      <div><b>{countNow(a)} × {a.name}</b> {a.included_in_backup && <span className="ap-tag">Backup</span>}
        <p>{a.category} · {a.running_power_w_each} W · {a.hours_per_day} h/day · {a.days_per_week} d/week · {a.active_months.length} months</p>
        {!!a.future_additional_quantity && <p>+{a.future_additional_quantity} in year {a.future_start_year}</p>}
        <div className="ap-share"><i style={{width: annual(a)/Math.max(1,summary.yearly)*100+"%"}}/></div>
      </div>
      <b>{fmt.format(annual(a)/12)} <small>kWh/mo</small></b>
      <div className="ap-actions">
        <button type="button" onClick={() => edit(i)}>Edit</button>
        <button type="button" onClick={() => change([...rows,{...a,appliance_id:id()}])}>Duplicate</button>
        <button type="button" onClick={() => { remove({row:a,index:i}); change(rows.filter(x => x !== a)); }}>Remove</button>
      </div>
    </article>)}
    {rows.length > 0 && <div className="ap-note"><BatteryIcon/><div><b>{summary.running.toFixed(3)} kW backup · {summary.surge.toFixed(3)} kW starting</b><p>Choose outage backup in Design limits to size storage for marked devices. Annual totals show current use. Additional units enter the forecast in their start year.</p></div></div>}
    {editing !== null && <Editor row={rows[editing]} close={() => edit(null)} save={a => {
      change(editing < 0 ? [...rows,a] : rows.map((old,i) => i===editing ? a : old)); filter(""); edit(null);
    }}/>}
  </section>;
}
