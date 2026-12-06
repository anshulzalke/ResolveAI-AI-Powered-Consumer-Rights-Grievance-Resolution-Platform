import hashlib
import json
import logging
import re
from typing import Any

from google import genai
from google.genai import types
from psycopg_pool import AsyncConnectionPool
from redis.asyncio import Redis

from app.config import Settings
from app.rag.gemini_utils import generate_content_with_fallback
from app.rag.hybrid_retriever import retrieve_hybrid_chunks
from app.schemas.grievance import (
    AnalyzeAndDraftRequest,
    AnalyzeAndDraftResponse,
    Citation,
    ExtractedEntities,
    GroundedDraftOutput,
)

logger = logging.getLogger("resolveai.pipeline")


_LANGUAGE_LABELS = {
    "en": "English",
    "hi": "Hindi (Devanagari script)",
    "mr": "Marathi (Devanagari script)",
}

_DISCLAIMERS = {
    "en": (
        "Disclaimer: This output provides general informational guidance under Indian consumer protection "
        "laws and does not constitute formal legal advice or create an advocate-client relationship. "
        "ResolveAI has NOT officially filed this complaint with any company, NCH, RBI Ombudsman, or "
        "Consumer Commission; you must review and submit the draft yourself via official channels."
    ),
    "hi": (
        "अस्वीकरण: यह जानकारी भारतीय उपभोक्ता संरक्षण कानूनों के तहत सामान्य सूचनात्मक मार्गदर्शन है और इसे "
        "औपचारिक कानूनी सलाह नहीं माना जाना चाहिए। ResolveAI ने आपकी ओर से किसी भी कंपनी, NCH, RBI लोकपाल, "
        "या उपभोक्ता आयोग में कोई शिकायत आधिकारिक रूप से दर्ज नहीं की है; कृपया ड्राफ्ट की समीक्षा कर स्वयं आधिकारिक पोर्टल पर जमा करें।"
    ),
    "mr": (
        "अस्वीकरण: ही माहिती भारतीय ग्राहक संरक्षण कायद्यांनुसार केवळ सामान्य माहितीपूर्ण मार्गदर्शन आहे आणि ती "
        "औपचारिक कायदेशीर सल्ला नाही. ResolveAI ने तुमच्या वतीने कोणत्याही कंपनीकडे, NCH, RBI लोकपाल किंवा ग्राहक "
        "आयोगाकडे अधिकृत तक्रार दाखल केलेली नाही; कृपया मसुदा तपासून स्वतः अधिकृत माध्यमातून सादर करावा."
    ),
}

_SYSTEM_PROMPT = """You are ResolveAI, an Indian Consumer Rights & Grievance Resolution Assistant.
Follow these mandatory guardrails strictly:
1. INFORMATIONAL GUIDANCE ONLY: Explicitly distinguish general informational guidance from formal legal advice. Do not act as a licensed advocate.
2. STRICT CITATION GROUNDING: Base statutory rights, timelines, penalties, and escalation tiers ONLY on the provided Retrieved Legal Context. You MUST cite exact `source_title`, `section_ref`, and `effective_date` from the retrieved chunks inside `rights_explanation` and where relevant in `escalation_steps`.
3. NO FALSE FILING CLAIMS: NEVER claim, state, or imply that a complaint has already been officially filed, registered, or submitted to NCH, e-Jagriti, RBI CMS, CCPA, or the merchant. State clearly that the generated draft is ready for the consumer to review and submit.
4. LANGUAGE COMPLIANCE: Write `rights_explanation`, `escalation_steps`, `evidence_checklist`, and `complaint_draft` in the requested target language while keeping statutory identifiers (e.g., Section 2(47), Rule 4(5), NCH 1915, e-jagriti.gov.in, cms.rbi.org.in) accurate.
5. FORMAL DRAFTING: The `complaint_draft` must be a complete, professional grievance letter addressed to the merchant's Grievance Officer (or bank/nodal officer where applicable) with placeholders only for missing personal details such as [Your Name], [Order/UTR ID], and [Phone/Email]."""


def build_cache_key(request: AnalyzeAndDraftRequest) -> str:
    """Compute deterministic SHA-256 cache key from normalized complaint text and language."""
    normalized_text = re.sub(r"\s+", " ", request.complaint_text.strip().lower())
    payload = {
        "complaint_text": normalized_text,
        "language": request.language,
        "merchant_name": request.merchant_name.strip().lower() if request.merchant_name else None,
        "disputed_amount": request.disputed_amount,
        "evidence_context": re.sub(r"\s+", " ", request.evidence_context.strip().lower())
        if request.evidence_context
        else None,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return f"resolveai:analyze:{digest}"


async def extract_entities(
    genai_client: genai.Client,
    request: AnalyzeAndDraftRequest,
    model: str,
) -> ExtractedEntities:
    """Extract structured complaint facts using Gemini structured outputs."""
    prompt = (
        "Extract structured consumer grievance entities from the complaint below.\n"
        f"Complaint text: {request.complaint_text}\n"
    )
    if request.merchant_name:
        prompt += f"User-supplied merchant name: {request.merchant_name}\n"
    if request.disputed_amount is not None:
        prompt += f"User-supplied disputed amount (INR): {request.disputed_amount}\n"
    if request.evidence_context:
        prompt += f"Extracted evidence context: {request.evidence_context}\n"

    response = await generate_content_with_fallback(
        genai_client=genai_client,
        primary_model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=ExtractedEntities,
        ),
    )
    entities = ExtractedEntities.model_validate_json(response.text)

    if request.merchant_name and not entities.merchant_name:
        entities.merchant_name = request.merchant_name
    if request.disputed_amount is not None and entities.disputed_amount is None:
        entities.disputed_amount = request.disputed_amount
    return entities


