"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatCurrency } from "@/lib/format";
import type { CurrencySummary, DashboardStats, TrendGranularity, TrendPoint } from "@/lib/types";

const COLORS = ["#2563eb", "#0ea5e9", "#22c55e", "#f59e0b", "#ef4444", "#8b5cf6", "#14b8a6"];

function formatPeriodLabel(period: string, periodEnd: string, granularity: TrendGranularity): string {
  const start = new Date(`${period}T00:00:00`);
  if (granularity === "monthly") return start.toLocaleDateString("en-US", { month: "short" });
  if (granularity === "daily") return start.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  // weekly: a 7-day (or shorter, for the 22-end bucket) range within one
  // month — e.g. "Aug 22–31" — since a bucket never spans two months.
  const end = new Date(`${periodEnd}T00:00:00`);
  const startLabel = start.toLocaleDateString("en-US", { month: "short", day: "numeric" });
  return `${startLabel}–${end.getDate()}`;
}

interface CategoryBreakdownChartProps {
  data: DashboardStats["by_category"];
  currency: string;
  activeCategoryId?: number;
  onSelectCategory: (categoryId: number | undefined) => void;
}

export function CategoryBreakdownChart({ data, currency, activeCategoryId, onSelectCategory }: CategoryBreakdownChartProps) {
  if (data.length === 0) {
    return <p className="text-sm text-slate-500">No expenses yet — add one to see your breakdown.</p>;
  }

  const chartData = data.map((row) => ({ name: row.category_name, value: Number(row.total), category_id: row.category_id }));

  return (
    <ResponsiveContainer width="100%" height={280}>
      <PieChart>
        <Pie
          data={chartData}
          dataKey="value"
          nameKey="name"
          cx="50%"
          cy="50%"
          outerRadius={90}
          label
          onClick={(entry) => onSelectCategory(activeCategoryId === entry.category_id ? undefined : entry.category_id)}
          className="cursor-pointer"
        >
          {chartData.map((entry, index) => (
            <Cell
              key={index}
              fill={COLORS[index % COLORS.length]}
              opacity={activeCategoryId === undefined || activeCategoryId === entry.category_id ? 1 : 0.35}
            />
          ))}
        </Pie>
        <Tooltip formatter={(value: number) => formatCurrency(value, currency)} />
        <Legend />
      </PieChart>
    </ResponsiveContainer>
  );
}

interface CurrencyBreakdownChartProps {
  data: CurrencySummary[];
  activeCurrency?: string;
  onSelectCurrency: (currency: string | undefined) => void;
}

export function CurrencyBreakdownChart({ data, activeCurrency, onSelectCurrency }: CurrencyBreakdownChartProps) {
  if (data.length === 0) {
    return <p className="text-sm text-slate-500">No expenses yet — add one to see your currency mix.</p>;
  }

  const chartData = data.map((row) => ({ name: row.currency, value: Number(row.total), currency: row.currency }));

  return (
    <ResponsiveContainer width="100%" height={280}>
      <PieChart>
        <Pie
          data={chartData}
          dataKey="value"
          nameKey="name"
          cx="50%"
          cy="50%"
          outerRadius={90}
          label
          onClick={(entry) => onSelectCurrency(activeCurrency === entry.currency ? undefined : entry.currency)}
          className="cursor-pointer"
        >
          {chartData.map((entry, index) => (
            <Cell
              key={index}
              fill={COLORS[index % COLORS.length]}
              opacity={activeCurrency === undefined || activeCurrency === entry.currency ? 1 : 0.35}
            />
          ))}
        </Pie>
        {/* Each slice is already single-currency (grouped, never summed
            across), so its own tooltip can format in that slice's currency
            rather than the dashboard's overall reporting currency. */}
        <Tooltip formatter={(value: number, _name, item) => formatCurrency(value, item.payload.currency)} />
        <Legend />
      </PieChart>
    </ResponsiveContainer>
  );
}

interface TrendChartProps {
  points: TrendPoint[];
  granularity: TrendGranularity;
  currency: string;
  activeDateFrom?: string;
  onSelectPeriod: (dateFrom: string | undefined, dateTo: string | undefined) => void;
}

export function TrendChart({ points, granularity, currency, activeDateFrom, onSelectPeriod }: TrendChartProps) {
  if (points.length === 0) {
    return <p className="text-sm text-slate-500">Not enough history yet to show a trend.</p>;
  }

  const chartData = points.map((p) => ({
    label: formatPeriodLabel(p.period, p.period_end, granularity),
    total: Number(p.total),
    period: p.period,
    period_end: p.period_end,
  }));

  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={chartData}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="label" tickLine={false} axisLine={false} />
        <YAxis tickLine={false} axisLine={false} width={70} tickFormatter={(v) => formatCurrency(v, currency)} />
        <Tooltip formatter={(value: number) => formatCurrency(value, currency)} />
        <Bar
          dataKey="total"
          radius={[4, 4, 0, 0]}
          className="cursor-pointer"
          onClick={(entry) =>
            onSelectPeriod(
              activeDateFrom === entry.period ? undefined : entry.period,
              activeDateFrom === entry.period ? undefined : entry.period_end
            )
          }
        >
          {chartData.map((entry, index) => (
            <Cell
              key={index}
              fill="#2563eb"
              opacity={activeDateFrom === undefined || activeDateFrom === entry.period ? 1 : 0.35}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
