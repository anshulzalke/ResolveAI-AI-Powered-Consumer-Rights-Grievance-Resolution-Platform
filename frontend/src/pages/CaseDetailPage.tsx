import { useEffect, useState, type ChangeEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  Check,
  CheckSquare,
  Clock,
  Copy,
  Download,
  FileUp,
  History,
  Loader2,
  Save,
  Scale,
  ShieldAlert,
  Square,
  Trash2,
} from "lucide-react";
import {
  deleteCaseApi,
  getCaseDetailApi,
  updateCaseApi,
  uploadEvidenceApi,
} from "../api/cases";
import { extractApiError } from "../api/client";
import { Navbar } from "../components/Navbar";
import type { CaseDetail, CaseStatus, EscalationStep } from "../types/resolveai";
import {
  formatINR,
  formatRelativeDate,
  STATUS_BADGE_STYLES,
  STATUS_LABELS,
} from "../utils/format";

function normalizeStep(item: string | EscalationStep, idx: number): EscalationStep {
  if (typeof item === "string") {
    return {
      stepNumber: idx + 1,
      title: `Step ${idx + 1}`,
      description: item,
    };
  }
  return {
    stepNumber: item.stepNumber ?? idx + 1,
    title: item.title ?? `Step ${idx + 1}`,
    description: item.description ?? "",
  };
}

