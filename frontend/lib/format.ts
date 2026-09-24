import type { WorkflowStatus } from "@/lib/api";

const dateFormat = new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric" });
const dateTimeFormat = new Intl.DateTimeFormat("en-IN", {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDate(value: string): string {
  return dateFormat.format(new Date(value));
}

export function formatDateTime(value: string): string {
  return dateTimeFormat.format(new Date(value));
}

export const WORKFLOW_STATUS_LABEL: Record<WorkflowStatus, { label: string; tone: string }> = {
  RUNNING: { label: "Processing", tone: "bg-teal-50 text-teal-700" },
  AWAITING_HUMAN_REVIEW: { label: "Under review", tone: "bg-amber-50 text-amber-700" },
  MORE_INFORMATION_REQUESTED: { label: "More information needed", tone: "bg-amber-50 text-amber-700" },
  COMPLETED: { label: "Decision made", tone: "bg-emerald-50 text-emerald-700" },
  INGESTION_FAILED: { label: "Policy could not be verified", tone: "bg-red-50 text-red-700" },
  ERROR: { label: "Processing error", tone: "bg-red-50 text-red-700" },
};

const currencyFormat = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });

export function formatCurrency(value: number | null | undefined): string {
  return value === null || value === undefined ? "Not available" : currencyFormat.format(value);
}

/** "claimed_amount" -> "Claimed amount" */
export function humanize(value: string): string {
  const text = value.replaceAll("_", " ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}
