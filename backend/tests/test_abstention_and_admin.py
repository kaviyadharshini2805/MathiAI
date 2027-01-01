import os
import sys
import json
import pytest
from fastapi import HTTPException

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
EVAL_DIR = os.path.join(ROOT_DIR, "evaluation")
for p in (BACKEND_DIR, EVAL_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.api.deps import require_admin_user
from app.api.v1.admin import get_latest_evaluation_metrics, get_system_stats
from app.config import settings
from app.models.user import User
from app.services.reasoning.abstention import AbstentionEngine
from app.services.vector_store.chroma_service import VectorSearchResult
import run_phase2_abstention as rpa


def _dummy_passage(score: float) -> VectorSearchResult:
    return VectorSearchResult(
        chunk_id="c1",
        document_id="d1",
        doc_number="G.O. (Ms) No. 12",
        scheme_code="TN_PUDHUMAI_PENN",
        scheme_title="Pudhumai Penn",
        page_number=1,
        content="Monthly stipend Rs. 1,000.",
        score=score,
        effective_date="2022-09-05",
        status="active",
        source_url="https://example.gov.in",
    )


def test_configurable_abstention_threshold_and_bilingual_message(monkeypatch):
    monkeypatch.setattr(settings, "ABSTENTION_MIN_SIMILARITY", 0.55)
    assert AbstentionEngine.get_min_similarity() == 0.55

    # Score 0.48 is below 0.55 -> abstain, with both EN and TA refusal messages
    dec = AbstentionEngine.evaluate_abstention(
        "random welfare question",
        [_dummy_passage(0.48)],
        use_keyword_gate=False,
    )
    assert dec.should_abstain is True
    assert dec.reason == "LOW_RETRIEVAL_CONFIDENCE"
    assert dec.abstention_message_en and len(dec.abstention_message_en) > 20
    assert dec.abstention_message_ta and len(dec.abstention_message_ta) > 20

    # Lower threshold to 0.40 -> same passage passes
    monkeypatch.setattr(settings, "ABSTENTION_MIN_SIMILARITY", 0.40)
    dec2 = AbstentionEngine.evaluate_abstention(
        "random welfare question",
        [_dummy_passage(0.48)],
        use_keyword_gate=False,
    )
    assert dec2.should_abstain is False

    # Keyword gate off ignores OOD_KEYWORDS; on triggers OUT_OF_DOMAIN_QUERY
    dec_no_kw = AbstentionEngine.evaluate_abstention(
        "flying cars subsidy",
        [_dummy_passage(0.80)],
        use_keyword_gate=False,
    )
    assert dec_no_kw.should_abstain is False
    dec_kw = AbstentionEngine.evaluate_abstention(
        "flying cars subsidy",
        [_dummy_passage(0.80)],
        use_keyword_gate=True,
    )
    assert dec_kw.should_abstain is True
    assert dec_kw.reason == "OUT_OF_DOMAIN_QUERY"


def test_admin_auth_enforcement():
    # Unauthenticated -> 401
    with pytest.raises(HTTPException) as exc1:
        require_admin_user(None)
    assert exc1.value.status_code == 401

    # Citizen role -> 403
    citizen = User(id="u1", email="c@test.local", hashed_password="x", full_name="Citizen", role="citizen")
    with pytest.raises(HTTPException) as exc2:
        require_admin_user(citizen)
    assert exc2.value.status_code == 403

    # Admin role -> passes
    admin = User(id="u2", email="a@test.local", hashed_password="x", full_name="Admin", role="admin")
    assert require_admin_user(admin) is admin

    # Admin endpoints depend on require_admin_user in FastAPI signature
    import inspect
    for fn in (get_system_stats, get_latest_evaluation_metrics):
        sig = inspect.signature(fn)
        assert "current_user" in sig.parameters
        assert sig.parameters["current_user"].default.dependency is require_admin_user


def test_abstention_metrics_and_threshold_selection():
    y_true = [1, 1, 1, 0, 0, 0]
    y_pred = [1, 1, 0, 1, 0, 0]
    m = rpa.compute_abstention_metrics(y_true, y_pred)
    assert m["n_in_scope"] == 3
    assert m["n_ood"] == 3
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (2, 1, 1, 2)
    assert abs(m["precision"]["value"] - (2 / 3)) < 1e-3
    assert abs(m["recall"]["value"] - (2 / 3)) < 1e-3
    assert abs(m["false_abstention_rate"]["value"] - (1 / 3)) < 1e-3
    assert 0.0 <= m["f1"]["ci_low"] <= m["f1"]["value"] <= m["f1"]["ci_high"] <= 1.0

    # Separable scores: OOD low, in-scope high -> F1 == 1.0
    scores = [0.1, 0.2, 0.3, 0.7, 0.8, 0.9]
    best_t, best_f1 = rpa.select_best_f1_threshold(scores, y_true)
    assert best_f1 == 1.0
    assert 0.3 < best_t <= 0.7

    # Stratified 5-fold preserves total count and zero overlap per fold
    labels = [1] * 10 + [0] * 15
    folds = rpa.stratified_kfold_indices(labels, n_folds=5, seed=42)
    assert len(folds) == 5
    seen_val = []
    for tr, va in folds:
        assert not set(tr).intersection(set(va))
        assert sum(labels[i] for i in va) == 2
        seen_val.extend(va)
    assert sorted(seen_val) == list(range(len(labels)))


def test_phase2_saved_artifacts_if_present():
    ret_p = os.path.join(ROOT_DIR, "evaluation", "results", "phase2_retrieval_metrics.json")
    abs_p = os.path.join(ROOT_DIR, "evaluation", "results", "phase2_abstention_metrics.json")
    if not (os.path.exists(ret_p) and os.path.exists(abs_p)):
        pytest.skip("Phase 2 evaluation outputs not generated yet")

    ret = json.load(open(ret_p, encoding="utf-8"))
    assert ret["metadata"]["excluded_ids"] == ["Q26_TA", "Q2_TA"]
    assert ret["metadata"]["live_chroma_untouched"] is True
    assert ret["dev_winner"]["config"] in ret["configs"]

    ab = json.load(open(abs_p, encoding="utf-8"))
    assert ab["metadata"]["n_ood"] == 40
    assert ab["metadata"]["n_in_scope"] == 65
    for gate in ("cosine_only", "keyword_only", "reranker_only", "combined_cosine_reranker", "combined_with_keyword_gate"):
        assert gate in ab["cv_5fold_results"]
        assert gate in ab["test_sanity_check_results"]
