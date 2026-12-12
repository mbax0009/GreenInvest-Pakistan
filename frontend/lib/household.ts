export const DETAILED = "Detailed appliance analysis";
export const QUICK = "Quick estimate";
export const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const DAYS = [31,28,31,30,31,30,31,31,30,31,30,31];

export type Appliance = {
  appliance_id: string;
  category: string;
  name: string;
  quantity: number;
  running_power_w_each: number;
  starting_power_w_each: number;
  hours_per_day: number;
  days_per_week: number;
  active_months: number[];
  daytime_fraction: number;
  evening_fraction: number;
  overnight_fraction: number;
  maximum_simultaneous_quantity: number | null;
  maximum_simultaneous_starting_quantity: number | null;
  included_in_backup: boolean;
  backup_priority: string;
  notes: string;
  current_quantity?: number | null;
  included_in_current_use?: boolean;
  simultaneity_group?: string | null;
  future_additional_quantity?: number;
  future_start_year?: number | null;
};

export function validInventory(value: unknown): value is Appliance[] {
  if (!Array.isArray(value)) return false;
  const ids = new Set<string>();
  return value.every(a => {
    if (!a || typeof a.appliance_id !== "string" || !a.appliance_id || ids.has(a.appliance_id)) return false;
    ids.add(a.appliance_id);
    return typeof a.name === "string" && typeof a.category === "string"
      && Number.isInteger(a.quantity) && a.quantity > 0
      && Array.isArray(a.active_months) && a.active_months.length > 0
      && a.active_months.every((m: number) => Number.isInteger(m) && m >= 1 && m <= 12)
      && [a.running_power_w_each,a.starting_power_w_each,a.hours_per_day,a.days_per_week,
        a.daytime_fraction,a.evening_fraction,a.overnight_fraction].every(v => Number.isFinite(v) && v >= 0)
      && a.hours_per_day <= 24 && a.days_per_week <= 7
      && Math.abs(a.daytime_fraction + a.evening_fraction + a.overnight_fraction - 1) < 0.000001
      && (a.simultaneity_group == null || typeof a.simultaneity_group === "string")
      && [a.current_quantity, a.maximum_simultaneous_quantity, a.maximum_simultaneous_starting_quantity,
        a.future_additional_quantity].every(n => n == null || (Number.isInteger(n) && n >= 0));
  });
}

export const countNow = (a: Appliance) => a.current_quantity ?? (a.included_in_current_use === false ? 0 : a.quantity);
const daily = (a: Appliance) => countNow(a) * a.running_power_w_each * a.hours_per_day * a.days_per_week / 7000;
export const annual = (a: Appliance) => DAYS.reduce((sum,d,i) => sum + (a.active_months.includes(i+1) ? d : 0),0) * daily(a);

// Match load_profile_service. Explicit groups are mutually exclusive, rooms are independent.
export function household(rows: Appliance[]) {
  const months = DAYS.map(() => 0);
  const groups = new Map<string,[number,number]>();
  let quantity = 0;
  for (const row of rows) {
    const count = countNow(row);
    quantity += count;
    const energy = daily(row);
    DAYS.forEach((days,i) => { if (row.active_months.includes(i+1)) months[i] += days * energy; });
    if (!count || !row.included_in_backup) continue;
    const key = row.simultaneity_group?.trim() ? "group:" + row.simultaneity_group.trim().toLowerCase() : "row:" + row.appliance_id;
    const [run,start] = groups.get(key) ?? [0,0];
    const concurrent = Math.min(count,row.maximum_simultaneous_quantity ?? Math.ceil(count * .7));
    const starting = Math.min(concurrent,row.maximum_simultaneous_starting_quantity ?? 1);
    const watts = concurrent * row.running_power_w_each;
    groups.set(key, [Math.max(run,watts),Math.max(start,watts + starting * Math.max(0,row.starting_power_w_each-row.running_power_w_each))]);
  }
  let running = 0, surge = 0;
  groups.forEach(([r,s]) => { running += r; surge += s; });
  return { months, quantity, yearly: months.reduce((sum,n) => sum+n,0), running: running/1000, surge: surge/1000 };
}
