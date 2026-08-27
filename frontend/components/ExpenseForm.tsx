"use client";

import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";

import { Button } from "@/components/Button";
import { ErrorBanner } from "@/components/ErrorBanner";
import { FormField } from "@/components/FormField";
import { ApiError } from "@/lib/api";
import { applyServerErrors } from "@/lib/applyServerErrors";
import { expenseSchema, type ExpenseInput } from "@/lib/schemas";
import type { Category, Expense } from "@/lib/types";

interface ExpenseFormProps {
  categories: Category[];
  initial?: Expense;
  onSubmit: (values: ExpenseInput) => Promise<void>;
  onCancel: () => void;
}

export function ExpenseForm({ categories, initial, onSubmit, onCancel }: ExpenseFormProps) {
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ExpenseInput>({
    resolver: zodResolver(expenseSchema),
    defaultValues: initial
      ? {
          amount: Number(initial.amount),
          date: initial.date,
          description: initial.description,
          category: initial.category,
        }
      : { date: new Date().toISOString().slice(0, 10) },
  });

  const submit = async (values: ExpenseInput) => {
    setFormError(null);
    try {
      await onSubmit(values);
    } catch (err) {
      if (err instanceof ApiError) {
        applyServerErrors<ExpenseInput>(err.details, setError);
        setFormError(err.details ? null : err.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    }
  };

  return (
    <form onSubmit={handleSubmit(submit)} className="flex flex-col gap-4">
      <ErrorBanner message={formError} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <FormField label="Amount" id="amount" type="number" step="0.01" error={errors.amount?.message} {...register("amount")} />
        <FormField label="Date" id="date" type="date" error={errors.date?.message} {...register("date")} />
        <FormField label="Category" id="category" error={errors.category?.message}>
          <select
            id="category"
            className="rounded-md border border-slate-300 px-3 py-2 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
            {...register("category")}
          >
            <option value="">Select a category</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.name}
              </option>
            ))}
          </select>
        </FormField>
        <FormField label="Description (optional)" id="description" error={errors.description?.message} {...register("description")} />
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Saving…" : "Save expense"}
        </Button>
      </div>
    </form>
  );
}
