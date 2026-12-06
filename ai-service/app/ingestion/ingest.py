from dataclasses import dataclass, field
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import re
from typing import Any, Optional

from google import genai
from google.genai import types
from psycopg_pool import AsyncConnectionPool
from pypdf import PdfReader


_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_META_LINE_RE = re.compile(r"^\s*[-*]?\s*\*{0,2}([A-Za-z ]+?)\*{0,2}:\*{0,2}\s*(.+?)\s*$")
_H1_RE = re.compile(r"^\s*#\s+(.+?)\s*$")
_H2_RE = re.compile(r"^\s*##\s+(.+?)\s*$")


@dataclass
class ParsedChunk:
    section_ref: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedDocument:
    source_title: str
    authority: str
    effective_date: date
    source_url: Optional[str]
    checksum: str
    chunks: list[ParsedChunk]


def _split_long_section(section_ref: str, text: str, max_chars: int = 2400) -> list[str]:
    """Split oversized sections along paragraph boundaries while preserving readability."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    parts: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        if current and current_len + len(para) + 2 > max_chars:
            parts.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += len(para) + 2

    if current:
        parts.append("\n\n".join(current))
    return parts


def parse_markdown_document(raw_text: str, filename: str, checksum: str) -> ParsedDocument:
    """Parse a Markdown legal document, extracting metadata and ## section-delimited chunks."""
    lines = raw_text.splitlines()
    h1_title: Optional[str] = None
    source_title: Optional[str] = None
    authority = "Government of India"
    effective_date = date.today()
    source_url: Optional[str] = None

    sections: list[tuple[str, list[str]]] = []
    current_section: Optional[str] = None
    current_lines: list[str] = []
    preamble_lines: list[str] = []

    for line in lines:
        h2_match = _H2_RE.match(line)
        if h2_match:
            if current_section is not None:
                sections.append((current_section, current_lines))
            current_section = h2_match.group(1).strip()
            current_lines = []
            continue

        if current_section is None:
            h1_match = _H1_RE.match(line)
            if h1_match and h1_title is None:
                h1_title = h1_match.group(1).strip()
                continue

            meta_match = _META_LINE_RE.match(line)
            if meta_match:
                key = meta_match.group(1).strip().lower()
                val = meta_match.group(2).strip()
                if key == "source title":
                    source_title = val
                    continue
                if key == "authority":
                    authority = val
                    continue
                if key == "effective date":
                    date_match = _DATE_RE.search(val)
                    if date_match:
                        effective_date = date.fromisoformat(date_match.group(1))
                    continue
                if key == "source url":
                    source_url = val
                    continue

            if line.strip():
                preamble_lines.append(line)
        else:
            current_lines.append(line)

    if current_section is not None:
        sections.append((current_section, current_lines))

    resolved_title = source_title or h1_title or Path(filename).stem.replace("_", " ").title()

    chunks: list[ParsedChunk] = []
    if not sections and preamble_lines:
        sections.append(("Overview", preamble_lines))
    elif preamble_lines and len("\n".join(preamble_lines).strip()) > 80:
        sections.insert(0, ("Overview", preamble_lines))

    for idx, (sec_name, sec_lines) in enumerate(sections):
        sec_text = "\n".join(sec_lines).strip()
        for part_idx, part in enumerate(_split_long_section(sec_name, sec_text)):
            chunks.append(
                ParsedChunk(
                    section_ref=sec_name,
                    content=part,
                    metadata={
                        "file_name": filename,
                        "section_index": idx,
                        "part_index": part_idx,
                    },
                )
            )

    return ParsedDocument(
        source_title=resolved_title,
        authority=authority,
        effective_date=effective_date,
        source_url=source_url,
        checksum=checksum,
        chunks=chunks,
    )


