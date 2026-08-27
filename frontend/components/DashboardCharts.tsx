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
import type { DashboardStats } from "@/lib/types";

const COLORS = ["#2563eb", "#0ea5e9", "#22c55e", "#f59e0b", "#ef4444", "#8b5cf6", "#14b8a6"];

export function CategoryBreakdownChart({ data, currency }: { data: DashboardStats["by_category"]; currency: string }) {
  if (data.length === 0) {
    return <p className="text-sm text-slate-500">No expenses yet — add one to see your breakdown.</p>;
  }

  const chartData = data.map((row) => ({ name: row.category_name, value: Number(row.total) }));

  return (
    <ResponsiveContainer width="100%" height={280}>
      <PieChart>
        <Pie data={chartData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={90} label>
          {chartData.map((_, index) => (
            <Cell key={index} fill={COLORS[index % COLORS.length]} />
          ))}
        </Pie>
        <Tooltip formatter={(value: number) => formatCurrency(value, currency)} />
        <Legend />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function MonthlyTrendChart({ data, currency }: { data: DashboardStats["monthly_trend"]; currency: string }) {
  if (data.length === 0) {
    return <p className="text-sm text-slate-500">Not enough history yet to show a trend.</p>;
  }

  const chartData = data.map((row) => ({
    month: new Date(`${row.month}T00:00:00`).toLocaleDateString("en-US", { month: "short" }),
    total: Number(row.total),
  }));

  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={chartData}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="month" tickLine={false} axisLine={false} />
        <YAxis tickLine={false} axisLine={false} width={70} tickFormatter={(v) => formatCurrency(v, currency)} />
        <Tooltip formatter={(value: number) => formatCurrency(value, currency)} />
        <Bar dataKey="total" fill="#2563eb" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
