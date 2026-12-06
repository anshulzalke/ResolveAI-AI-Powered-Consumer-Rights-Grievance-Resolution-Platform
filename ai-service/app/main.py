from contextlib import asynccontextmanager
import hmac
import logging
from typing import Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse
from google import genai
from google.genai import errors as genai_errors
from redis.asyncio import from_url as redis_from_url

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("resolveai.ai_service")

from app.config import Settings, get_settings
from app.db import create_db_pool
from app.ingestion.ingest import ingest_knowledge_base
from app.rag.evidence_ocr import extract_evidence_from_bytes
from app.rag.pipeline import analyze_and_draft
from app.schemas.grievance import (
    AnalyzeAndDraftRequest,
    AnalyzeAndDraftResponse,
    EvidenceExtractResponse,
    HealthResponse,
    IngestKBResponse,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db_pool = create_db_pool(settings.database_url)
    await db_pool.open()
    redis_client = redis_from_url(settings.redis_url, decode_responses=True)
    has_valid_key = bool(
        settings.gemini_api_key
        and settings.gemini_api_key.strip() != "your_gemini_api_key_here"
    )
    genai_client = (
        genai.Client(api_key=settings.gemini_api_key)
        if has_valid_key
        else None
    )

    app.state.settings = settings
    app.state.db_pool = db_pool
    app.state.redis = redis_client
    app.state.genai_client = genai_client

    try:
        yield
    finally:
        await redis_client.aclose()
        await db_pool.close()


app = FastAPI(
    title="ResolveAI AI Service",
    version="1.0.0",
    description="Hybrid RAG, Multimodal Evidence OCR, and Grievance Drafting Service",
    lifespan=lifespan,
)


def verify_internal_secret(
    request: Request,
    x_internal_secret: Optional[str] = Header(default=None, alias="X-Internal-Secret"),
) -> None:
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    if not x_internal_secret or not hmac.compare_digest(
        x_internal_secret, settings.internal_service_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Internal-Secret header",
        )


def _require_genai_client(request: Request) -> genai.Client:
    client: Optional[genai.Client] = getattr(request.app.state, "genai_client", None)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GEMINI_API_KEY is not configured",
        )
    return client


@app.get("/health", response_model=HealthResponse)
async def health_check(request: Request):
    pg_status = "ok"
    redis_status = "ok"

    try:
        async with request.app.state.db_pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                await cur.fetchone()
    except Exception as exc:
        pg_status = f"error: {exc}"

    try:
        pong = await request.app.state.redis.ping()
        if not pong:
            redis_status = "error: unexpected ping response"
    except Exception as exc:
        redis_status = f"error: {exc}"

    overall = "ok" if pg_status == "ok" and redis_status == "ok" else "degraded"
    code = status.HTTP_200_OK if overall == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=code,
        content=HealthResponse(
            status=overall,
            postgres=pg_status,
            redis=redis_status,
        ).model_dump(),
    )


@app.post(
    "/internal/ingest-kb",
    response_model=IngestKBResponse,
    dependencies=[Depends(verify_internal_secret)],
)
async def ingest_kb_endpoint(request: Request) -> IngestKBResponse:
    settings: Settings = request.app.state.settings
    genai_client = _require_genai_client(request)
    kb_dir = settings.resolve_knowledge_base_dir()

    try:
        docs_count, chunks_count = await ingest_knowledge_base(
            db_pool=request.app.state.db_pool,
            genai_client=genai_client,
            kb_dir=kb_dir,
            embedding_model=settings.embedding_model,
        )
        return IngestKBResponse(
            documents_processed=docs_count,
            chunks_upserted=chunks_count,
        )
    except HTTPException:
        raise
    except genai_errors.APIError as exc:
        logger.exception("Gemini API error during /internal/ingest-kb")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Upstream Gemini API error during ingestion: {type(exc).__name__}: {exc}",
        ) from exc
    except Exception as exc:
        logger.exception("Unhandled error during /internal/ingest-kb")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Knowledge base ingestion failed: {type(exc).__name__}: {exc}",
        ) from exc


@app.post(
    "/internal/analyze-and-draft",
    response_model=AnalyzeAndDraftResponse,
    dependencies=[Depends(verify_internal_secret)],
)
async def analyze_and_draft_endpoint(
    payload: AnalyzeAndDraftRequest,
    request: Request,
) -> AnalyzeAndDraftResponse:
    settings: Settings = request.app.state.settings
    genai_client = _require_genai_client(request)
    try:
        return await analyze_and_draft(
            request=payload,
            db_pool=request.app.state.db_pool,
            redis_client=request.app.state.redis,
            genai_client=genai_client,
            settings=settings,
        )
    except HTTPException:
        raise
    except genai_errors.APIError as exc:
        logger.exception("Gemini API error during /internal/analyze-and-draft")
        status_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if getattr(exc, "code", None) == 503
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(
            status_code=status_code,
            detail=f"Upstream Gemini API error: {type(exc).__name__}: {exc}",
        ) from exc
    except Exception as exc:
        logger.exception("Unhandled error during /internal/analyze-and-draft")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analyze and draft failed: {type(exc).__name__}: {exc}",
        ) from exc


@app.post(
    "/internal/extract-evidence",
    response_model=EvidenceExtractResponse,
    dependencies=[Depends(verify_internal_secret)],
)
async def extract_evidence_endpoint(
    request: Request,
    file: UploadFile = File(...),
) -> EvidenceExtractResponse:
    settings: Settings = request.app.state.settings
    genai_client = _require_genai_client(request)
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    try:
        return await extract_evidence_from_bytes(
            genai_client=genai_client,
            file_bytes=file_bytes,
            filename=file.filename or "evidence",
            content_type=file.content_type,
            model=settings.gemini_model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except genai_errors.APIError as exc:
        logger.exception("Gemini API error during /internal/extract-evidence")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Upstream Gemini API error during OCR: {type(exc).__name__}: {exc}",
        ) from exc
    except Exception as exc:
        logger.exception("Unhandled error during /internal/extract-evidence")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evidence extraction failed: {type(exc).__name__}: {exc}",
        ) from exc
