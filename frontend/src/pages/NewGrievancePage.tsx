import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Loader2,
  Sparkles,
} from "lucide-react";
import { analyzeAndCreateCaseApi } from "../api/cases";
import { extractApiError } from "../api/client";
import { Navbar } from "../components/Navbar";
import { useAuth } from "../context/AuthContext";
import type { LanguageCode } from "../types/resolveai";

interface SampleScenario {
  label: string;
  complaintText: string;
  merchantName: string;
  disputedAmount: string;
}

const SAMPLE_SCENARIOS: SampleScenario[] = [
  {
    label:
      "E-Commerce Refund Delayed: ₹4,999 cancelled order not refunded after 15 days",
    complaintText:
      "My online shopping order was cancelled by the platform, but I haven't received my ₹4,999 refund even after 15 days despite multiple support tickets.",
    merchantName: "Online Marketplace",
    disputedAmount: "4999",
  },
  {
    label:
      "Failed UPI Debit: ₹2,500 debited via UPI, merchant says unpaid, not reversed in 7 days",
    complaintText:
      "₹2,500 was debited from my bank account via UPI while paying a merchant, but the merchant says payment was not received and the amount has still not been reversed after 7 days.",
    merchantName: "UPI / Bank",
    disputedAmount: "2500",
  },
  {
    label:
      "Defective Product: Laptop delivered with cracked screen, seller refusing replacement",
    complaintText:
      "I ordered a laptop online and it was delivered with a cracked screen. I reported it with unboxing photos within 24 hours, yet the seller and platform are refusing replacement or refund.",
    merchantName: "Electronics Seller",
    disputedAmount: "54999",
  },
];

const PROGRESS_STAGES = [
  "Extracting complaint entities & timeline...",
  "Running Hybrid Search (pgvector + BM25) on official consumer laws...",
  "Generating grounded rights & formal complaint draft...",
];

export function NewGrievancePage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [complaintText, setComplaintText] = useState("");
  const [merchantName, setMerchantName] = useState("");
  const [disputedAmount, setDisputedAmount] = useState("");
  const [incidentDate, setIncidentDate] = useState("");
  const [language, setLanguage] = useState<LanguageCode>(
    user?.preferredLanguage ?? "en"
  );
  const [loading, setLoading] = useState(false);
  const [activeStage, setActiveStage] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!loading) {
      setActiveStage(0);
      return;
    }
    const timer1 = window.setTimeout(() => setActiveStage(1), 1600);
    const timer2 = window.setTimeout(() => setActiveStage(2), 3400);
    return () => {
      window.clearTimeout(timer1);
      window.clearTimeout(timer2);
    };
  }, [loading]);

  const applyScenario = (scenario: SampleScenario) => {
    setComplaintText(scenario.complaintText);
    setMerchantName(scenario.merchantName);
    setDisputedAmount(scenario.disputedAmount);
    setError(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const parsedAmount = disputedAmount.trim()
        ? Number(disputedAmount)
        : undefined;

      const created = await analyzeAndCreateCaseApi({
        complaintText: complaintText.trim(),
        language,
        merchantName: merchantName.trim() || undefined,
        disputedAmount:
          parsedAmount !== undefined && !Number.isNaN(parsedAmount)
            ? parsedAmount
            : undefined,
        incidentDate: incidentDate || undefined,
      });

      navigate(`/cases/${created.id}`, { replace: true });
    } catch (err) {
      setError(extractApiError(err, "Failed to analyze grievance."));
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar />

      <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8">
        <Link
          to="/dashboard"
          className="mb-6 inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>Back to Dashboard</span>
        </Link>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-8">
          <div className="mb-6">
            <h1 className="text-2xl font-bold text-slate-900">
              Analyze a New Consumer Grievance
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Describe what happened in plain words. ResolveAI retrieves relevant
              Indian consumer protection rules and drafts a structured grievance
              letter for your review.
            </p>
          </div>

          {/* Sample Scenario Chips */}
          <div className="mb-6">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              One-Tap Sample Scenarios
            </p>
            <div className="flex flex-wrap gap-2">
              {SAMPLE_SCENARIOS.map((scenario) => (
                <button
                  key={scenario.label}
                  type="button"
                  disabled={loading}
                  onClick={() => applyScenario(scenario)}
                  className="rounded-xl border border-indigo-200 bg-indigo-50/70 px-3 py-2 text-left text-xs font-medium text-indigo-800 transition hover:bg-indigo-100 disabled:opacity-50"
                >
                  {scenario.label}
                </button>
              ))}
            </div>
          </div>

          {error && (
            <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          {loading ? (
            <div className="rounded-2xl border border-indigo-100 bg-indigo-50/50 p-6 sm:p-8">
              <div className="mb-4 flex items-center gap-2.5 text-indigo-800">
                <Loader2 className="h-5 w-5 animate-spin" />
                <h2 className="text-base font-semibold">
                  Analyzing your grievance with Hybrid RAG...
                </h2>
              </div>

              <div className="space-y-3">
                {PROGRESS_STAGES.map((stage, idx) => {
                  const isDone = idx < activeStage;
                  const isCurrent = idx === activeStage;
                  return (
                    <div
                      key={stage}
                      className={`flex items-center gap-3 rounded-xl border px-4 py-3 text-sm transition ${
                        isCurrent
                          ? "border-indigo-300 bg-white font-semibold text-indigo-900 shadow-xs"
                          : isDone
                          ? "border-emerald-200 bg-emerald-50/70 text-emerald-800"
                          : "border-slate-200 bg-white/60 text-slate-500"
                      }`}
                    >
                      {isDone ? (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                      ) : isCurrent ? (
                        <Loader2 className="h-4 w-4 shrink-0 animate-spin text-indigo-600" />
                      ) : (
                        <span className="h-4 w-4 shrink-0 rounded-full border border-slate-300" />
                      )}
                      <span>{stage}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-5">
              <div>
                <label className="mb-1.5 block text-sm font-medium text-slate-700">
                  Complaint Description *
                </label>
                <textarea
                  required
                  minLength={10}
                  rows={5}
                  value={complaintText}
                  onChange={(e) => setComplaintText(e.target.value)}
                  placeholder="Describe the issue, timeline, order/UTR details, and merchant response..."
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                />
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-sm font-medium text-slate-700">
                    Merchant / Company Name (Optional)
                  </label>
                  <input
                    type="text"
                    value={merchantName}
                    onChange={(e) => setMerchantName(e.target.value)}
                    placeholder="e.g., Flipkart, Paytm, HDFC Bank"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-sm font-medium text-slate-700">
                    Disputed Amount in ₹ (Optional)
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={disputedAmount}
                    onChange={(e) => setDisputedAmount(e.target.value)}
                    placeholder="4999"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-sm font-medium text-slate-700">
                    Incident Date (Optional)
                  </label>
                  <input
                    type="date"
                    value={incidentDate}
                    onChange={(e) => setIncidentDate(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-sm font-medium text-slate-700">
                    Output Language
                  </label>
                  <select
                    value={language}
                    onChange={(e) =>
                      setLanguage(e.target.value as LanguageCode)
                    }
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                  >
                    <option value="en">English (en)</option>
                    <option value="hi">हिन्दी (hi)</option>
                    <option value="mr">मराठी (mr)</option>
                  </select>
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <button
                  type="submit"
                  className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700"
                >
                  <Sparkles className="h-4 w-4" />
                  <span>Analyze Rights &amp; Generate Draft</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </main>
    </div>
  );
}
