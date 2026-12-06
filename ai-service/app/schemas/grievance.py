from typing import Literal, Optional
from pydantic import BaseModel, Field


LanguageCode = Literal["en", "hi", "mr"]


class ExtractedEntities(BaseModel):
    """Structured grievance facts extracted from user complaint text."""

    category: str = Field(
        default="Consumer Dispute",
        description="Normalized consumer dispute category (e.g., E-Commerce, Digital Payments / UPI, Banking, Telecom, Consumer Goods).",
    )
    merchant_name: Optional[str] = Field(
        default=None,
        description="Name of the merchant, platform, bank, or service provider.",
    )
    disputed_amount: Optional[float] = Field(
        default=None,
        description="Disputed monetary amount in INR, if mentioned.",
    )
    incident_date: Optional[str] = Field(
        default=None,
        description="Date or timeframe of the incident in ISO YYYY-MM-DD or clear text if relative.",
    )
    order_or_reference_id: Optional[str] = Field(
        default=None,
        description="Order ID, ticket number, UTR, or transaction reference if mentioned.",
    )
    key_issues: list[str] = Field(
        default_factory=list,
        description="Concise list of core legal/factual issues (e.g., non-refund after cancellation).",
    )


class AnalyzeAndDraftRequest(BaseModel):
    """Request body for /internal/analyze-and-draft."""

    complaint_text: str = Field(..., min_length=5, max_length=12000)
    language: LanguageCode = "en"
    merchant_name: Optional[str] = None
    disputed_amount: Optional[float] = None
    evidence_context: Optional[str] = None


class Citation(BaseModel):
    """Retrieved legal knowledge base citation."""

    source_title: str
    authority: str
    section_ref: str
    effective_date: str
    rrf_score: float


class GroundedDraftOutput(BaseModel):
    """Structured output returned by Gemini for grounded grievance guidance and letter drafting."""

    rights_explanation: str = Field(
        description="Clear explanation of applicable consumer rights citing exact retrieved source_title, section_ref, and effective_date."
    )
    escalation_steps: list[str] = Field(
        default_factory=list,
        description="Ordered, actionable escalation steps referencing statutory SLAs and portals (Grievance Officer, NCH 1915, RBI CMS, e-Jagriti).",
    )
    evidence_checklist: list[str] = Field(
        default_factory=list,
        description="Practical documents and records the consumer should keep ready.",
    )
    complaint_draft: str = Field(
        description="Formal ready-to-send complaint/grievance letter in the requested language."
    )


class AnalyzeAndDraftResponse(BaseModel):
    """Response body for /internal/analyze-and-draft."""

    extracted_entities: ExtractedEntities
    rights_explanation: str
    escalation_steps: list[str]
    evidence_checklist: list[str]
    complaint_draft: str
    citations: list[Citation]
    disclaimer: str
    cache_hit: bool = False


class EvidenceEntities(BaseModel):
    """Structured entities extracted from an uploaded invoice or payment screenshot."""

    order_id: Optional[str] = None
    utr_or_transaction_id: Optional[str] = None
    merchant_name: Optional[str] = None
    billed_amount: Optional[float] = None
    transaction_date: Optional[str] = None


class EvidenceExtractionModel(EvidenceEntities):
    """Gemini structured output schema for multimodal evidence OCR."""

    raw_extracted_text: str = Field(
        default="",
        description="Clean verbatim text extracted from the document or payment screenshot.",
    )


class EvidenceExtractResponse(BaseModel):
    """Response body for /internal/extract-evidence."""

    file_name: str
    extracted_text: str
    extracted_entities: EvidenceEntities


class IngestKBResponse(BaseModel):
    """Response body for /internal/ingest-kb."""

    documents_processed: int
    chunks_upserted: int


class HealthResponse(BaseModel):
    """Response body for /health."""

    status: str
    postgres: str
    redis: str
