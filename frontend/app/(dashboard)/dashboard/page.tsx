"use client";

import { useEffect, useState } from "react";

import { CategoryBreakdownChart, MonthlyTrendChart } from "@/components/DashboardCharts";
import { ErrorBanner } from "@/components/ErrorBanner";
import { StatCard } from "@/components/StatCard";
import { api, ApiError } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/format";
import type { DashboardStats } from "@/lib/types";

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<DashboardStats>("/dashboard")
      .then(setStats)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load your dashboard."));
  }, []);

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Dashboard</h1>
      <ErrorBanner message={error} />

      {stats && (
        <>
          {stats.other_currency_count > 0 && (
            <p className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
              Totals below are in {stats.base_currency}. {stats.other_currency_count} expense
              {stats.other_currency_count === 1 ? "" : "s"} in other currencies{" "}
              {stats.other_currency_count === 1 ? "isn't" : "aren't"} included — mixing currencies in one total
              wouldn&rsquo;t be meaningful.
            </p>
          )}

          <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-4">
            <StatCard label="Total expenses" value={formatCurrency(stats.total_expenses, stats.base_currency)} />
            <StatCard label="This month" value={formatCurrency(stats.monthly_expenses, stats.base_currency)} />
            <StatCard label="This week" value={formatCurrency(stats.weekly_expenses, stats.base_currency)} />
            <StatCard label="Expense count" value={String(stats.expense_count)} />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
            <StatCard
              label="Top category"
              value={stats.top_category ? stats.top_category.category_name : "—"}
              sub={stats.top_category ? `${formatCurrency(stats.top_category.total, stats.base_currency)} total` : undefined}
            />
            <StatCard
              label="Most frequent category"
              value={stats.frequent_category ? stats.frequent_category.category_name : "—"}
              sub={stats.frequent_category ? `${stats.frequent_category.count} transactions` : undefined}
            />
            <StatCard
              label="Biggest expense"
              value={stats.biggest_expense ? formatCurrency(stats.biggest_expense.amount, stats.base_currency) : "—"}
              sub={
                stats.biggest_expense
                  ? `${stats.biggest_expense.category_name} · ${formatDate(stats.biggest_expense.date)}`
                  : undefined
              }
            />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-2 text-sm font-medium text-slate-700">Spending by category</h2>
              <CategoryBreakdownChart data={stats.by_category} currency={stats.base_currency} />
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-2 text-sm font-medium text-slate-700">Last 6 months</h2>
              <MonthlyTrendChart data={stats.monthly_trend} currency={stats.base_currency} />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
