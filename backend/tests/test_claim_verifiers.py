import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.services.reasoning.nli_verifier import (
    BaseClaimVerifier,
    CosineClaimVerifier,
    HybridClaimVerifier,
    NLIVerifier,
    NeuralNLIVerifier,
    VerifiedClaimResult,
    get_claim_verifier,
)
from app.services.vector_store.chroma_service import VectorSearchResult


def _make_passage(content: str, doc_number: str = "DOC-1", page: int = 1) -> VectorSearchResult:
    return VectorSearchResult(
        chunk_id="c1",
        document_id="doc-1",
        doc_number=doc_number,
        scheme_code="TEST",
        scheme_title="Test Scheme",
        page_number=page,
        content=content,
        score=0.9,
        effective_date="2025-01-01",
        status="active",
        source_url="https://example.gov.in",
    )


class _StubNLIVerifier(NeuralNLIVerifier):
    def __init__(self, probs_map, entail_cutoff=0.5, contra_cutoff=0.5):
        super().__init__(entail_cutoff=entail_cutoff, contra_cutoff=contra_cutoff)
        self._probs_map = probs_map

    def score_pair(self, premise: str, hypothesis: str):
        return self._probs_map[hypothesis]


def test_verifier_factory_and_backwards_compat():
    assert NLIVerifier is CosineClaimVerifier
    assert isinstance(get_claim_verifier("cosine"), CosineClaimVerifier)
    assert isinstance(get_claim_verifier("nli"), NeuralNLIVerifier)
    assert isinstance(get_claim_verifier("hybrid"), HybridClaimVerifier)
    for mode in ("cosine", "nli", "hybrid"):
        assert isinstance(get_claim_verifier(mode), BaseClaimVerifier)


def test_nli_strict_label_mapping():
    v = NeuralNLIVerifier(entail_cutoff=0.50, contra_cutoff=0.50)
    lbl, conf = v.map_probs_to_label({"entailment": 0.80, "neutral": 0.15, "contradiction": 0.05})
    assert lbl == "supported" and abs(conf - 0.80) < 1e-6

    lbl, conf = v.map_probs_to_label({"entailment": 0.10, "neutral": 0.15, "contradiction": 0.75})
    assert lbl == "contradicted" and abs(conf - 0.75) < 1e-6

    lbl, conf = v.map_probs_to_label({"entailment": 0.35, "neutral": 0.45, "contradiction": 0.20})
    assert lbl == "unsupported" and conf >= 0.45

    # Exact tie between contradiction and entailment above cutoff -> contradicted
    lbl, _ = v.map_probs_to_label({"entailment": 0.50, "neutral": 0.0, "contradiction": 0.50})
    assert lbl == "contradicted"


def test_hybrid_numeric_mismatch_guardrail():
    passage = _make_passage("Eligible students receive Rs. 1000 per month directly into their bank account.")
    stub_nli = _StubNLIVerifier(
        {
            "Students receive Rs. 1000 per month.": {"entailment": 0.91, "neutral": 0.06, "contradiction": 0.03},
            "Students receive Rs. 2500 per month.": {"entailment": 0.88, "neutral": 0.07, "contradiction": 0.05},
            "Students are strictly ineligible for any stipend.": {"entailment": 0.04, "neutral": 0.06, "contradiction": 0.90},
        }
    )
    hybrid = HybridClaimVerifier(nli_verifier=stub_nli)
    res = hybrid.verify_claims(
        [
            "Students receive Rs. 1000 per month.",
            "Students receive Rs. 2500 per month.",
            "Students are strictly ineligible for any stipend.",
        ],
        [passage],
    )
    assert all(isinstance(r, VerifiedClaimResult) for r in res)
    assert res[0].status == "supported"
    # Phantom/altered number 2500 is downgraded from supported -> unsupported
    assert res[1].status == "unsupported"
    assert res[1].confidence <= 0.45
    assert res[2].status == "contradicted"


def test_empty_passages_returns_unsupported():
    stub_nli = _StubNLIVerifier({})
    res = stub_nli.verify_claims(["Any claim"], [])
    assert len(res) == 1 and res[0].status == "unsupported" and res[0].confidence == 0.0