export function CaseDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [caseDetail, setCaseDetail] = useState<CaseDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [draftText, setDraftText] = useState("");
  const [savingDraft, setSavingDraft] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [copied, setCopied] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const [checkedItems, setCheckedItems] = useState<Record<number, boolean>>({});
  const [uploadingEvidence, setUploadingEvidence] = useState(false);
  const [regenerateOnUpload, setRegenerateOnUpload] = useState(true);

  useEffect(() => {
    if (!id) return;
    let active = true;
    (async () => {
      try {
        const data = await getCaseDetailApi(id);
        if (active) {
          setCaseDetail(data);
          setDraftText(data.generatedDraft ?? "");
        }
      } catch (err) {
        if (active) setError(extractApiError(err, "Failed to load case details."));
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [id]);

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 3000);
  };

  const handleSaveDraft = async () => {
    if (!caseDetail) return;
    setSavingDraft(true);
    setError(null);
    try {
      const updated = await updateCaseApi(caseDetail.id, {
        generatedDraft: draftText,
      });
      setCaseDetail(updated);
      showToast("Draft saved to case audit timeline.");
    } catch (err) {
      setError(extractApiError(err, "Failed to save draft."));
    } finally {
      setSavingDraft(false);
    }
  };

  const handleStatusChange = async (nextStatus: CaseStatus) => {
    if (!caseDetail) return;
    setUpdatingStatus(true);
    setError(null);
    try {
      const updated = await updateCaseApi(caseDetail.id, { status: nextStatus });
      setCaseDetail(updated);
      showToast(`Status updated to ${STATUS_LABELS[nextStatus]}.`);
    } catch (err) {
      setError(extractApiError(err, "Failed to update status."));
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleCopyLetter = async () => {
    if (!draftText) return;
    await navigator.clipboard.writeText(draftText);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  const handleDownloadTxt = () => {
    if (!caseDetail) return;
    const blob = new Blob([draftText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `resolveai-grievance-${caseDetail.id.slice(0, 8)}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleEvidenceFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !caseDetail) return;
    e.target.value = "";

    setUploadingEvidence(true);
    setError(null);
    try {
      const res = await uploadEvidenceApi(
        caseDetail.id,
        file,
        regenerateOnUpload
      );
      setCaseDetail(res.caseDetail);
      setDraftText(res.caseDetail.generatedDraft ?? "");
      showToast(
        regenerateOnUpload
          ? "Evidence extracted via Gemini Vision and draft refreshed."
          : "Evidence extracted via Gemini Vision."
      );
    } catch (err) {
      setError(extractApiError(err, "Failed to extract evidence."));
    } finally {
      setUploadingEvidence(false);
    }
  };

  const handleDelete = async () => {
    if (!caseDetail) return;
    if (!window.confirm("Delete this grievance case permanently?")) return;
    try {
      await deleteCaseApi(caseDetail.id);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(extractApiError(err, "Failed to delete case."));
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50">
        <Navbar />
        <div className="mx-auto max-w-7xl px-4 py-12 text-center text-slate-600">
          <Loader2 className="mx-auto h-7 w-7 animate-spin text-indigo-600" />
          <p className="mt-2 text-sm">Loading grievance analysis...</p>
        </div>
      </div>
    );
  }

  if (!caseDetail) {
    return (
      <div className="min-h-screen bg-slate-50">
        <Navbar />
        <div className="mx-auto max-w-3xl px-4 py-12">
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
            {error || "Case not found."}
          </div>
          <Link
            to="/dashboard"
            className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600"
          >
            <ArrowLeft className="h-4 w-4" />
            Return to Dashboard
          </Link>
        </div>
      </div>
    );
  }

  const analysis = caseDetail.structuredAnalysis ?? {};
  const extracted = analysis.extracted_entities;
  const escalationSteps = (analysis.escalation_steps ?? []).map(normalizeStep);
  const checklist = analysis.evidence_checklist ?? [];
  const citations = analysis.citations ?? [];

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar />

      {/* Persistent Legal Disclaimer Banner */}
      <div className="border-b border-amber-200 bg-amber-50">
        <div className="mx-auto flex max-w-7xl items-center gap-2.5 px-4 py-2.5 text-xs font-medium text-amber-900 sm:px-6 lg:px-8">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
          <span>
            Informational Guidance Only — Not Formal Legal Advice. ResolveAI
            prepares drafts for your review; you must submit them yourself on
            NCH (1915) or e-Jagriti.
          </span>
        </div>
      </div>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <Link
              to="/dashboard"
              className="mb-2 inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Dashboard
            </Link>
            <h1 className="text-2xl font-bold text-slate-900">
              {caseDetail.title}
            </h1>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <span
              className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                STATUS_BADGE_STYLES[caseDetail.status] ??
                STATUS_BADGE_STYLES.DRAFT
              }`}
            >
              {STATUS_LABELS[caseDetail.status] ?? caseDetail.status}
            </span>
            <button
              type="button"
              onClick={handleDelete}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete
            </button>
          </div>
        </div>

        {toast && (
          <div className="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm font-medium text-emerald-800">
            {toast}
          </div>
        )}

        {error && (
          <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Column: Rights, Escalation & Evidence */}
          <div className="space-y-6 lg:col-span-6">
            {/* Extracted Entities Card */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="mb-3 text-sm font-bold uppercase tracking-wide text-slate-500">
                Extracted Case Facts
              </h2>
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <span className="text-xs text-slate-500">Category</span>
                  <p className="font-semibold text-slate-900">
                    {caseDetail.category}
                  </p>
                </div>
                <div>
                  <span className="text-xs text-slate-500">Merchant</span>
                  <p className="font-semibold text-slate-900">
                    {caseDetail.merchantName ||
                      extracted?.merchant_name ||
                      "Unspecified"}
                  </p>
                </div>
                <div>
                  <span className="text-xs text-slate-500">
                    Disputed Amount
                  </span>
                  <p className="font-semibold text-slate-900">
                    {formatINR(
                      caseDetail.disputedAmount ?? extracted?.disputed_amount
                    )}
                  </p>
                </div>
                <div>
                  <span className="text-xs text-slate-500">
                    Timeline / Reference
                  </span>
                  <p className="font-semibold text-slate-900">
                    {caseDetail.incidentDate ||
                      extracted?.incident_date ||
                      extracted?.order_or_reference_id ||
                      "Not specified"}
                  </p>
                </div>
              </div>
            </section>

            {/* Consumer Rights Explanation */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex items-center gap-2">
                <Scale className="h-5 w-5 text-indigo-600" />
                <h2 className="text-base font-bold text-slate-900">
                  Your Consumer Rights Explanation
                </h2>
              </div>
              <p className="whitespace-pre-line text-sm leading-relaxed text-slate-700">
                {analysis.rights_explanation ||
                  "No rights explanation recorded yet."}
              </p>
            </section>

            {/* Escalation Roadmap */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex items-center gap-2">
                <ShieldAlert className="h-5 w-5 text-indigo-600" />
                <h2 className="text-base font-bold text-slate-900">
                  Escalation Roadmap
                </h2>
              </div>
              <div className="space-y-3">
                {escalationSteps.map((step) => (
                  <div
                    key={step.stepNumber}
                    className="flex gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5"
                  >
                    <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">
                      {step.stepNumber}
                    </div>
                    <div className="text-sm text-slate-700">
                      {step.description}
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Interactive Evidence Checklist */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h2 className="mb-3 text-base font-bold text-slate-900">
                Interactive Evidence Checklist
              </h2>
              <ul className="space-y-2">
                {checklist.map((item, idx) => {
                  const isChecked = Boolean(checkedItems[idx]);
                  return (
                    <li key={idx}>
                      <button
                        type="button"
                        onClick={() =>
                          setCheckedItems((prev) => ({
                            ...prev,
                            [idx]: !prev[idx],
                          }))
                        }
                        className="flex w-full items-start gap-2.5 rounded-lg p-2 text-left text-sm transition hover:bg-slate-50"
                      >
                        {isChecked ? (
                          <CheckSquare className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                        ) : (
                          <Square className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                        )}
                        <span
                          className={
                            isChecked
                              ? "text-slate-400 line-through"
                              : "text-slate-700"
                          }
                        >
                          {item}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>

            {/* Evidence Uploader & OCR Viewer */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h2 className="text-base font-bold text-slate-900">
                  Evidence Uploader &amp; Gemini OCR
                </h2>
              </div>

              <label className="mb-3 flex cursor-pointer items-center gap-2 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={regenerateOnUpload}
                  onChange={(e) => setRegenerateOnUpload(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                <span>
                  Regenerate complaint draft automatically using extracted Order
                  ID / UTR
                </span>
              </label>

              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-5 text-center transition hover:border-indigo-400 hover:bg-indigo-50/40">
                {uploadingEvidence ? (
                  <>
                    <Loader2 className="h-6 w-6 animate-spin text-indigo-600" />
                    <span className="mt-2 text-xs font-medium text-indigo-700">
                      Extracting invoice &amp; UTR entities with Gemini Vision...
                    </span>
                  </>
                ) : (
                  <>
                    <FileUp className="h-6 w-6 text-slate-500" />
                    <span className="mt-2 text-sm font-semibold text-slate-700">
                      Upload Invoice or Payment Screenshot
                    </span>
                    <span className="mt-0.5 text-xs text-slate-500">
                      Supports PDF, PNG, JPG (max 10 MB)
                    </span>
                  </>
                )}
                <input
                  type="file"
                  accept=".pdf,image/png,image/jpeg,image/webp"
                  disabled={uploadingEvidence}
                  onChange={handleEvidenceFile}
                  className="hidden"
                />
              </label>

              {caseDetail.evidence.length > 0 && (
                <div className="mt-4 space-y-3">
                  {caseDetail.evidence.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs"
                    >
                      <div className="flex items-center justify-between font-semibold text-slate-900">
                        <span>{ev.fileName}</span>
                        <span className="text-slate-500">
                          {formatRelativeDate(ev.uploadedAt)}
                        </span>
                      </div>
                      {ev.extractedEntities && (
                        <div className="mt-2 grid grid-cols-2 gap-2 text-slate-700">
                          <div>
                            <span className="text-slate-500">Order ID: </span>
                            <span className="font-mono font-medium">
                              {ev.extractedEntities.order_id || "—"}
                            </span>
                          </div>
                          <div>
                            <span className="text-slate-500">UTR / Txn: </span>
                            <span className="font-mono font-medium">
                              {ev.extractedEntities.utr_or_transaction_id ||
                                "—"}
                            </span>
                          </div>
                          <div>
                            <span className="text-slate-500">Amount: </span>
                            <span className="font-medium">
                              {formatINR(ev.extractedEntities.billed_amount)}
                            </span>
                          </div>
                          <div>
                            <span className="text-slate-500">Date: </span>
                            <span className="font-medium">
                              {ev.extractedEntities.transaction_date || "—"}
                            </span>
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Right Column: Formal Complaint Letter & Audit Timeline */}
          <div className="space-y-6 lg:col-span-6">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-base font-bold text-slate-900">
                  Formal Complaint Letter Draft
                </h2>

                <div className="flex items-center gap-2">
                  <label className="text-xs font-medium text-slate-600">
                    Status:
                  </label>
                  <select
                    value={caseDetail.status}
                    disabled={updatingStatus}
                    onChange={(e) =>
                      handleStatusChange(e.target.value as CaseStatus)
                    }
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-800 focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="DRAFT">DRAFT</option>
                    <option value="READY_TO_FILE">READY_TO_FILE</option>
                    <option value="SUBMITTED_EXTERNALLY">
                      SUBMITTED_EXTERNALLY
                    </option>
                    <option value="RESOLVED">RESOLVED</option>
                  </select>
                </div>
              </div>

              <textarea
                rows={16}
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-slate-50/50 p-3.5 font-mono text-xs leading-relaxed text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />

              <div className="mt-4 flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  disabled={savingDraft}
                  onClick={handleSaveDraft}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  <Save className="h-3.5 w-3.5" />
                  <span>{savingDraft ? "Saving..." : "Save Draft"}</span>
                </button>

                <button
                  type="button"
                  onClick={handleCopyLetter}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  {copied ? (
                    <Check className="h-3.5 w-3.5 text-emerald-600" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                  <span>{copied ? "Copied" : "Copy Letter"}</span>
                </button>

                <button
                  type="button"
                  onClick={handleDownloadTxt}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>Download .txt</span>
                </button>
              </div>
            </section>

            {/* Case Audit Timeline */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-4 flex items-center gap-2">
                <History className="h-5 w-5 text-indigo-600" />
                <h2 className="text-base font-bold text-slate-900">
                  Case Audit Timeline
                </h2>
              </div>

              {caseDetail.events.length === 0 ? (
                <p className="text-xs text-slate-500">No audit events recorded.</p>
              ) : (
                <ol className="relative space-y-4 border-l border-slate-200 pl-4">
                  {caseDetail.events.map((ev) => (
                    <li key={ev.id} className="relative">
                      <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-indigo-600 ring-4 ring-white" />
                      <div className="flex items-center justify-between gap-2">
                        <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-800">
                          {ev.eventType}
                        </span>
                        <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                          <Clock className="h-3 w-3" />
                          {formatRelativeDate(ev.createdAt)}
                        </span>
                      </div>
                      {ev.notes && (
                        <p className="mt-1 text-xs text-slate-600">
                          {ev.notes}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </section>
          </div>
        </div>

        {/* Bottom Section: Official Source Citations */}
        <section className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <div className="mb-4 flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-indigo-600" />
            <h2 className="text-base font-bold text-slate-900">
              Official Source Citations
            </h2>
          </div>

          {citations.length === 0 ? (
            <p className="text-sm text-slate-500">
              No retrieved legal citations stored for this case.
            </p>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {citations.map((cit, idx) => (
                <div
                  key={`${cit.source_title}-${cit.section_ref}-${idx}`}
                  className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-4"
                >
                  <div>
                    <span className="inline-flex rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
                      {cit.authority}
                    </span>
                    <h3 className="mt-2 text-sm font-semibold text-slate-900">
                      {cit.section_ref}
                    </h3>
                    <p className="mt-1 text-xs text-slate-600">
                      {cit.source_title}
                    </p>
                  </div>
                  <div className="mt-3 flex items-center justify-between border-t border-slate-200/80 pt-2 text-[11px] text-slate-500">
                    <span>Effective: {cit.effective_date}</span>
                    <span>RRF: {cit.rrf_score.toFixed(4)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
