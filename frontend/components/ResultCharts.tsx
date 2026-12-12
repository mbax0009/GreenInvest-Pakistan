"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SensitivityRow } from "@/lib/types";

type EnergyPoint = {
  month: string;
  use: number;
  solar: number;
  grid: number;
};

type BillPoint = {
  month: string;
  before: number;
  after: number;
};

function money(value: unknown): string {
  const number = Number(value ?? 0);
  return Number.isFinite(number)
    ? `PKR ${Math.round(number).toLocaleString("en-PK")}`
    : "Not available";
}

export function EnergyChart({ data }: { data: EnergyPoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={360}>
      <LineChart data={data}>
        <CartesianGrid stroke="#D8E1DA" strokeDasharray="3 3" />
        <XAxis dataKey="month" stroke="#52675E" />
        <YAxis stroke="#52675E" />
        <Tooltip contentStyle={{ borderRadius: 12, borderColor: "#A8BBB0" }} />
        <Legend />
        <Line type="monotone" dataKey="use" name="Electricity use" stroke="#10251F" strokeWidth={3} dot={false} />
        <Line type="monotone" dataKey="solar" name="Solar generation" stroke="#0E7658" strokeWidth={3} dot={false} />
        <Line type="monotone" dataKey="grid" name="Grid purchases" stroke="#B66C08" strokeWidth={3} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function BillChart({ data }: { data: BillPoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={390}>
      <LineChart data={data}>
        <CartesianGrid stroke="#D8E1DA" strokeDasharray="3 3" />
        <XAxis dataKey="month" stroke="#52675E" />
        <YAxis stroke="#52675E" tickFormatter={(value) => `${Math.round(Number(value) / 1000)}k`} />
        <Tooltip formatter={(value) => money(value)} contentStyle={{ borderRadius: 12, borderColor: "#A8BBB0" }} />
        <Legend />
        <Line type="monotone" dataKey="before" name="Before solar" stroke="#A33F37" strokeWidth={3} />
        <Line type="monotone" dataKey="after" name="After solar" stroke="#0E7658" strokeWidth={3} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function SensitivityChart({ data }: { data: SensitivityRow[] }) {
  return (
    <ResponsiveContainer width="100%" height={Math.max(330, data.length * 54)}>
      <BarChart data={data} layout="vertical" margin={{ left: 18, right: 22 }}>
        <CartesianGrid stroke="#D8E1DA" strokeDasharray="3 3" />
        <XAxis type="number" tickFormatter={(value) => `${Math.round(Number(value) / 1_000_000)}m`} />
        <YAxis type="category" dataKey="Driver" width={125} tick={{ fontSize: 13 }} />
        <Tooltip formatter={(value) => money(value)} contentStyle={{ borderRadius: 12, borderColor: "#A8BBB0" }} />
        <Legend />
        <Bar dataKey="Lower-case NPV" name="Lower case" fill="#B66C08" radius={[0, 5, 5, 0]} />
        <Bar dataKey="Base NPV" name="Selected plan" fill="#10251F" radius={[0, 5, 5, 0]} />
        <Bar dataKey="Upper-case NPV" name="Upper case" fill="#0E7658" radius={[0, 5, 5, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function UncertaintyHistogram({ values }: { values: number[] }) {
  const finite = values.filter(Number.isFinite);
  const minimum = finite.length ? Math.min(...finite) : 0;
  const maximum = finite.length ? Math.max(...finite) : 1;
  const binCount = Math.min(24, Math.max(8, Math.round(Math.sqrt(finite.length))));
  const width = maximum === minimum ? 1 : (maximum - minimum) / binCount;
  const bins = Array.from({ length: binCount }, (_, index) => ({
    label: `${((minimum + index * width) / 1_000_000).toFixed(1)}m`,
    cases: 0,
  }));
  finite.forEach((value) => {
    const index = Math.min(binCount - 1, Math.max(0, Math.floor((value - minimum) / width)));
    bins[index].cases += 1;
  });
  return (
    <ResponsiveContainer width="100%" height={360}>
      <BarChart data={bins}>
        <CartesianGrid stroke="#D8E1DA" strokeDasharray="3 3" />
        <XAxis dataKey="label" interval="preserveStartEnd" tick={{ fontSize: 13 }} />
        <YAxis allowDecimals={false} />
        <Tooltip contentStyle={{ borderRadius: 12, borderColor: "#A8BBB0" }} />
        <Bar dataKey="cases" name="Simulated cases" fill="#0E7658" radius={[6, 6, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
