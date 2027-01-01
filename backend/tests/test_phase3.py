import csv
import json
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import pytest
from app.config import settings
from app.db.session import SessionLocal
from app.models.eligibility import EligibilityRule
from app.models.scheme import Scheme
from app.services.reasoning.abstention import AbstentionEngine
from app.services.reasoning.eligibility_engine import DeterministicEligibilityEngine
from app.services.vector_store.embedder import format_e5_passages, format_e5_query, is_e5_model


def test_e5_prefix_formatting():
    assert is_e5_model("intfloat/multilingual-e5-small") is True
    assert is_e5_model("sentence-transformers/all-MiniLM-L6-v2") is False

    assert format_e5_query("hello", "intfloat/multilingual-e5-small") == "query: hello"
    assert format_e5_query("query: hello", "intfloat/multilingual-e5-small") == "query: hello"
    assert format_e5_query("hello", "all-MiniLM-L6-v2") == "hello"

    assert format_e5_passages(["doc 1", "passage: doc 2"], "intfloat/multilingual-e5-small") == [
        "passage: doc 1",
        "passage: doc 2",
    ]
    assert format_e5_passages(["doc 1"], "all-MiniLM-L6-v2") == ["doc 1"]


def test_per_embedder_abstention_thresholds():
    assert AbstentionEngine.get_min_similarity_for_model("sentence-transformers/all-MiniLM-L6-v2") == settings.ABSTENTION_MIN_SIMILARITY_MINILM
    assert AbstentionEngine.get_min_similarity_for_model("intfloat/multilingual-e5-small") == settings.ABSTENTION_MIN_SIMILARITY_E5_SMALL
    assert settings.ABSTENTION_MIN_SIMILARITY_E5_SMALL > settings.ABSTENTION_MIN_SIMILARITY_MINILM


def test_claims_labeled_csv_schema_and_passage_split():
    path = os.path.join(ROOT_DIR, "evaluation", "claims_labeled.csv")
    with open(path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) >= 120
    ta_count = sum(1 for r in rows if r["language"] == "ta")
    assert ta_count >= 30, f"Expected >= 30 Tamil claims, got {ta_count}"

    for r in rows:
        assert r["human_label"] == ""
        assert r["needs_human_label"] == "true"
        assert r["suggested_label"] in {"supported", "unsupported", "contradicted"}
        assert r["split"] in {"dev", "test"}

    dev_pages = {(r["source_doc_number"], r["source_page"]) for r in rows if r["split"] == "dev"}
    test_pages = {(r["source_doc_number"], r["source_page"]) for r in rows if r["split"] == "test"}
    assert not dev_pages.intersection(test_pages), "Source passage leaked across dev/test!"


def test_eligibility_15_clause_grounded_edge_cases():
    path = os.path.join(ROOT_DIR, "data", "evaluation", "eligibility_edge_cases.json")
    cases = json.load(open(path, "r", encoding="utf-8"))["cases"]
    assert len(cases) == 15

    db = SessionLocal()
    mismatches = []
    try:
        for case in cases:
            scheme = db.query(Scheme).filter(Scheme.code == case["scheme_code"]).first()
            rules = db.query(EligibilityRule).filter(EligibilityRule.scheme_id == scheme.id).all()
            res = DeterministicEligibilityEngine.evaluate_scheme(
                scheme_code=scheme.code,
                scheme_title=scheme.title_en,
                rules=rules,
                user_profile=case["profile"],
            )
            used_clauses = sorted({c.clause_ref for c in res.conditions if c.clause_ref})
            for exp_cl in case["expected_clauses"]:
                assert exp_cl in used_clauses, f"{case['case_id']}: missing clause {exp_cl} in {used_clauses}"
            if res.verdict != case["expected_verdict"]:
                mismatches.append(
                    f"{case['case_id']} ({case['scheme_code']}): expected={case['expected_verdict']} "
                    f"got={res.verdict} clauses={used_clauses} basis={case['clause_basis']}"
                )
    finally:
        db.close()

    if mismatches:
        pytest.fail("Possible eligibility engine bug(s) — DO NOT alter expected verdicts:\n" + "\n".join(mismatches))
