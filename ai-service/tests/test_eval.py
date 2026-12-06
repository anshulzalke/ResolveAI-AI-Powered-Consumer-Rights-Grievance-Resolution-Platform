import hashlib
import json
from pathlib import Path

from eval.run_eval import (
    compute_fact_coverage,
    compute_retrieval_metrics,
    percentile,
)
from app.ingestion.ingest import parse_markdown_document


def test_eval_dataset_matches_seed_kb_sections():
    repo_root = Path(__file__).resolve().parents[2]
    kb_dir = repo_root / "docs" / "knowledge-base"
    all_sections: list[str] = []
    for path in sorted(kb_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        doc = parse_markdown_document(
            raw, path.name, hashlib.sha256(raw.encode("utf-8")).hexdigest()
        )
        all_sections.extend(chunk.section_ref for chunk in doc.chunks)

    eval_cases = json.loads(
        (repo_root / "ai-service" / "eval" / "test_cases.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(eval_cases) == 12

    for case in eval_cases:
        assert case["id"]
        assert case["query"]
        assert case["language"] == "en"
        assert case["expected_sections"]
        assert case["required_facts"]
        for expected in case["expected_sections"]:
            assert any(
                expected.lower() in sec.lower() for sec in all_sections
            ), f"Expected section '{expected}' missing from seed KB for {case['id']}"


def test_eval_metric_helpers():
    chunks = [
        {"section_ref": "Stage 1 — Internal Grievance Officer"},
        {"section_ref": "E-Commerce Rules 2020 — Rule 4(4) & 4(5) Grievance Redressal"},
    ]
    hit, rr = compute_retrieval_metrics(chunks, ["Rule 4(4) & 4(5) Grievance Redressal"])
    assert hit is True
    assert rr == 0.5

    hit_miss, rr_miss = compute_retrieval_metrics(chunks, ["Nonexistent Section"])
    assert hit_miss is False
    assert rr_miss == 0.0

    cov = compute_fact_coverage("Acknowledge in 48 Hours and redress in 1 month.", ["48 hours", "1 month"])
    assert cov == 1.0

    assert percentile([100.0, 200.0, 300.0, 400.0], 50) == 250.0
    assert percentile([100.0, 200.0, 300.0, 400.0], 95) == 385.0
