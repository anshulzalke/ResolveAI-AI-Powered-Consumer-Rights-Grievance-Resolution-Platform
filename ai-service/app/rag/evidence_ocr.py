from pathlib import Path
from typing import Optional

from google import genai
from google.genai import types

from app.rag.gemini_utils import generate_content_with_fallback
from app.schemas.grievance import (
    EvidenceEntities,
    EvidenceExtractionModel,
    EvidenceExtractResponse,
)


_SUPPORTED_MIME_TYPES = {
    "application/pdf": "application/pdf",
    "image/png": "image/png",
    "image/jpeg": "image/jpeg",
    "image/jpg": "image/jpeg",
    "image/webp": "image/webp",
}

_EXT_TO_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def resolve_mime_type(filename: str, content_type: Optional[str]) -> str:
    """Resolve and validate supported PDF or image MIME types for evidence OCR."""
    if content_type:
        normalized = content_type.split(";")[0].strip().lower()
        if normalized in _SUPPORTED_MIME_TYPES:
            return _SUPPORTED_MIME_TYPES[normalized]

    ext = Path(filename or "").suffix.lower()
    if ext in _EXT_TO_MIME:
        return _EXT_TO_MIME[ext]

    raise ValueError(
        f"Unsupported file type '{content_type or ext}'. Supported formats: PDF, PNG, JPEG, WEBP."
    )


async def extract_evidence_from_bytes(
    genai_client: genai.Client,
    file_bytes: bytes,
    filename: str,
    content_type: Optional[str],
    model: str,
) -> EvidenceExtractResponse:
    """Extract structured invoice/payment entities and verbatim text using Gemini multimodal."""
    mime_type = resolve_mime_type(filename, content_type)

    prompt = (
        "Inspect this Indian consumer invoice, receipt, or digital payment screenshot. "
        "Extract the following fields accurately if visible (return null if absent): "
        "order_id, utr_or_transaction_id (UTR / RRN / UPI Ref / Transaction ID), "
        "merchant_name, billed_amount (numeric value in INR), transaction_date (ISO YYYY-MM-DD if possible), "
        "and raw_extracted_text containing the key verbatim text from the document."
    )

    response = await generate_content_with_fallback(
        genai_client=genai_client,
        primary_model=model,
        contents=[
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=EvidenceExtractionModel,
        ),
    )

    parsed = EvidenceExtractionModel.model_validate_json(response.text)
    entities = EvidenceEntities(
        order_id=parsed.order_id,
        utr_or_transaction_id=parsed.utr_or_transaction_id,
        merchant_name=parsed.merchant_name,
        billed_amount=parsed.billed_amount,
        transaction_date=parsed.transaction_date,
    )

    return EvidenceExtractResponse(
        file_name=filename,
        extracted_text=parsed.raw_extracted_text,
        extracted_entities=entities,
    )
