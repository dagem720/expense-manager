"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";

import { Button } from "@/components/Button";
import { ErrorBanner } from "@/components/ErrorBanner";
import { FormField } from "@/components/FormField";
import { api, ApiError } from "@/lib/api";
import { applyServerErrors } from "@/lib/applyServerErrors";
import { otpSchema, setNewPasswordSchema, type OtpInput, type SetNewPasswordInput } from "@/lib/schemas";

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetPasswordFlow />
    </Suspense>
  );
}

function ResetPasswordFlow() {
  const searchParams = useSearchParams();
  const [confirmed, setConfirmed] = useState<{ email: string; code: string } | null>(null);

  if (confirmed) {
    return <SetNewPasswordForm email={confirmed.email} code={confirmed.code} onCodeInvalid={() => setConfirmed(null)} />;
  }
  return <ConfirmCodeForm initialEmail={searchParams.get("email") || ""} onConfirmed={setConfirmed} />;
}

function ConfirmCodeForm({
  initialEmail,
  onConfirmed,
}: {
  initialEmail: string;
  onConfirmed: (value: { email: string; code: string }) => void;
}) {
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<OtpInput>({ resolver: zodResolver(otpSchema), defaultValues: { email: initialEmail } });

  const onSubmit = async (values: OtpInput) => {
    setFormError(null);
    try {
      await api.post("/auth/verify-reset-code", values);
      onConfirmed(values);
    } catch (err) {
      if (err instanceof ApiError) {
        applyServerErrors<OtpInput>(err.details, setError);
        setFormError(err.details ? null : err.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    }
  };

  if (!initialEmail) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-xl font-semibold text-slate-900">Reset password</h1>
        <p className="text-sm text-slate-500">
          We couldn&rsquo;t tell which account this is for. Start over from{" "}
          <Link href="/forgot-password" className="font-medium text-brand-600 hover:underline">
            Forgot password
          </Link>
          .
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Reset password</h1>
        <p className="text-sm text-slate-500">
          We sent a code to <span className="font-medium text-slate-700">{initialEmail}</span> to reset your
          password.
        </p>
      </div>
      <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4">
        <ErrorBanner message={formError} />
        <input type="hidden" {...register("email")} />
        <FormField
          label="Reset code"
          id="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
          error={errors.code?.message}
          {...register("code")}
        />
        <Button type="submit" disabled={isSubmitting} className="mt-2">
          {isSubmitting ? "Confirming…" : "Confirm code"}
        </Button>
      </form>
    </div>
  );
}

function SetNewPasswordForm({ email, code, onCodeInvalid }: { email: string; code: string; onCodeInvalid: () => void }) {
  const router = useRouter();
  const [formError, setFormError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<SetNewPasswordInput>({ resolver: zodResolver(setNewPasswordSchema) });

  const onSubmit = async (values: SetNewPasswordInput) => {
    setFormError(null);
    try {
      await api.post("/auth/reset-password", { email, code, new_password: values.new_password });
      setSuccess(true);
      setTimeout(() => router.push("/login"), 1500);
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "validation_error" && err.details && "code" in err.details) {
          // the code expired or was otherwise invalidated between the
          // confirm step and now — send them back to re-confirm it
          onCodeInvalid();
          return;
        }
        applyServerErrors<SetNewPasswordInput>(err.details, setError);
        setFormError(err.details ? null : err.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    }
  };

  if (success) {
    return (
      <p className="rounded-md border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700">
        Password reset. Redirecting you to sign in…
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Set a new password</h1>
        <p className="text-sm text-slate-500">
          Code confirmed for <span className="font-medium text-slate-700">{email}</span>.
        </p>
      </div>
      <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4">
        <ErrorBanner message={formError} />
        <FormField
          label="New password"
          id="new_password"
          type="password"
          autoComplete="new-password"
          error={errors.new_password?.message}
          {...register("new_password")}
        />
        <FormField
          label="Confirm new password"
          id="confirm_password"
          type="password"
          autoComplete="new-password"
          error={errors.confirm_password?.message}
          {...register("confirm_password")}
        />
        <Button type="submit" disabled={isSubmitting} className="mt-2">
          {isSubmitting ? "Resetting…" : "Reset password"}
        </Button>
      </form>
    </div>
  );
}