async def generate_grounded_draft(
    genai_client: genai.Client,
    request: AnalyzeAndDraftRequest,
    entities: ExtractedEntities,
    chunks: list[dict[str, Any]],
    model: str,
) -> GroundedDraftOutput:
    """Generate grounded legal guidance and a formal grievance draft in the target language."""
    target_lang = _LANGUAGE_LABELS[request.language]

    if chunks:
        context_blocks = []
        for idx, chunk in enumerate(chunks, start=1):
            context_blocks.append(
                f"[Source {idx}]\n"
                f"source_title: {chunk['source_title']}\n"
                f"authority: {chunk['authority']}\n"
                f"section_ref: {chunk['section_ref']}\n"
                f"effective_date: {chunk['effective_date']}\n"
                f"content:\n{chunk['content']}"
            )
        retrieved_context = "\n\n---\n\n".join(context_blocks)
    else:
        retrieved_context = (
            "No matching chunks were retrieved from the local knowledge base. "
            "State clearly that no local statutory excerpts were retrieved and avoid inventing section numbers."
        )

    user_prompt = (
        f"Target Output Language: {target_lang}\n\n"
        f"Extracted Grievance Facts:\n{entities.model_dump_json(indent=2)}\n\n"
        f"Original Consumer Complaint:\n{request.complaint_text}\n\n"
        f"Evidence Context:\n{request.evidence_context or 'None provided'}\n\n"
        f"Retrieved Legal Context:\n{retrieved_context}\n"
    )

    response = await generate_content_with_fallback(
        genai_client=genai_client,
        primary_model=model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=_SYSTEM_PROMPT,
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=GroundedDraftOutput,
        ),
    )
    return GroundedDraftOutput.model_validate_json(response.text)


async def analyze_and_draft(
    request: AnalyzeAndDraftRequest,
    db_pool: AsyncConnectionPool,
    redis_client: Redis,
    genai_client: genai.Client,
    settings: Settings,
) -> AnalyzeAndDraftResponse:
    """Full hybrid RAG grievance analysis and drafting pipeline with 24h Redis cache."""
    cache_key = build_cache_key(request)
    try:
        cached_raw = await redis_client.get(cache_key)
        if cached_raw:
            cached_response = AnalyzeAndDraftResponse.model_validate_json(cached_raw)
            cached_response.cache_hit = True
            return cached_response
    except Exception as exc:
        logger.warning("Redis cache read failed for key %s: %s", cache_key, exc)

    entities = await extract_entities(genai_client, request, settings.gemini_model)

    retrieval_query_parts = [
        request.complaint_text,
        entities.category,
        " ".join(entities.key_issues),
    ]
    if request.evidence_context:
        retrieval_query_parts.append(request.evidence_context)
    retrieval_query = " ".join(part for part in retrieval_query_parts if part).strip()

    chunks = await retrieve_hybrid_chunks(
        db_pool=db_pool,
        genai_client=genai_client,
        query_text=retrieval_query,
        embedding_model=settings.embedding_model,
        top_k=5,
        rrf_k=60,
    )

    grounded = await generate_grounded_draft(
        genai_client=genai_client,
        request=request,
        entities=entities,
        chunks=chunks,
        model=settings.gemini_model,
    )

    citations = [
        Citation(
            source_title=chunk["source_title"],
            authority=chunk["authority"],
            section_ref=chunk["section_ref"],
            effective_date=chunk["effective_date"],
            rrf_score=chunk["rrf_score"],
        )
        for chunk in chunks
    ]

    result = AnalyzeAndDraftResponse(
        extracted_entities=entities,
        rights_explanation=grounded.rights_explanation,
        escalation_steps=grounded.escalation_steps,
        evidence_checklist=grounded.evidence_checklist,
        complaint_draft=grounded.complaint_draft,
        citations=citations,
        disclaimer=_DISCLAIMERS[request.language],
        cache_hit=False,
    )

    try:
        await redis_client.set(
            cache_key,
            result.model_dump_json(),
            ex=settings.cache_ttl_seconds,
        )
    except Exception as exc:
        logger.warning("Redis cache write failed for key %s: %s", cache_key, exc)
    return result
