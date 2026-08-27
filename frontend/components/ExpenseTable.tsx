"use client";

import { useEffect, useRef } from "react";

import { formatCurrency, formatDate } from "@/lib/format";
import type { Expense } from "@/lib/types";

interface ExpenseTableProps {
  expenses: Expense[];
  onEdit: (expense: Expense) => void;
  onDelete: (expense: Expense) => void;
  ordering: string;
  onSort: (field: string) => void;
  selectedIds: Set<number>;
  onToggleSelect: (id: number) => void;
  onToggleSelectAll: (checked: boolean) => void;
}

const SORTABLE_COLUMNS: { field: string; label: string; align?: "right" }[] = [
  { field: "date", label: "Date" },
  { field: "category", label: "Category" },
  { field: "description", label: "Description" },
  { field: "amount", label: "Amount", align: "right" },
];

function SortIcon({ direction }: { direction: "asc" | "desc" | null }) {
  if (!direction) {
    return (
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="h-3.5 w-3.5 text-slate-300">
        <path d="M10 3a.75.75 0 0 1 .75.75v10.638l3.96-4.158a.75.75 0 1 1 1.08 1.04l-5.25 5.5a.75.75 0 0 1-1.08 0l-5.25-5.5a.75.75 0 1 1 1.08-1.04l3.96 4.158V3.75A.75.75 0 0 1 10 3Z" />
      </svg>
    );
  }
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 20 20"
      fill="currentColor"
      className={`h-3.5 w-3.5 text-brand-600 transition-transform ${direction === "asc" ? "rotate-180" : ""}`}
    >
      <path d="M10 3a.75.75 0 0 1 .75.75v10.638l3.96-4.158a.75.75 0 1 1 1.08 1.04l-5.25 5.5a.75.75 0 0 1-1.08 0l-5.25-5.5a.75.75 0 1 1 1.08-1.04l3.96 4.158V3.75A.75.75 0 0 1 10 3Z" />
    </svg>
  );
}

export function ExpenseTable({
  expenses,
  onEdit,
  onDelete,
  ordering,
  onSort,
  selectedIds,
  onToggleSelect,
  onToggleSelectAll,
}: ExpenseTableProps) {
  const selectAllRef = useRef<HTMLInputElement>(null);
  const selectedOnPage = expenses.filter((e) => selectedIds.has(e.id)).length;
  const allSelected = expenses.length > 0 && selectedOnPage === expenses.length;

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = selectedOnPage > 0 && !allSelected;
    }
  }, [selectedOnPage, allSelected]);

  if (expenses.length === 0) {
    return <p className="py-8 text-center text-sm text-slate-500">No expenses match your filters.</p>;
  }

  const activeField = ordering.replace(/^-/, "");
  const activeDirection: "asc" | "desc" = ordering.startsWith("-") ? "desc" : "asc";

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
      <table className="w-full min-w-[680px] text-left text-sm">
        <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th className="w-10 px-4 py-3">
              <input
                ref={selectAllRef}
                type="checkbox"
                checked={allSelected}
                onChange={(e) => onToggleSelectAll(e.target.checked)}
                aria-label="Select all expenses on this page"
                className="h-4 w-4 rounded border-slate-300"
              />
            </th>
            {SORTABLE_COLUMNS.map((col) => (
              <th key={col.field} className={`px-4 py-3 ${col.align === "right" ? "text-right" : ""}`}>
                <button
                  onClick={() => onSort(col.field)}
                  className={`inline-flex items-center gap-1 hover:text-slate-800 ${
                    col.align === "right" ? "flex-row-reverse" : ""
                  }`}
                >
                  {col.label}
                  <SortIcon direction={activeField === col.field ? activeDirection : null} />
                </button>
              </th>
            ))}
            <th className="px-4 py-3" />
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {expenses.map((expense) => (
            <tr key={expense.id} className={selectedIds.has(expense.id) ? "bg-brand-50" : undefined}>
              <td className="px-4 py-3">
                <input
                  type="checkbox"
                  checked={selectedIds.has(expense.id)}
                  onChange={() => onToggleSelect(expense.id)}
                  aria-label={`Select ${expense.description || expense.category_name}`}
                  className="h-4 w-4 rounded border-slate-300"
                />
              </td>
              <td className="px-4 py-3 text-slate-600">{formatDate(expense.date)}</td>
              <td className="px-4 py-3 text-slate-600">{expense.category_name}</td>
              <td className="px-4 py-3 text-slate-600">{expense.description || "—"}</td>
              <td className="px-4 py-3 text-right font-medium text-slate-900">
                {formatCurrency(expense.amount, expense.currency)}
              </td>
              <td className="px-4 py-3">
                <div className="flex justify-end gap-3">
                  <button onClick={() => onEdit(expense)} className="text-sm font-medium text-brand-600 hover:underline">
                    Edit
                  </button>
                  <button onClick={() => onDelete(expense)} className="text-sm font-medium text-red-600 hover:underline">
                    Delete
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
