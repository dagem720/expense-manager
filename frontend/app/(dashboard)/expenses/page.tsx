"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/Button";
import { ErrorBanner } from "@/components/ErrorBanner";
import { ExpenseForm } from "@/components/ExpenseForm";
import { ExpenseTable } from "@/components/ExpenseTable";
import { Modal } from "@/components/Modal";
import { api, ApiError } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import type { ExpenseInput } from "@/lib/schemas";
import type { Category, Expense, PaginatedResult } from "@/lib/types";

const PAGE_SIZE = 20;

type EditingState = { mode: "create" } | { mode: "edit"; expense: Expense } | null;

export default function ExpensesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [count, setCount] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [ordering, setOrdering] = useState("-date");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [editing, setEditing] = useState<EditingState>(null);
  const [deleteTarget, setDeleteTarget] = useState<Expense | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Category[]>("/categories").then(setCategories).catch(() => undefined);
  }, []);

  const loadExpenses = () => {
    api
      .get<PaginatedResult<Expense>>("/expenses", {
        search: search || undefined,
        category: category || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        ordering,
        limit: PAGE_SIZE,
        offset,
      })
      .then((result) => {
        setExpenses(result.results);
        setCount(result.count);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load expenses."));
  };

  useEffect(() => {
    const timeout = setTimeout(loadExpenses, 300);
    return () => clearTimeout(timeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, category, dateFrom, dateTo, ordering, offset]);

  const resetToFirstPage = () => setOffset(0);
  const activeFilterCount = [search, category, dateFrom, dateTo].filter(Boolean).length;

  const handleCreate = async (values: ExpenseInput) => {
    await api.post("/expenses", values);
    setEditing(null);
    loadExpenses();
  };

  const handleUpdate = async (id: number, values: ExpenseInput) => {
    await api.patch(`/expenses/${id}`, values);
    setEditing(null);
    loadExpenses();
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.delete(`/expenses/${deleteTarget.id}`);
      setDeleteTarget(null);
      loadExpenses();
    } catch (err) {
      setDeleteError(err instanceof ApiError ? err.message : "Could not delete this expense.");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-slate-900">Expenses</h1>
        <Button onClick={() => setEditing({ mode: "create" })}>Add expense</Button>
      </div>

      <ErrorBanner message={error} />

      {editing && (
        <Modal title={editing.mode === "edit" ? "Edit expense" : "Add expense"} onClose={() => setEditing(null)}>
          <ExpenseForm
            categories={categories}
            initial={editing.mode === "edit" ? editing.expense : undefined}
            onCancel={() => setEditing(null)}
            onSubmit={(values) => (editing.mode === "edit" ? handleUpdate(editing.expense.id, values) : handleCreate(values))}
          />
        </Modal>
      )}

      <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <button
          onClick={() => setFiltersOpen((v) => !v)}
          className="flex w-full items-center justify-between px-4 py-3 text-sm font-medium text-slate-700 sm:hidden"
        >
          <span>
            Filters {activeFilterCount > 0 && <span className="text-brand-600">({activeFilterCount})</span>}
          </span>
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 20 20"
            fill="currentColor"
            className={`h-4 w-4 transition-transform ${filtersOpen ? "rotate-180" : ""}`}
          >
            <path fillRule="evenodd" d="M5.23 7.21a.75.75 0 0 1 1.06.02L10 11.168l3.71-3.938a.75.75 0 1 1 1.08 1.04l-4.25 4.5a.75.75 0 0 1-1.08 0l-4.25-4.5a.75.75 0 0 1 .02-1.06Z" clipRule="evenodd" />
          </svg>
        </button>
        <p className="hidden px-4 pt-3 text-sm font-medium text-slate-700 sm:block">Filters</p>

        <div className={`${filtersOpen ? "flex" : "hidden"} flex-col gap-3 border-t border-slate-100 p-4 sm:flex sm:border-t-0 sm:pt-2 sm:flex-row sm:flex-wrap sm:items-end`}>
          <label className="flex flex-1 flex-col gap-1 sm:min-w-[180px]">
            <span className="text-xs font-medium text-slate-500">Search</span>
            <input
              placeholder="Search description…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                resetToFirstPage();
              }}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium text-slate-500">Category</span>
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                resetToFirstPage();
              }}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium text-slate-500">From</span>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                resetToFirstPage();
              }}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium text-slate-500">To</span>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                resetToFirstPage();
              }}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium text-slate-500">Sort by</span>
            <select
              value={ordering}
              onChange={(e) => {
                setOrdering(e.target.value);
                resetToFirstPage();
              }}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="-date">Newest first</option>
              <option value="date">Oldest first</option>
              <option value="-amount">Amount: high to low</option>
              <option value="amount">Amount: low to high</option>
            </select>
          </label>
        </div>
      </div>

      <ExpenseTable
        expenses={expenses}
        onEdit={(expense) => setEditing({ mode: "edit", expense })}
        onDelete={(expense) => {
          setDeleteError(null);
          setDeleteTarget(expense);
        }}
      />

      {deleteTarget && (
        <Modal title="Delete expense" onClose={() => (deleting ? undefined : setDeleteTarget(null))}>
          <div className="flex flex-col gap-4">
            <ErrorBanner message={deleteError} />
            <p className="text-sm text-slate-600">
              Delete{" "}
              <span className="font-medium text-slate-900">
                {deleteTarget.description || deleteTarget.category_name}
              </span>{" "}
              ({formatCurrency(deleteTarget.amount)})? This can&rsquo;t be undone.
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setDeleteTarget(null)} disabled={deleting}>
                Cancel
              </Button>
              <Button variant="danger" onClick={confirmDelete} disabled={deleting}>
                {deleting ? "Deleting…" : "Delete"}
              </Button>
            </div>
          </div>
        </Modal>
      )}

      <div className="flex items-center justify-between text-sm text-slate-500">
        <span>
          {count === 0 ? "0" : `${offset + 1}-${Math.min(offset + PAGE_SIZE, count)}`} of {count}
        </span>
        <div className="flex gap-2">
          <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
            Previous
          </Button>
          <Button variant="secondary" disabled={offset + PAGE_SIZE >= count} onClick={() => setOffset(offset + PAGE_SIZE)}>
            Next
          </Button>
        </div>
      </div>
    </div>
  );
}
