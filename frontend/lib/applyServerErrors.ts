import type { FieldValues, Path, UseFormSetError } from "react-hook-form";
import type { ApiFieldErrors } from "./types";

export function applyServerErrors<T extends FieldValues>(
  details: ApiFieldErrors | null | undefined,
  setError: UseFormSetError<T>
) {
  if (!details) return;
  for (const [field, messages] of Object.entries(details)) {
    if (Array.isArray(messages) && messages.length > 0) {
      setError(field as Path<T>, { message: String(messages[0]) });
    }
  }
}