def parse_pdf_document(file_bytes: bytes, filename: str, checksum: str) -> ParsedDocument:
    """Extract text per page from a PDF legal document."""
    reader = PdfReader(io.BytesIO(file_bytes))
    chunks: list[ParsedChunk] = []

    for page_num, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if not text:
            continue
        section_ref = f"Page {page_num}"
        for part_idx, part in enumerate(_split_long_section(section_ref, text)):
            chunks.append(
                ParsedChunk(
                    section_ref=section_ref,
                    content=part,
                    metadata={
                        "file_name": filename,
                        "page": page_num,
                        "part_index": part_idx,
                    },
                )
            )

    return ParsedDocument(
        source_title=Path(filename).stem.replace("_", " ").title(),
        authority="Statutory / Regulatory PDF",
        effective_date=date.today(),
        source_url=None,
        checksum=checksum,
        chunks=chunks,
    )


async def embed_texts(
    genai_client: genai.Client,
    texts: list[str],
    embedding_model: str = "gemini-embedding-001",
) -> list[list[float]]:
    """Generate 768-dimensional embeddings for a batch of texts using Google GenAI."""
    if not texts:
        return []

    embeddings: list[list[float]] = []
    batch_size = 50
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        response = await genai_client.aio.models.embed_content(
            model=embedding_model,
            contents=batch,
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        for item in response.embeddings:
            embeddings.append(list(item.values))
    return embeddings


async def ingest_knowledge_base(
    db_pool: AsyncConnectionPool,
    genai_client: genai.Client,
    kb_dir: Path,
    embedding_model: str = "gemini-embedding-001",
) -> tuple[int, int]:
    """Ingest all .md and .pdf files in kb_dir into legal_documents and document_chunks."""
    if not kb_dir.exists():
        raise FileNotFoundError(f"Knowledge base directory not found: {kb_dir}")

    files = sorted(
        p for p in kb_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".md", ".pdf"}
    )

    documents_processed = 0
    chunks_upserted = 0

    for file_path in files:
        raw_bytes = file_path.read_bytes()
        checksum = hashlib.sha256(raw_bytes).hexdigest()

        if file_path.suffix.lower() == ".md":
            parsed = parse_markdown_document(
                raw_bytes.decode("utf-8"),
                filename=file_path.name,
                checksum=checksum,
            )
        else:
            parsed = parse_pdf_document(
                raw_bytes,
                filename=file_path.name,
                checksum=checksum,
            )

        documents_processed += 1
        if not parsed.chunks:
            continue

        async with db_pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT id FROM legal_documents WHERE checksum = %s",
                    (checksum,),
                )
                existing_row = await cur.fetchone()
                if existing_row:
                    doc_id = existing_row[0]
                    await cur.execute(
                        "SELECT COUNT(*) FROM document_chunks WHERE document_id = %s",
                        (doc_id,),
                    )
                    count_row = await cur.fetchone()
                    if count_row and count_row[0] > 0:
                        continue
                    # Document exists without chunks; populate chunks below.
                else:
                    # Remove any outdated version of the same source_title.
                    await cur.execute(
                        "DELETE FROM legal_documents WHERE source_title = %s",
                        (parsed.source_title,),
                    )
                    await cur.execute(
                        """
                        INSERT INTO legal_documents (source_title, authority, effective_date, source_url, checksum)
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING id
                        """,
                        (
                            parsed.source_title,
                            parsed.authority,
                            parsed.effective_date,
                            parsed.source_url,
                            parsed.checksum,
                        ),
                    )
                    doc_id = (await cur.fetchone())[0]

                chunk_texts = [
                    f"{chunk.section_ref}\n{chunk.content}"
                    for chunk in parsed.chunks
                ]
                vectors = await embed_texts(genai_client, chunk_texts, embedding_model)

                for chunk, vec in zip(parsed.chunks, vectors):
                    await cur.execute(
                        """
                        INSERT INTO document_chunks (document_id, section_ref, content, embedding, metadata)
                        VALUES (%s, %s, %s, %s::vector, %s::jsonb)
                        """,
                        (
                            doc_id,
                            chunk.section_ref,
                            chunk.content,
                            vec,
                            json.dumps(chunk.metadata),
                        ),
                    )
                    chunks_upserted += 1

            await conn.commit()

    return documents_processed, chunks_upserted
