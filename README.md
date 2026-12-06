# ResolveAI — Indian Consumer Rights & Grievance Resolution Platform

ResolveAI is an AI-powered consumer rights guidance, multimodal evidence extraction, and formal grievance-drafting platform built specifically for Indian consumer protection law (Consumer Protection Act, 2019, E-Commerce Rules, RBI Digital Payments TAT & Ombudsman circulars, and NCH / e-Jagriti escalation pathways).

## Problem Statement

Indian consumers routinely lose money to delayed e-commerce refunds, hidden checkout fees, defective goods, and failed UPI/IMPS/ATM transactions. While statutory remedies exist (`Rule 4(5)` 48-hour acknowledgment / 1-month redressal, RBI `T+1` / `T+5` auto-reversal with ₹100/day compensation, NCH `1915`, and `e-Jagriti`), ordinary citizens struggle to identify the exact legal provisions, extract UTR/order evidence from receipts, and draft structured notices in English, Hindi, or Marathi.

ResolveAI bridges that gap with **citation-grounded Hybrid RAG**, **multimodal Gemini Vision OCR**, **per-user rate-limited orchestration**, and an **auditable case workspace**.

---

## System Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript + TailwindCSS<br/>(frontend :5173)"]
    CORE["Spring Boot 3.4 Core Service<br/>(JWT Auth + Redis Rate Limiter + JPA)<br/>(core-service :8080)"]
    AI["FastAPI AI Service<br/>(Hybrid RRF + Multimodal OCR)<br/>(ai-service :8000)"]
    PG[("PostgreSQL 16<br/>pgvector HNSW + tsvector GIN<br/>(postgres :5432)")]
    REDIS[("Redis 7<br/>Rate Limits & 24h RAG Cache<br/>(redis :6379)")]
    GEMINI["Google Gemini API<br/>gemini-3.5-flash-lite + gemini-embedding-001"]

    UI -->|"Bearer JWT + REST / Multipart"| CORE
    CORE -->|"X-Internal-Secret + RestClient"| AI
    CORE -->|"Users, Cases, Evidence, Events"| PG
    CORE -->|"15 req/min Sliding Window"| REDIS
    AI -->|"Dense + Sparse Hybrid SQL (RRF k=60)"| PG
    AI -->|"SHA-256 Normalized Query Cache (24h)"| REDIS
    AI -->|"Structured Extraction, Vision OCR, Embeddings"| GEMINI
```

---

## Key Architectural Decisions & Trade-offs

### 1. Java 21 Spring Boot 3.4 + Python FastAPI Microservices vs. Monolith
- **Decision:** Split transactional business state (`core-service` in Spring Boot) from AI/RAG/OCR workloads (`ai-service` in FastAPI), communicating over a private `X-Internal-Secret`-authenticated REST boundary.
- **Why:** Java/Spring Boot excels at strict schema validation (`hibernate.ddl-auto=validate`), stateless JWT security filters, BCrypt auth, and transactional audit logging (`case_events`), while Python has first-class async support for `google-genai`, `pypdf`, `pgvector`, and RAG evaluation (`ai-service/eval/`).
- **Trade-off:** Introduces an internal network hop and shared secret management compared to a single deployable, mitigated by Docker network isolation, explicit connection/read timeouts, and RFC 7807 `502 Bad Gateway` error propagation.

### 2. Hybrid Search (Dense `gemini-embedding-001` + Sparse `tsvector` with RRF) vs. Pure Vector Search
- **Decision:** Retrieve top-10 dense cosine-similarity chunks (`<=>` via HNSW) and top-10 sparse keyword chunks (`ts_rank_cd` over a generated GIN-indexed `content_tsv` column), then merge rankings using **Reciprocal Rank Fusion (`k=60`)**.
- **Why:** Pure dense embeddings often blur exact statutory identifiers such as `Section 2(47)`, `Rule 4(11)`, `T + 1`, `1915`, or `Section 34(2)`. PostgreSQL full-text `tsvector` captures exact lexical citations while `pgvector` captures semantic intent (e.g., *"money deducted at ATM but no cash"*).
- **Trade-off:** Slightly higher query complexity (two SQL queries per retrieval) and storage overhead for the `STORED` `tsvector` column + GIN index, which remains sub-millisecond at statutory corpus scale while substantially improving `Hit@5` and `MRR@5`.

### 3. Pre-Retrieval Structured Entity Extraction (`response_schema`)
- **Decision:** Run a lightweight Gemini `response_schema` pass (`ExtractedEntities`) *before* constructing the hybrid retrieval query.
- **Why:** Raw consumer complaints are often noisy or conversational. Extracting normalized `category`, `merchant_name`, `disputed_amount`, and `key_issues` enriches the retrieval query and populates relational columns (`complaint_cases.category`, `disputed_amount`, `merchant_name`) for dashboard filtering and pecuniary jurisdiction checks.
- **Trade-off:** Adds one structured LLM call on cache misses; minimized by 24-hour Redis caching on SHA-256 normalized queries (`resolveai:analyze:<hash>`).

### 4. Hallucination & Legal-Advice Guardrails
- **Decision:** Enforce strict system-prompt grounding, mandatory `source_title` / `section_ref` / `effective_date` citation fields, localized statutory disclaimers, and negative constraints against false filing claims—verified continuously by an LLM-as-a-Judge evaluation suite.
- **Why:** Consumer legal tools carry high risk if users believe a draft has already been submitted to NCH or e-Jagriti, or if outdated monetary thresholds are hallucinated.
- **Trade-off:** Responses explicitly defer edge cases not present in retrieved chunks rather than guessing unverified statutory numbers.

---

## Local Setup & Runbook

### 1. Configure Environment
```bash
cp .env.example .env
# Edit .env and set a valid GEMINI_API_KEY
```

### 2. Start Backend Services (`postgres`, `redis`, `ai-service`, `core-service`)
```bash
docker compose up -d --build
```
Verify health endpoints:
```bash
curl -s http://localhost:8000/health
curl -s http://localhost:8080/actuator/health
```

### 3. Ingest the Official Seed Knowledge Base
```bash
curl -sS -X POST http://localhost:8000/internal/ingest-kb \
  -H "X-Internal-Secret: resolveai-internal-secret-change-in-prod"
```

### 4. Start the Frontend (`http://localhost:5173`)
```bash
cd frontend
npm install
npm run dev
```

---

## Evaluation Benchmarks

The automated RAG evaluation harness lives in [`ai-service/eval/`](ai-service/eval/) and evaluates 12 realistic Indian consumer grievance queries (`test_cases.json`) with Redis caching bypassed for cold-latency measurement:
- **Retrieval Hit Rate @ 5** & **Mean Reciprocal Rank (MRR@5)**
- **Fact Coverage** (exact statutory timelines, ₹ penalties, portals, and sections)
- **Answer Faithfulness** & **No-False-Filing Guardrail** (LLM-as-a-Judge)
- **P50 / P95 Cold Latency (ms)**

Run the benchmark after ingesting the knowledge base:
```bash
cd ai-service
.venv/bin/python eval/run_eval.py
```
Generated results are written to [`ai-service/eval/results.md`](ai-service/eval/results.md).

---

## Automated Unit Tests

- **AI Service (`pytest`)**:
  ```bash
  cd ai-service && .venv/bin/python -m pytest -v
  ```
- **Core Service (`mvn test`)**:
  ```bash
  cd core-service && mvn test
  ```
- **Frontend (`npm run build`)**:
  ```bash
  cd frontend && npm run build
  ```
