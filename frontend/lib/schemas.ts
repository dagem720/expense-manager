import { z } from "zod";

const STRONG_PASSWORD_MESSAGE =
  "Password must be 8+ characters and include an uppercase letter, a lowercase letter, a number, and a symbol.";

const strongPassword = z
  .string()
  .min(8, STRONG_PASSWORD_MESSAGE)
  .refine((value) => /[A-Z]/.test(value), STRONG_PASSWORD_MESSAGE)
  .refine((value) => /[a-z]/.test(value), STRONG_PASSWORD_MESSAGE)
  .refine((value) => /\d/.test(value), STRONG_PASSWORD_MESSAGE)
  .refine((value) => /[^\w\s]/.test(value), STRONG_PASSWORD_MESSAGE);

export const registerSchema = z.object({
  email: z.string().min(1, "Email is required").email("Enter a valid email address"),
  password: strongPassword,
  first_name: z.string().optional(),
  last_name: z.string().optional(),
});
export type RegisterInput = z.infer<typeof registerSchema>;

export const loginSchema = z.object({
  email: z.string().min(1, "Email is required").email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});
export type LoginInput = z.infer<typeof loginSchema>;

export const otpSchema = z.object({
  email: z.string().min(1, "Email is required").email("Enter a valid email address"),
  code: z.string().length(6, "Enter the 6-digit code"),
});
export type OtpInput = z.infer<typeof otpSchema>;

export const forgotPasswordSchema = z.object({
  email: z.string().min(1, "Email is required").email("Enter a valid email address"),
});
export type ForgotPasswordInput = z.infer<typeof forgotPasswordSchema>;

// Reset-password is two steps: confirm the emailed code first (otpSchema
// covers that step), then set a new password once the code's confirmed.
export const setNewPasswordSchema = z
  .object({
    new_password: strongPassword,
    confirm_password: z.string().min(1, "Please confirm your new password"),
  })
  .refine((data) => data.new_password === data.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });
export type SetNewPasswordInput = z.infer<typeof setNewPasswordSchema>;

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, "Current password is required"),
    new_password: strongPassword,
    confirm_password: z.string().min(1, "Please confirm your new password"),
  })
  .refine((data) => data.new_password === data.confirm_password, {
    message: "Passwords do not match",
    path: ["confirm_password"],
  });
export type ChangePasswordInput = z.infer<typeof changePasswordSchema>;

const todayPlusOneDay = () => {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return d;
};

export const expenseSchema = z.object({
  amount: z.coerce.number({ invalid_type_error: "Amount is required" }).positive("Amount must be greater than zero"),
  currency: z.string().length(3, "Select a currency"),
  date: z
    .string()
    .min(1, "Date is required")
    .refine((value) => new Date(value) <= todayPlusOneDay(), "Date cannot be in the future"),
  description: z.string().max(255, "Description is too long").optional().default(""),
  category: z.coerce.number({ invalid_type_error: "Category is required" }).int().positive("Select a category"),
});
export type ExpenseInput = z.infer<typeof expenseSchema>;
