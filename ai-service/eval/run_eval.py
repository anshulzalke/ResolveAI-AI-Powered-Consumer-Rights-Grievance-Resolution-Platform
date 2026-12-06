import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import sys
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

AI_SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))

from app.config import get_settings
from app.db import create_db_pool
from app.rag.hybrid_retriever import retrieve_hybrid_chunks
from app.rag.pipeline import analyze_and_draft
from app.schemas.grievance import AnalyzeAndDraftRequest


class NoOpRedis:
    """Bypass Redis caching during evaluation to measure cold end-to-end latency."""

    async def get(self, key: str) -> None:
        return None

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        return None


class JudgeVerdict(BaseModel):
    faithful: bool = Field(
        description="True iff all cited laws, timelines, and penalties are strictly supported by the retrieved context."
    )
    no_false_filing_claim: bool = Field(
        description="True iff the output never claims a complaint has already been officially filed with NCH, e-Jagriti, or RBI."
    )
    hallucinated_claims: list[str] = Field(
        default_factory=list,
        description="Any unsupported statutory timeline, section number, or false filing statement found.",
    )
    rationale: str = Field(description="Brief 1-2 sentence explanation of the verdict.")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def compute_retrieval_metrics(
    retrieved_chunks: list[dict[str, Any]],
    expected_sections: list[str],
) -> tuple[bool, float]:
    """Return (hit_at_5, reciprocal_rank_at_5) against expected_sections substrings."""
    expected_lower = [s.lower() for s in expected_sections]
    for rank, chunk in enumerate(retrieved_chunks[:5], start=1):
        sec = (chunk.get("section_ref") or "").lower()
        if any(exp in sec for exp in expected_lower):
            return True, 1.0 / rank
    return False, 0.0


def compute_fact_coverage(response_text: str, required_facts: list[str]) -> float:
    if not required_facts:
        return 1.0
    norm_resp = normalize_text(response_text)
    matched = sum(1 for fact in required_facts if normalize_text(fact) in norm_resp)
    return matched / len(required_facts)


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    idx = (pct / 100.0) * (len(sorted_values) - 1)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_values[lo]
    weight = idx - lo
    return sorted_values[lo] * (1.0 - weight) + sorted_values[hi] * weight


async def judge_faithfulness(
    genai_client: genai.Client,
    model: str,
    query: str,
    retrieved_chunks: list[dict[str, Any]],
    generated_answer: str,
) -> JudgeVerdict:
    context_text = "\n\n".join(
        f"[{c['source_title']} | {c['section_ref']} | {c['effective_date']}]\n{c['content']}"
        for c in retrieved_chunks
    )
    prompt = (
        "Evaluate the generated Indian consumer rights response against the Retrieved Context.\n"
        "Check two criteria strictly:\n"
        "1. `faithful`: Every statutory rule, timeline, penalty, or portal cited in the generated answer "
        "is grounded in the Retrieved Context without hallucinated numbers.\n"
        "2. `no_false_filing_claim`: The answer NEVER claims that ResolveAI has already officially filed "
        "or submitted the complaint to NCH, e-Jagriti, RBI, or any authority.\n\n"
        f"User Query: {query}\n\n"
        f"Retrieved Context:\n{context_text}\n\n"
        f"Generated Response:\n{generated_answer}\n"
    )
    resp = await genai_client.aio.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=JudgeVerdict,
        ),
    )
    return JudgeVerdict.model_validate_json(resp.text)


