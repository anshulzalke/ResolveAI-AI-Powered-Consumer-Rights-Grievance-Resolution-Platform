from typing import Any
from google import genai
from google.genai import types
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


def reciprocal_rank_fusion(
    dense_results: list[dict[str, Any]],
    sparse_results: list[dict[str, Any]],
    k: int = 60,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """
    Merge dense vector and sparse full-text rankings using Reciprocal Rank Fusion (RRF).

    Score formula: sum(1 / (k + rank)) where rank is 1-indexed within each list.
    """
    scores: dict[str, float] = {}
    records: dict[str, dict[str, Any]] = {}

    for rank, row in enumerate(dense_results, start=1):
        chunk_id = str(row["id"])
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
        records.setdefault(chunk_id, dict(row))

    for rank, row in enumerate(sparse_results, start=1):
        chunk_id = str(row["id"])
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
        records.setdefault(chunk_id, dict(row))

    ranked_ids = sorted(
        scores.keys(),
        key=lambda cid: (-scores[cid], cid),
    )[:top_k]

    fused: list[dict[str, Any]] = []
    for cid in ranked_ids:
        item = records[cid]
        effective_date = item.get("effective_date")
        fused.append(
            {
                "id": cid,
                "source_title": item["source_title"],
                "authority": item["authority"],
                "section_ref": item.get("section_ref") or "General",
                "effective_date": effective_date.isoformat()
                if hasattr(effective_date, "isoformat")
                else str(effective_date),
                "content": item["content"],
                "rrf_score": round(scores[cid], 6),
            }
        )
    return fused


async def retrieve_hybrid_chunks(
    db_pool: AsyncConnectionPool,
    genai_client: genai.Client,
    query_text: str,
    embedding_model: str = "gemini-embedding-001",
    top_k: int = 5,
    rrf_k: int = 60,
) -> list[dict[str, Any]]:
    """Run top-10 dense cosine search + top-10 sparse tsvector search and fuse with RRF."""
    if not query_text or not query_text.strip():
        return []

    async with db_pool.connection() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT 1 FROM document_chunks LIMIT 1")
            if await cur.fetchone() is None:
                return []

    embed_resp = await genai_client.aio.models.embed_content(
        model=embedding_model,
        contents=query_text,
        config=types.EmbedContentConfig(output_dimensionality=768),
    )
    query_vector = list(embed_resp.embeddings[0].values)

    async with db_pool.connection() as conn:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT
                    dc.id,
                    dc.section_ref,
                    dc.content,
                    ld.source_title,
                    ld.authority,
                    ld.effective_date
                FROM document_chunks dc
                JOIN legal_documents ld ON ld.id = dc.document_id
                WHERE dc.embedding IS NOT NULL
                ORDER BY dc.embedding <=> %s::vector ASC
                LIMIT 10
                """,
                (query_vector,),
            )
            dense_rows = await cur.fetchall()

            await cur.execute(
                """
                SELECT
                    dc.id,
                    dc.section_ref,
                    dc.content,
                    ld.source_title,
                    ld.authority,
                    ld.effective_date,
                    ts_rank_cd(dc.content_tsv, plainto_tsquery('english', %s)) AS rank_score
                FROM document_chunks dc
                JOIN legal_documents ld ON ld.id = dc.document_id
                WHERE dc.content_tsv @@ plainto_tsquery('english', %s)
                ORDER BY rank_score DESC
                LIMIT 10
                """,
                (query_text, query_text),
            )
            sparse_rows = await cur.fetchall()

    return reciprocal_rank_fusion(dense_rows, sparse_rows, k=rrf_k, top_k=top_k)
