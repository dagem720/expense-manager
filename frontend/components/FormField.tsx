import { forwardRef } from "react";
import type { InputHTMLAttributes, ReactNode } from "react";
import clsx from "clsx";

interface FormFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
  children?: ReactNode;
}

export const FormField = forwardRef<HTMLInputElement, FormFieldProps>(function FormField(
  { label, error, id, children, className, ...inputProps },
  ref
) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium text-slate-700">
        {label}
      </label>
      {children ?? (
        <input
          id={id}
          ref={ref}
          className={clsx(
            "rounded-md border px-3 py-2 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-brand-500",
            error ? "border-red-400" : "border-slate-300",
            className
          )}
          {...inputProps}
        />
      )}
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
});