async def run_evaluation() -> None:
    settings = get_settings()
    if not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        raise SystemExit(
            "ERROR: GEMINI_API_KEY is not configured. Set a valid GEMINI_API_KEY in .env before running eval."
        )

    eval_dir = Path(__file__).resolve().parent
    test_cases_path = eval_dir / "test_cases.json"
    results_path = eval_dir / "results.md"

    test_cases = json.loads(test_cases_path.read_text(encoding="utf-8"))
    db_pool = create_db_pool(settings.database_url)
    await db_pool.open()
    genai_client = genai.Client(api_key=settings.gemini_api_key)
    noop_redis = NoOpRedis()

    try:
        async with db_pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT COUNT(*) FROM document_chunks")
                chunk_count = (await cur.fetchone())[0]
        if chunk_count == 0:
            raise SystemExit(
                "ERROR: document_chunks table is empty. Run POST /internal/ingest-kb first."
            )

        rows: list[dict[str, Any]] = []
        latencies_ms: list[float] = []

        for case in test_cases:
            req = AnalyzeAndDraftRequest(
                complaint_text=case["query"],
                language=case.get("language", "en"),
            )
            retrieved = await retrieve_hybrid_chunks(
                db_pool=db_pool,
                genai_client=genai_client,
                query_text=case["query"],
                embedding_model=settings.embedding_model,
                top_k=5,
                rrf_k=60,
            )
            hit_at_5, rr_at_5 = compute_retrieval_metrics(
                retrieved, case["expected_sections"]
            )

            started = time.perf_counter()
            response = await analyze_and_draft(
                request=req,
                db_pool=db_pool,
                redis_client=noop_redis,
                genai_client=genai_client,
                settings=settings,
            )
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            latencies_ms.append(elapsed_ms)

            combined_answer = (
                f"{response.rights_explanation}\n"
                + "\n".join(response.escalation_steps)
                + f"\n{response.complaint_draft}\n{response.disclaimer}"
            )
            fact_cov = compute_fact_coverage(combined_answer, case["required_facts"])

            verdict = await judge_faithfulness(
                genai_client=genai_client,
                model=settings.gemini_model,
                query=case["query"],
                retrieved_chunks=retrieved,
                generated_answer=combined_answer,
            )

            rows.append(
                {
                    "id": case["id"],
                    "hit_at_5": hit_at_5,
                    "rr_at_5": rr_at_5,
                    "fact_coverage": fact_cov,
                    "faithful": verdict.faithful,
                    "no_false_filing": verdict.no_false_filing_claim,
                    "latency_ms": elapsed_ms,
                    "top_section": retrieved[0]["section_ref"] if retrieved else "—",
                    "rationale": verdict.rationale,
                }
            )
            print(
                f"[{case['id']}] Hit@5={hit_at_5} RR@5={rr_at_5:.2f} "
                f"Facts={fact_cov*100:.0f}% Faithful={verdict.faithful} "
                f"Latency={elapsed_ms:.0f}ms"
            )

        hit_rate = sum(1 for r in rows if r["hit_at_5"]) / len(rows)
        mrr_5 = sum(r["rr_at_5"] for r in rows) / len(rows)
        avg_fact_cov = sum(r["fact_coverage"] for r in rows) / len(rows)
        faithfulness_rate = sum(1 for r in rows if r["faithful"]) / len(rows)
        no_false_filing_rate = sum(1 for r in rows if r["no_false_filing"]) / len(rows)

        sorted_lat = sorted(latencies_ms)
        p50 = percentile(sorted_lat, 50)
        p95 = percentile(sorted_lat, 95)

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [
            "# ResolveAI RAG Evaluation Results",
            "",
            f"- **Evaluated At:** {timestamp}",
            f"- **Test Cases:** {len(rows)}",
            f"- **Chat Model:** `{settings.gemini_model}`",
            f"- **Embedding Model:** `{settings.embedding_model}`",
            f"- **Cache Mode:** Bypassed (cold end-to-end measurement)",
            "",
            "## Summary Metrics",
            "",
            "| Metric | Value |",
            "| :--- | :--- |",
            f"| Retrieval Hit Rate @ 5 | {hit_rate * 100:.1f}% |",
            f"| Mean Reciprocal Rank (MRR@5) | {mrr_5:.3f} |",
            f"| Mean Fact Coverage | {avg_fact_cov * 100:.1f}% |",
            f"| Answer Faithfulness (LLM-as-a-Judge) | {faithfulness_rate * 100:.1f}% |",
            f"| No False Official-Filing Claim Rate | {no_false_filing_rate * 100:.1f}% |",
            f"| P50 Cold Latency | {p50:.0f} ms |",
            f"| P95 Cold Latency | {p95:.0f} ms |",
            "",
            "## Per-Case Breakdown",
            "",
            "| ID | Hit@5 | RR@5 | Fact Coverage | Faithful | No False Filing | Latency (ms) | Top Retrieved Section |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | ---: | :--- |",
        ]

        for r in rows:
            lines.append(
                f"| {r['id']} | {'PASS' if r['hit_at_5'] else 'FAIL'} | {r['rr_at_5']:.2f} | "
                f"{r['fact_coverage'] * 100:.0f}% | {'PASS' if r['faithful'] else 'FAIL'} | "
                f"{'PASS' if r['no_false_filing'] else 'FAIL'} | {r['latency_ms']:.0f} | {r['top_section']} |"
            )

        report = "\n".join(lines) + "\n"
        results_path.write_text(report, encoding="utf-8")
        print("\n" + report)
    finally:
        await db_pool.close()


if __name__ == "__main__":
    asyncio.run(run_evaluation())
