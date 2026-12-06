import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Building2,
  Clock,
  FileText,
  FolderKanban,
  IndianRupee,
  Plus,
  Search,
  Send,
} from "lucide-react";
import { listCasesApi } from "../api/cases";
import { extractApiError } from "../api/client";
import { Navbar } from "../components/Navbar";
import type { CaseStatus, ComplaintCase } from "../types/resolveai";
import {
  formatINR,
  formatRelativeDate,
  STATUS_BADGE_STYLES,
  STATUS_LABELS,
} from "../utils/format";

type FilterStatus = "ALL" | CaseStatus;

export function DashboardPage() {
  const [cases, setCases] = useState<ComplaintCase[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<FilterStatus>("ALL");

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await listCasesApi();
        if (active) setCases(data);
      } catch (err) {
        if (active) setError(extractApiError(err, "Failed to load cases."));
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const metrics = useMemo(() => {
    const total = cases.length;
    const drafts = cases.filter((c) => c.status === "DRAFT").length;
    const readyOrSubmitted = cases.filter(
      (c) =>
        c.status === "READY_TO_FILE" || c.status === "SUBMITTED_EXTERNALLY"
    ).length;
    const totalDisputed = cases.reduce(
      (sum, c) => sum + (c.disputedAmount ?? 0),
      0
    );
    return { total, drafts, readyOrSubmitted, totalDisputed };
  }, [cases]);

  const filteredCases = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return cases.filter((c) => {
      if (statusFilter !== "ALL" && c.status !== statusFilter) return false;
      if (!query) return true;
      return (
        c.title.toLowerCase().includes(query) ||
        c.category.toLowerCase().includes(query) ||
        (c.merchantName ?? "").toLowerCase().includes(query)
      );
    });
  }, [cases, searchQuery, statusFilter]);

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar />

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="mb-8 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              Your Grievance Workspace
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Track consumer disputes, review grounded legal citations, and
              manage formal complaint drafts.
            </p>
          </div>
        </div>

        {/* Summary Metric Cards */}
        <section className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Total Cases
              </span>
              <FolderKanban className="h-5 w-5 text-indigo-600" />
            </div>
            <p className="mt-2 text-3xl font-bold text-slate-900">
              {metrics.total}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Drafts
              </span>
              <FileText className="h-5 w-5 text-slate-500" />
            </div>
            <p className="mt-2 text-3xl font-bold text-slate-900">
              {metrics.drafts}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Ready to File / Submitted
              </span>
              <Send className="h-5 w-5 text-amber-600" />
            </div>
            <p className="mt-2 text-3xl font-bold text-slate-900">
              {metrics.readyOrSubmitted}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Total Disputed Value (₹)
              </span>
              <IndianRupee className="h-5 w-5 text-emerald-600" />
            </div>
            <p className="mt-2 text-3xl font-bold text-slate-900">
              {formatINR(metrics.totalDisputed)}
            </p>
          </div>
        </section>

        {/* Filter Bar */}
        <section className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 sm:max-w-sm">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by title, category, or merchant..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            {(
              [
                "ALL",
                "DRAFT",
                "READY_TO_FILE",
                "SUBMITTED_EXTERNALLY",
                "RESOLVED",
              ] as FilterStatus[]
            ).map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                  statusFilter === status
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                }`}
              >
                {status === "ALL" ? "All Cases" : STATUS_LABELS[status]}
              </button>
            ))}
          </div>
        </section>

        {error && (
          <div className="mb-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {loading ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <div
                key={i}
                className="h-44 animate-pulse rounded-xl border border-slate-200 bg-white p-5"
              />
            ))}
          </div>
        ) : filteredCases.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
            <FileText className="mx-auto h-10 w-10 text-slate-400" />
            <h2 className="mt-3 text-lg font-semibold text-slate-900">
              {cases.length === 0
                ? "No grievances yet"
                : "No cases match your filter"}
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              {cases.length === 0
                ? "Start your first grievance analysis to get statutory rights citations and a tailored complaint draft."
                : "Try clearing the search term or selecting a different status filter."}
            </p>
            {cases.length === 0 && (
              <Link
                to="/cases/new"
                className="mt-5 inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                <Plus className="h-4 w-4" />
                <span>New Grievance</span>
              </Link>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {filteredCases.map((item) => (
              <Link
                key={item.id}
                to={`/cases/${item.id}`}
                className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-indigo-300 hover:shadow-md"
              >
                <div>
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <span className="inline-flex rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {item.category}
                    </span>
                    <span
                      className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                        STATUS_BADGE_STYLES[item.status] ??
                        STATUS_BADGE_STYLES.DRAFT
                      }`}
                    >
                      {STATUS_LABELS[item.status] ?? item.status}
                    </span>
                  </div>

                  <h3 className="line-clamp-2 text-base font-semibold text-slate-900 group-hover:text-indigo-700">
                    {item.title}
                  </h3>

                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                    <span className="inline-flex items-center gap-1">
                      <Building2 className="h-3.5 w-3.5 text-slate-400" />
                      {item.merchantName || "Merchant unspecified"}
                    </span>
                    <span className="inline-flex items-center gap-1 font-semibold text-slate-800">
                      {formatINR(item.disputedAmount)}
                    </span>
                  </div>
                </div>

                <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-500">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    {formatRelativeDate(item.createdAt)}
                  </span>
                  <span className="inline-flex items-center gap-1 font-semibold text-indigo-600">
                    Open Case
                    <ArrowRight className="h-3.5 w-3.5 transition group-hover:translate-x-0.5" />
                  </span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
