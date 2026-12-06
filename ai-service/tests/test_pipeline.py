import asyncio
from datetime import date
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.ingestion.ingest import parse_markdown_document
from app.main import app
from app.rag.hybrid_retriever import reciprocal_rank_fusion
from app.rag.pipeline import analyze_and_draft, build_cache_key
from app.schemas.grievance import AnalyzeAndDraftRequest


def test_reciprocal_rank_fusion_math_and_dedup():
    dense = [
        {
            "id": "chunk-a",
            "source_title": "CPA 2019",
            "authority": "CCPA",
            "section_ref": "Section 2(47)",
            "effective_date": date(2020, 7, 20),
            "content": "Unfair trade practice...",
        },
        {
            "id": "chunk-b",
            "source_title": "E-Commerce Rules",
            "authority": "CCPA",
            "section_ref": "Rule 4(5)",
            "effective_date": date(2020, 7, 20),
            "content": "Acknowledge within 48 hours...",
        },
    ]
    sparse = [
        {
            "id": "chunk-b",
            "source_title": "E-Commerce Rules",
            "authority": "CCPA",
            "section_ref": "Rule 4(5)",
            "effective_date": date(2020, 7, 20),
            "content": "Acknowledge within 48 hours...",
        },
        {
            "id": "chunk-c",
            "source_title": "NCH Guide",
            "authority": "DoCA",
            "section_ref": "Stage 2",
            "effective_date": date(2021, 12, 30),
            "content": "NCH 1915...",
        },
    ]

    fused = reciprocal_rank_fusion(dense, sparse, k=60, top_k=5)
    assert [item["id"] for item in fused] == ["chunk-b", "chunk-a", "chunk-c"]

    # chunk-b is rank 2 in dense and rank 1 in sparse -> 1/62 + 1/61
    expected_b = round((1.0 / 62.0) + (1.0 / 61.0), 6)
    expected_a = round(1.0 / 61.0, 6)
    expected_c = round(1.0 / 62.0, 6)
    assert fused[0]["rrf_score"] == pytest.approx(expected_b)
    assert fused[1]["rrf_score"] == pytest.approx(expected_a)
    assert fused[2]["rrf_score"] == pytest.approx(expected_c)
    assert fused[0]["effective_date"] == "2020-07-20"


def test_parse_markdown_document_sections_and_metadata():
    sample_md = """# Consumer Protection Act, 2019 & E-Commerce Rules

- **Source Title:** Consumer Protection Act, 2019 & Consumer Protection (E-Commerce) Rules, 2020
- **Authority:** Ministry of Consumer Affairs (CCPA)
- **Effective Date:** 2020-07-20 (updated with 2026 Amendment Rules)
- **Source URL:** https://consumeraffairs.nic.in

## Section 2(9) Consumer Rights (CPA 2019)

Right to safety, information, choice, representation, redressal, and education.

## E-Commerce Rules 2020 — Rule 4(4) & 4(5) Grievance Redressal

Acknowledge within 48 hours and redress within 1 month.
"""
    checksum = hashlib.sha256(sample_md.encode("utf-8")).hexdigest()
    doc = parse_markdown_document(sample_md, "cpa_2019_ecommerce_rules.md", checksum)

    assert doc.source_title == "Consumer Protection Act, 2019 & Consumer Protection (E-Commerce) Rules, 2020"
    assert doc.authority == "Ministry of Consumer Affairs (CCPA)"
    assert doc.effective_date == date(2020, 7, 20)
    assert doc.source_url == "https://consumeraffairs.nic.in"
    assert len(doc.chunks) == 2
    assert doc.chunks[0].section_ref == "Section 2(9) Consumer Rights (CPA 2019)"
    assert doc.chunks[1].section_ref == "E-Commerce Rules 2020 — Rule 4(4) & 4(5) Grievance Redressal"


def test_parse_seed_knowledge_base_files():
    kb_dir = Path(__file__).resolve().parents[2] / "docs" / "knowledge-base"
    md_files = sorted(kb_dir.glob("*.md"))
    assert len(md_files) == 3

    for path in md_files:
        raw = path.read_text(encoding="utf-8")
        doc = parse_markdown_document(raw, path.name, hashlib.sha256(raw.encode("utf-8")).hexdigest())
        assert doc.authority
        assert isinstance(doc.effective_date, date)
        assert len(doc.chunks) >= 5
        assert all(chunk.section_ref for chunk in doc.chunks)


def test_internal_endpoints_reject_missing_or_invalid_secret():
    app.state.settings = Settings(
        internal_service_secret="super-secret-token",
        gemini_api_key="dummy-key",
    )
    app.state.genai_client = object()
    app.state.db_pool = object()
    app.state.redis = object()

    client = TestClient(app, raise_server_exceptions=False)

    # Missing header -> 401
    resp_missing = client.post("/internal/ingest-kb")
    assert resp_missing.status_code == 401

    # Invalid header -> 401
    resp_bad = client.post(
        "/internal/analyze-and-draft",
        headers={"X-Internal-Secret": "wrong-secret"},
        json={
            "complaint_text": "My order was cancelled and refund not issued.",
            "language": "en",
        },
    )
    assert resp_bad.status_code == 401

    resp_bad_ocr = client.post(
        "/internal/extract-evidence",
        headers={"X-Internal-Secret": "wrong-secret"},
    )
    assert resp_bad_ocr.status_code == 401


