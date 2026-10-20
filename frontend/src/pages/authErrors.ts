import { ApiError } from "../lib/api";

function formatUnlock(details: unknown): string {
  const until = (details as { locked_until?: string } | null)?.locked_until;
  if (!until) return "a few minutes";
  const d = new Date(until);
  return Number.isNaN(d.getTime()) ? "a few minutes" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function authErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.code) {
      case "invalid_credentials":
        return "Email or password is incorrect.";
      case "account_locked":
        return `Too many attempts. Try again after ${formatUnlock(err.details)}.`;
      case "rate_limited":
        return "Too many attempts. Please wait a minute.";
      case "email_taken":
        return "An account with this email already exists.";
    }
  }
  return "Something went wrong. Please try again.";
}
