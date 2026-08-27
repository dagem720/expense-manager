"use client";

import { formatCurrency, formatDate } from "@/lib/format";
import type { Expense } from "@/lib/types";

interface ExpenseTableProps {
  expenses: Expense[];
  onEdit: (expense: Expense) => void;
  onDelete: (expense: Expense) => void;
}

export function ExpenseTable({ expenses, onEdit, onDelete }: ExpenseTableProps) {
  if (expenses.length === 0) {
    return <p className="py-8 text-center text-sm text-slate-500">No expenses match your filters.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-4 py-3">Date</th>
            <th className="px-4 py-3">Category</th>
            <th className="px-4 py-3">Description</th>
            <th className="px-4 py-3 text-right">Amount</th>
            <th className="px-4 py-3" />
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {expenses.map((expense) => (
            <tr key={expense.id}>
              <td className="px-4 py-3 text-slate-600">{formatDate(expense.date)}</td>
              <td className="px-4 py-3 text-slate-600">{expense.category_name}</td>
              <td className="px-4 py-3 text-slate-600">{expense.description || "—"}</td>
              <td className="px-4 py-3 text-right font-medium text-slate-900">{formatCurrency(expense.amount)}</td>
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