def test_analyze_and_draft_pipeline_cache_miss_then_hit(monkeypatch):
    class FakeRedis:
        def __init__(self):
            self.store = {}
            self.last_ex = None

        async def get(self, key: str):
            return self.store.get(key)

        async def set(self, key: str, value: str, ex: int | None = None):
            self.store[key] = value
            self.last_ex = ex

    entities_json = json.dumps(
        {
            "category": "E-Commerce",
            "merchant_name": "ExampleShop",
            "disputed_amount": 4999.0,
            "incident_date": None,
            "order_or_reference_id": None,
            "key_issues": ["Cancelled order refund delayed beyond 15 days"],
        }
    )
    grounded_json = json.dumps(
        {
            "rights_explanation": (
                "General informational guidance (not formal legal advice): Under Consumer Protection "
                "(E-Commerce) Rules, 2020, Rule 4(4) & 4(5) (effective 2020-07-20) and Section 2(47) of "
                "CPA 2019, refusing or delaying a refund constitutes an unfair trade practice."
            ),
            "escalation_steps": [
                "Escalate to the merchant's Grievance Officer (48-hour acknowledgment, 1-month redressal).",
                "File a pre-litigation grievance on NCH 1915 / consumerhelpline.gov.in.",
                "File before the District Commission on e-jagriti.gov.in if unresolved.",
            ],
            "evidence_checklist": [
                "Order confirmation and cancellation email/screenshot",
                "Payment receipt / bank statement showing ₹4,999 debit",
            ],
            "complaint_draft": (
                "To The Grievance Officer, ExampleShop\nSubject: Refund of ₹4,999 for cancelled order..."
            ),
        }
    )

    fake_generate = AsyncMock(
        side_effect=[
            SimpleNamespace(text=entities_json),
            SimpleNamespace(text=grounded_json),
        ]
    )
    fake_genai_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=fake_generate)
        )
    )

    fake_chunks = [
        {
            "id": "11111111-1111-1111-1111-111111111111",
            "source_title": "Consumer Protection Act, 2019 & Consumer Protection (E-Commerce) Rules, 2020",
            "authority": "Ministry of Consumer Affairs (CCPA)",
            "section_ref": "E-Commerce Rules 2020 — Rule 4(4) & 4(5) Grievance Redressal",
            "effective_date": "2020-07-20",
            "content": "Acknowledge within 48 hours and redress within 1 month.",
            "rrf_score": 0.032787,
        }
    ]
    fake_retrieve = AsyncMock(return_value=fake_chunks)
    monkeypatch.setattr("app.rag.pipeline.retrieve_hybrid_chunks", fake_retrieve)

    fake_redis = FakeRedis()
    settings = Settings(gemini_api_key="test-key", cache_ttl_seconds=86400)
    req = AnalyzeAndDraftRequest(
        complaint_text="My online shopping order was cancelled, but I haven't received my ₹4,999 refund even after 15 days.",
        language="en",
    )

    async def _run():
        first = await analyze_and_draft(
            request=req,
            db_pool=object(),
            redis_client=fake_redis,
            genai_client=fake_genai_client,
            settings=settings,
        )
        assert first.cache_hit is False
        assert first.extracted_entities.disputed_amount == 4999.0
        assert len(first.citations) == 1
        assert "NOT officially filed" in first.disclaimer
        assert fake_redis.last_ex == 86400
        assert fake_generate.await_count == 2
        assert fake_retrieve.await_count == 1

        # Second call with whitespace/casing difference should hit Redis cache
        req_normalized = AnalyzeAndDraftRequest(
            complaint_text="  my online   shopping order was cancelled, but i haven't received my ₹4,999 refund even after 15 days. ",
            language="en",
        )
        assert build_cache_key(req) == build_cache_key(req_normalized)

        second = await analyze_and_draft(
            request=req_normalized,
            db_pool=object(),
            redis_client=fake_redis,
            genai_client=fake_genai_client,
            settings=settings,
        )
        assert second.cache_hit is True
        assert second.complaint_draft == first.complaint_draft
        # No additional LLM or DB calls on cache hit
        assert fake_generate.await_count == 2
        assert fake_retrieve.await_count == 1

    asyncio.run(_run())


def test_gemini_fallback_on_503_unavailable():
    from google.genai import errors as genai_errors
    from google.genai import types
    from app.rag.gemini_utils import generate_content_with_fallback

    err_503 = genai_errors.ServerError(
        503,
        {"error": {"code": 503, "message": "High demand", "status": "UNAVAILABLE"}},
        None,
    )
    fake_generate = AsyncMock(side_effect=[err_503, SimpleNamespace(text='{"ok": true}')])
    fake_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate))
    )

    resp = asyncio.run(
        generate_content_with_fallback(
            genai_client=fake_client,
            primary_model="gemini-3.5-flash-lite",
            contents="hello",
            config=types.GenerateContentConfig(temperature=0.0),
        )
    )
    assert resp.text == '{"ok": true}'
    assert fake_generate.await_count == 2
    assert fake_generate.await_args_list[0].kwargs["model"] == "gemini-3.5-flash-lite"
    assert fake_generate.await_args_list[1].kwargs["model"] == "gemini-3.5-flash"


def test_analyze_endpoint_returns_descriptive_detail_on_error(monkeypatch):
    app.state.settings = Settings(
        internal_service_secret="test-secret",
        gemini_api_key="dummy-key",
    )
    app.state.genai_client = object()
    app.state.db_pool = object()
    app.state.redis = object()

    async def boom(**kwargs):
        raise RuntimeError("simulated upstream failure")

    monkeypatch.setattr("app.main.analyze_and_draft", boom)
    client = TestClient(app, raise_server_exceptions=False)

    resp = client.post(
        "/internal/analyze-and-draft",
        headers={"X-Internal-Secret": "test-secret"},
        json={"complaint_text": "Refund not received after 15 days.", "language": "en"},
    )
    assert resp.status_code == 500
    assert "RuntimeError: simulated upstream failure" in resp.json()["detail"]
