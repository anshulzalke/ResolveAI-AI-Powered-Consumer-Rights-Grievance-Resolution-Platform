import type { CaseStatus, LanguageCode } from "../types/resolveai";

export function formatINR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "—";
  }
  const hasFraction = Math.round(amount * 100) % 100 !== 0;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: hasFraction ? 2 : 0,
  }).format(amount);
}

export function formatRelativeDate(isoDate: string): string {
  const timestamp = new Date(isoDate).getTime();
  if (Number.isNaN(timestamp)) return isoDate;

  const diffSeconds = Math.floor((Date.now() - timestamp) / 1000);
  if (diffSeconds < 60) return "Just now";
  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) return `${diffMinutes}m ago`;
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 30) return `${diffDays}d ago`;
  return new Date(isoDate).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export const LANGUAGE_LABELS: Record<LanguageCode, string> = {
  en: "English (en)",
  hi: "हिन्दी (hi)",
  mr: "मराठी (mr)",
};

export const STATUS_LABELS: Record<CaseStatus, string> = {
  DRAFT: "Draft",
  READY_TO_FILE: "Ready to File",
  SUBMITTED_EXTERNALLY: "Submitted Externally",
  RESOLVED: "Resolved",
};

export const STATUS_BADGE_STYLES: Record<CaseStatus, string> = {
  DRAFT: "bg-slate-100 text-slate-700 border-slate-200",
  READY_TO_FILE: "bg-indigo-50 text-indigo-700 border-indigo-200",
  SUBMITTED_EXTERNALLY: "bg-amber-50 text-amber-800 border-amber-200",
  RESOLVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
};
