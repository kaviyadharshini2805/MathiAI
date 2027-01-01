import json
import math
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
EVAL_DIR = os.path.join(ROOT_DIR, "evaluation")
for p in (BACKEND_DIR, EVAL_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import run_benchmark as rb
from app.api.v1.admin import get_latest_evaluation_metrics


def test_queries_csv_structure_and_reuse():
    queries = rb.load_queries(rb.QUERIES_CSV)
    assert len(queries) in (80, 105), f"Expected 80 or 105 queries, got {len(queries)}"
    ids = [q["id"] for q in queries]
    assert len(set(ids)) == len(queries), "Duplicate query IDs detected"

    with open(rb.BENCHMARK_JSON, "r", encoding="utf-8") as f:
        bench = json.load(f)
    orig = bench["retrieval_queries"]
    assert ids[:8] == [q["id"] for q in orig], "First 8 IDs must match benchmark_dataset.json"
    for q_orig, q_csv in zip(orig, queries[:8]):
        assert q_csv["query"] == q_orig["query"]
        assert q_csv["source"] == "benchmark_dataset.json"

    assert sum(1 for q in queries if q["split"] == "test") == (26 if len(queries) == 105 else 20)
    assert sum(1 for q in queries if q["split"] == "dev") == (79 if len(queries) == 105 else 60)
    assert sum(1 for q in queries if q["language"] == "hi") == 5
    assert sum(1 for q in queries if q["category"] == "version_trap") == 10
    assert sum(1 for q in queries if q["should_abstain"]) == (40 if len(queries) == 105 else 15)

    for q in queries:
        assert q["language"] in {"en", "ta", "hi"}
        assert q["split"] in {"dev", "test"}
        if not q["should_abstain"]:
            assert q["expected_doc_numbers"]
            assert q["expected_pages"]


def test_bootstrap_ci_and_latency_stats():
    ci = rb.bootstrap_ci([1.0, 0.0, 1.0, 1.0], n_resamples=1000, seed=7)
    assert ci["n"] == 4
    assert 0.0 <= ci["ci_low"] <= ci["mean"] <= ci["ci_high"] <= 1.0
    assert math.isclose(ci["mean"], 0.75, rel_tol=1e-6)

    empty_ci = rb.bootstrap_ci([])
    assert empty_ci["mean"] is None

    ls = rb.latency_stats([10.0, 20.0, 30.0, 40.0, 100.0])
    assert ls["median_ms"] == 30.0
    assert ls["p95_ms"] >= ls["median_ms"]
    assert ls["n"] == 5


def test_strict_page_citation_matching():
    retrieved_wrong_page = [
        {"doc_number": "G.O. (Ms) No. 412", "page_number": 1},
        {"doc_number": "G.O. (Ms) No. 412", "page_number": 2},
    ]
    hits = rb.compute_doc_and_page_hits(retrieved_wrong_page, ["G.O. (Ms) No. 412"], [2])
    assert hits["doc_rank"] == 1
    assert hits["doc_hit_at_1"] == 1.0
    # Strict page check: rank 1 has page 1, expected page is 2 -> page_hit_at_1 MUST be 0
    assert hits["page_rank"] == 2
    assert hits["page_hit_at_1"] == 0.0
    assert hits["page_hit_at_3"] == 1.0


def test_superseded_leakage_helper():
    status_map = {"G.O. (Ms) No. 169": "superseded", "G.O. (Ms) No. 412": "active"}
    res_leak = rb.check_superseded_leakage(
        [{"doc_number": "G.O. (Ms) No. 169"}, {"doc_number": "G.O. (Ms) No. 412"}],
        status_map,
    )
    assert res_leak["superseded_at_1"] == 1.0
    assert res_leak["superseded_in_top3"] == 1.0

    res_clean = rb.check_superseded_leakage(
        [{"doc_number": "G.O. (Ms) No. 412"}],
        status_map,
    )
    assert res_clean["superseded_at_1"] == 0.0
    assert res_clean["superseded_in_top3"] == 0.0


def test_saved_phase1_metrics_and_admin_endpoint():
    metrics_path = os.path.join(rb.RESULTS_DIR, "phase1_metrics.json")
    assert os.path.exists(metrics_path)
    assert os.path.exists(os.path.join(rb.RESULTS_DIR, "phase1_per_query.csv"))
    assert os.path.exists(os.path.join(rb.RESULTS_DIR, "phase1_stdout.txt"))

    from app.models.user import User
    admin_user = User(id="test-admin", email="admin@test.local", hashed_password="x", full_name="Admin", role="admin")
    resp = get_latest_evaluation_metrics(admin_user)
    assert resp["available"] is True
    assert resp["metadata"]["n_queries"] in (80, 105)
    assert resp["metadata"]["n_dev"] == 60
    assert resp["metadata"]["n_test"] == 20
    assert resp["baseline_llm_metrics"]["hallucination_rate"] is None

    for cfg in ("dense_only", "version_filter_only", "glossary_only", "full_pipeline"):
        for split in ("all", "dev", "test"):
            p1 = resp["retrieval"][cfg][split]["precision_at_1"]
            assert 0.0 <= p1["ci_low"] <= p1["mean"] <= p1["ci_high"] <= 1.0
