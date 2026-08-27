"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";

import { Button } from "@/components/Button";
import { ErrorBanner } from "@/components/ErrorBanner";
import { FormField } from "@/components/FormField";
import { api, ApiError } from "@/lib/api";
import { applyServerErrors } from "@/lib/applyServerErrors";
import { changePasswordSchema, type ChangePasswordInput } from "@/lib/schemas";

export default function ChangePasswordPage() {
  const router = useRouter();
  const [formError, setFormError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ChangePasswordInput>({ resolver: zodResolver(changePasswordSchema) });

  const onSubmit = async (values: ChangePasswordInput) => {
    setFormError(null);
    try {
      await api.post("/auth/change-password", {
        current_password: values.current_password,
        new_password: values.new_password,
      });
      setSuccess(true);
      setTimeout(() => {
        router.push("/login");
        router.refresh();
      }, 1500);
    } catch (err) {
      if (err instanceof ApiError) {
        applyServerErrors<ChangePasswordInput>(err.details, setError);
        setFormError(err.details ? null : err.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    }
  };

  return (
    <div className="mx-auto flex max-w-md flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Change password</h1>

      {success ? (
        <p className="rounded-md border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700">
          Password changed. All sessions were signed out — redirecting you to sign in again…
        </p>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <ErrorBanner message={formError} />
          <FormField
            label="Current password"
            id="current_password"
            type="password"
            error={errors.current_password?.message}
            {...register("current_password")}
          />
          <FormField
            label="New password"
            id="new_password"
            type="password"
            error={errors.new_password?.message}
            {...register("new_password")}
          />
          {!errors.new_password && (
            <p className="-mt-2 text-xs text-slate-500">8+ characters, with uppercase, lowercase, a number, and a symbol.</p>
          )}
          <FormField
            label="Confirm new password"
            id="confirm_password"
            type="password"
            error={errors.confirm_password?.message}
            {...register("confirm_password")}
          />
          <Button type="submit" disabled={isSubmitting} className="mt-2">
            {isSubmitting ? "Updating…" : "Update password"}
          </Button>
        </form>
      )}
    </div>
  );
}
