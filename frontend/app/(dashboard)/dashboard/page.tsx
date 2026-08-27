"use client";

import { useEffect, useState } from "react";
import clsx from "clsx";

import { CategoryBreakdownChart, CurrencyBreakdownChart, TrendChart } from "@/components/DashboardCharts";
import { ErrorBanner } from "@/components/ErrorBanner";
import { StatCard } from "@/components/StatCard";
import { api, ApiError } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/format";
import type { BiggestExpense, CategoryByCurrency, CurrencySummary, DashboardFilters, DashboardStats, TrendGranularity } from "@/lib/types";

function formatCurrencyList(rows: CurrencySummary[], fallbackCurrency: string): string[] {
  if (rows.length === 0) return [formatCurrency(0, fallbackCurrency)];
  return rows.map((r) => formatCurrency(r.total, r.currency));
}

function formatTopCategoryList(rows: CategoryByCurrency[]): string[] {
  if (rows.length === 0) return ["—"];
  if (rows.length === 1) return [rows[0].category_name];
  return rows.map((r) => `${r.category_name} · ${formatCurrency(r.total, r.currency)}`);
}

function formatBiggestExpenseList(rows: BiggestExpense[]): string[] {
  if (rows.length === 0) return ["—"];
  if (rows.length === 1) return [formatCurrency(rows[0].amount, rows[0].currency)];
  return rows.map((r) => `${formatCurrency(r.amount, r.currency)} · ${r.category_name}`);
}

const GRANULARITIES: { value: TrendGranularity; label: string }[] = [
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
];

const TREND_TITLE: Record<TrendGranularity, string> = {
  daily: "Last 30 days",
  weekly: "Last 3 months, by week",
  monthly: "Last 6 months",
};

function FilterChip({ label, onClear }: { label: string; onClear: () => void }) {
  return (
    <button
      onClick={onClear}
      className="inline-flex items-center gap-1 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-medium text-brand-800 hover:bg-brand-100"
    >
      {label}
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="h-3.5 w-3.5">
        <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
      </svg>
    </button>
  );
}

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<DashboardFilters>({ granularity: "monthly" });

  useEffect(() => {
    api
      .get<DashboardStats>("/dashboard", {
        category: filters.category,
        currency: filters.currency,
        date_from: filters.date_from,
        date_to: filters.date_to,
        granularity: filters.granularity,
      })
      .then(setStats)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load your dashboard."));
  }, [filters]);

  const clearAllFilters = () => setFilters((f) => ({ granularity: f.granularity }));
  const activeCategoryName = filters.category
    ? stats?.by_category.find((c) => c.category_id === filters.category)?.category_name
    : undefined;
  const hasActiveFilters = Boolean(filters.category || filters.currency || filters.date_from);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold text-slate-900">Dashboard</h1>
        {hasActiveFilters && (
          <div className="flex flex-wrap items-center gap-2">
            {filters.category && (
              <FilterChip
                label={`Category: ${activeCategoryName ?? filters.category}`}
                onClear={() => setFilters((f) => ({ ...f, category: undefined }))}
              />
            )}
            {filters.currency && (
              <FilterChip
                label={`Currency: ${filters.currency}`}
                onClear={() => setFilters((f) => ({ ...f, currency: undefined }))}
              />
            )}
            {filters.date_from && (
              <FilterChip
                label={`${formatDate(filters.date_from)}${filters.date_to && filters.date_to !== filters.date_from ? ` – ${formatDate(filters.date_to)}` : ""}`}
                onClear={() => setFilters((f) => ({ ...f, date_from: undefined, date_to: undefined }))}
              />
            )}
            <button onClick={clearAllFilters} className="text-xs font-medium text-slate-500 underline hover:text-slate-700">
              Clear all filters
            </button>
          </div>
        )}
      </div>

      <ErrorBanner message={error} />

      {stats && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-4">
            <StatCard label="Total expenses" value={formatCurrencyList(stats.by_currency, stats.base_currency)} />
            <StatCard label="This month" value={formatCurrencyList(stats.monthly_by_currency, stats.base_currency)} />
            <StatCard label="This week" value={formatCurrencyList(stats.weekly_by_currency, stats.base_currency)} />
            <StatCard label="Expense count" value={String(stats.expense_count)} />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 sm:gap-4">
            <StatCard
              label="Top category"
              value={formatTopCategoryList(stats.top_category_by_currency)}
              sub={
                stats.top_category_by_currency.length === 1
                  ? `${formatCurrency(stats.top_category_by_currency[0].total, stats.top_category_by_currency[0].currency)} total`
                  : undefined
              }
            />
            <StatCard
              label="Most frequent category"
              value={stats.frequent_category ? stats.frequent_category.category_name : "—"}
              sub={stats.frequent_category ? `${stats.frequent_category.count} transactions` : undefined}
            />
            <StatCard
              label="Biggest expense"
              value={formatBiggestExpenseList(stats.biggest_expense_by_currency)}
              sub={
                stats.biggest_expense_by_currency.length === 1
                  ? `${stats.biggest_expense_by_currency[0].category_name} · ${formatDate(stats.biggest_expense_by_currency[0].date)}`
                  : undefined
              }
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-2 text-sm font-medium text-slate-700">Spending by category</h2>
              <CategoryBreakdownChart
                data={stats.by_category}
                currency={stats.base_currency}
                activeCategoryId={filters.category}
                onSelectCategory={(category) => setFilters((f) => ({ ...f, category }))}
              />
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <h2 className="mb-2 text-sm font-medium text-slate-700">Spending by currency</h2>
              <CurrencyBreakdownChart
                data={stats.by_currency}
                activeCurrency={filters.currency}
                onSelectCurrency={(currency) => setFilters((f) => ({ ...f, currency }))}
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-medium text-slate-700">{TREND_TITLE[filters.granularity]}</h2>
              <div className="inline-flex rounded-md border border-slate-200 p-0.5">
                {GRANULARITIES.map((g) => (
                  <button
                    key={g.value}
                    onClick={() => setFilters((f) => ({ ...f, granularity: g.value }))}
                    className={clsx(
                      "rounded px-2 py-1 text-xs font-medium",
                      filters.granularity === g.value ? "bg-brand-600 text-white" : "text-slate-500 hover:bg-slate-100"
                    )}
                  >
                    {g.label}
                  </button>
                ))}
              </div>
            </div>
            <TrendChart
              points={stats.trend.points}
              granularity={stats.trend.granularity}
              currency={stats.base_currency}
              activeDateFrom={filters.date_from}
              onSelectPeriod={(date_from, date_to) => setFilters((f) => ({ ...f, date_from, date_to }))}
            />
          </div>
        </>
      )}
    </div>
  );
}
