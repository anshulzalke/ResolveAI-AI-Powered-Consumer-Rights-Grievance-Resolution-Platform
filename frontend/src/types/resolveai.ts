export type LanguageCode = "en" | "hi" | "mr";

export type CaseStatus =
  | "DRAFT"
  | "READY_TO_FILE"
  | "SUBMITTED_EXTERNALLY"
  | "RESOLVED";

export interface User {
  id: string;
  fullName: string;
  email: string;
  preferredLanguage: LanguageCode;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface ExtractedEntities {
  category: string;
  merchant_name?: string | null;
  disputed_amount?: number | null;
  incident_date?: string | null;
  order_or_reference_id?: string | null;
  key_issues: string[];
}

export interface Citation {
  source_title: string;
  authority: string;
  section_ref: string;
  effective_date: string;
  rrf_score: number;
}

export interface EscalationStep {
  stepNumber: number;
  title: string;
  description: string;
}

export interface StructuredAnalysis {
  extracted_entities?: ExtractedEntities | null;
  rights_explanation?: string;
  escalation_steps?: Array<string | EscalationStep>;
  evidence_checklist?: string[];
  citations?: Citation[];
  disclaimer?: string;
  cache_hit?: boolean;
}

export interface EvidenceEntities {
  order_id?: string | null;
  utr_or_transaction_id?: string | null;
  merchant_name?: string | null;
  billed_amount?: number | null;
  transaction_date?: string | null;
}

export interface CaseEvidence {
  id: string;
  fileName: string;
  fileType: string;
  extractedText: string | null;
  extractedEntities: EvidenceEntities | null;
  uploadedAt: string;
}

export interface CaseEvent {
  id: string;
  eventType: string;
  notes: string | null;
  createdAt: string;
}

export interface ComplaintCase {
  id: string;
  title: string;
  category: string;
  merchantName: string | null;
  disputedAmount: number | null;
  incidentDate: string | null;
  status: CaseStatus;
  createdAt: string;
  updatedAt: string;
}

export interface CaseDetail extends ComplaintCase {
  rawDescription: string;
  structuredAnalysis: StructuredAnalysis | null;
  generatedDraft: string | null;
  evidence: CaseEvidence[];
  events: CaseEvent[];
}

export interface CreateCasePayload {
  title?: string;
  complaintText: string;
  language?: LanguageCode;
  merchantName?: string;
  disputedAmount?: number;
  incidentDate?: string;
  evidenceContext?: string;
}

export interface UpdateCasePayload {
  generatedDraft?: string;
  status?: CaseStatus;
}

export interface EvidenceUploadResponse {
  evidence: CaseEvidence;
  caseDetail: CaseDetail;
}

export interface ProblemDetail {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  errors?: Record<string, string>;
}
