import os
import sys
import json
import pytest

# Ensure backend is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
os.environ.setdefault("SECRET_KEY", "test-all-modules-ephemeral-key-not-for-prod")

from app.main import app
from app.db.session import SessionLocal
from app.models.scheme import Scheme
from app.models.document import GovernmentDocument
from app.models.eligibility import EligibilityRule
from app.models.contradiction import Contradiction
from app.services.vector_store.chroma_service import ChromaVectorService
from app.services.reasoning.claim_extractor import ClaimExtractor
from app.services.reasoning.nli_verifier import NLIVerifier
from app.services.reasoning.eligibility_engine import DeterministicEligibilityEngine
from app.services.reasoning.abstention import AbstentionEngine
from app.services.multilingual.language_detector import LanguageDetector
from app.services.multilingual.translation import CrossLingualService

# 1. Test Ingestion & Database Presence
def test_schemes_and_documents_loaded():
    db = SessionLocal()
    schemes = db.query(Scheme).all()
    assert len(schemes) >= 6, "Expected at least 6 pilot schemes"
    
    docs = db.query(GovernmentDocument).all()
    assert len(docs) >= 8, "Expected at least 8 authentic government documents"
    
    # Verify CMCHIS superseding relationship
    cmchis_scheme = db.query(Scheme).filter(Scheme.code == "TN_CMCHIS").first()
    assert cmchis_scheme is not None
    old_doc = db.query(GovernmentDocument).filter(
        GovernmentDocument.scheme_id == cmchis_scheme.id,
        GovernmentDocument.document_number == "G.O. (Ms) No. 169"
    ).first()
    assert old_doc.status == "superseded"
    assert old_doc.superseded_by_id is not None
    db.close()

# 2. Test Multilingual Language Detection & Cross-Lingual Expansion
def test_language_detection_and_expansion():
    ta_query = "புதுமைப் பெண் திட்டத்தில் மாணவிகளுக்கு எவ்வளவு உதவித்தொகை?"
    en_query = "What is the monthly stipend for Pudhumai Penn scheme?"
    hi_query = "पीएम किसान योजना की राशि कितनी है?"

    assert LanguageDetector.detect_language(ta_query) == "ta"
    assert LanguageDetector.detect_language(en_query) == "en"
    assert LanguageDetector.detect_language(hi_query) == "hi"

    expanded_ta = CrossLingualService.expand_cross_lingual_query(ta_query, "ta")
    assert "Pudhumai Penn" in expanded_ta
    assert "financial assistance stipend" in expanded_ta

# 3. Test Cross-Lingual Vector Retrieval
def test_cross_lingual_retrieval():
    vs = ChromaVectorService()
    # Query in Tamil should retrieve Pudhumai Penn G.O.
    ta_query = "புதுமைப் பெண் திட்டத்தின் உதவித்தொகை மற்றும் தகுதி என்ன?"
    expanded = CrossLingualService.expand_cross_lingual_query(ta_query, "ta")
    results = vs.search(expanded, top_k=3, prefer_active=True)
    
    assert len(results) > 0
    top_doc_numbers = [r.doc_number for r in results]
    assert any("G.O. (Ms) No." in d for d in top_doc_numbers)

# 4. Test Deterministic Eligibility Reasoning Engine
def test_eligibility_engine_rules():
    db = SessionLocal()
    pudhumai_scheme = db.query(Scheme).filter(Scheme.code == "TN_PUDHUMAI_PENN").first()
    rules = db.query(EligibilityRule).filter(EligibilityRule.scheme_id == pudhumai_scheme.id).all()

    # Case A: Fully eligible girl student from government school
    eligible_profile = {
        "gender": "Female",
        "school_type": "Government School (Class 6-12)",
        "enrolled_in_higher_education": True
    }
    result_a = DeterministicEligibilityEngine.evaluate_scheme(
        scheme_code="TN_PUDHUMAI_PENN",
        scheme_title="Pudhumai Penn",
        rules=rules,
        user_profile=eligible_profile
    )
    assert result_a.verdict == "ELIGIBLE"

    # Case B: Ineligible (male student)
    ineligible_profile = {
        "gender": "Male",
        "school_type": "Government School (Class 6-12)",
        "enrolled_in_higher_education": True
    }
    result_b = DeterministicEligibilityEngine.evaluate_scheme(
        scheme_code="TN_PUDHUMAI_PENN",
        scheme_title="Pudhumai Penn",
        rules=rules,
        user_profile=ineligible_profile
    )
    assert result_b.verdict == "INELIGIBLE"
    assert any("Gender Criterion violated" in result_b.summary_explanation for _ in [1])

    # Case C: Insufficient info
    partial_profile = {
        "gender": "Female"
    }
    result_c = DeterministicEligibilityEngine.evaluate_scheme(
        scheme_code="TN_PUDHUMAI_PENN",
        scheme_title="Pudhumai Penn",
        rules=rules,
        user_profile=partial_profile
    )
    assert result_c.verdict == "POTENTIALLY_ELIGIBLE"
    db.close()

# 5. Test Claim-Level Evidence Verification
def test_claim_level_verification():
    vs = ChromaVectorService()
    verifier = NLIVerifier()
    
    passages = vs.search("Pudhumai Penn stipend Rs 1000", top_k=2)
    assert len(passages) > 0

    # True claim supported by G.O. 12
    true_claim = "Eligible girl students receive a monthly financial stipend of Rs. 1,000."
    verified_true = verifier.verify_claims([true_claim], passages)
    assert verified_true[0].status == "supported"
    assert verified_true[0].source_page is not None

    # False claim unsupported or contradicted
    false_claim = "Private school students receive a monthly stipend of Rs. 25,000."
    verified_false = verifier.verify_claims([false_claim], passages)
    assert verified_false[0].status in ["unsupported", "contradicted"]

# 6. Test Contradiction Detection Module
def test_contradiction_detection():
    db = SessionLocal()
    contras = db.query(Contradiction).all()
    assert len(contras) >= 2, "Expected verified contradictions for CMCHIS income and benefit changes"
    
    cmchis_contra = contras[0]
    assert "income_ceiling" in cmchis_contra.topic or "coverage" in cmchis_contra.topic
    assert cmchis_contra.resolution_status == "resolved_by_effective_date"
    db.close()

# 7. Test FastAPI Endpoints directly with dependency injection
def test_api_endpoints():
    db = SessionLocal()
    from app.api.v1.schemes import list_schemes, get_scheme_by_code
    from app.api.v1.contradictions import list_all_contradictions
    from app.api.v1.eligibility import evaluate_eligibility
    from app.schemas.eligibility import EligibilityCheckRequest
    from app.api.v1.chat import send_message
    from app.schemas.chat import ChatRequest
    from app.api.v1.admin import get_system_stats

    # 1. Schemes list
    schemes = list_schemes(None, None, None, 50, 0, db)
    assert len(schemes) >= 6

    # 2. Scheme detail
    detail = get_scheme_by_code("TN_PUDHUMAI_PENN", db)
    assert len(detail.documents) >= 2
    assert len(detail.eligibility_rules) >= 3

    # 3. Contradictions
    contras = list_all_contradictions(db)
    assert len(contras) >= 2

    # 4. Eligibility Evaluation
    eval_req = EligibilityCheckRequest(
        scheme_code="TN_PUDHUMAI_PENN",
        user_profile={
            "gender": "Female",
            "school_type": "Government School (Class 6-12)",
            "enrolled_in_higher_education": True
        },
        preferred_language="en"
    )
    eval_res = evaluate_eligibility(eval_req, db, None)
    assert eval_res.verdict == "ELIGIBLE"

    # 5. Chat assistant API
    chat_req = ChatRequest(
        query="What is the monthly stipend for Pudhumai Penn scheme?",
        preferred_language="en",
        scheme_filter="TN_PUDHUMAI_PENN"
    )
    chat_res = send_message(chat_req, db, None)
    assert len(chat_res.response_text) > 30
    assert len(chat_res.verified_claims) > 0
    assert len(chat_res.citations) > 0

    # 6. Admin Stats API (with admin user dependency)
    from app.models.user import User
    admin_user = User(id="test-admin", email="admin@test.local", hashed_password="x", full_name="Admin", role="admin")
    stats = get_system_stats(db, admin_user)
    assert stats["knowledge_base"]["total_schemes"] >= 6
    db.close()


if __name__ == "__main__":
    print("\n--- RUNNING TEST 1: Schemes and Documents Loaded ---")
    test_schemes_and_documents_loaded()
    print("PASS: Database verified.")

    print("\n--- RUNNING TEST 2: Language Detection and Expansion ---")
    test_language_detection_and_expansion()
    print("PASS: Multilingual pipeline verified.")

    print("\n--- RUNNING TEST 3: Cross-Lingual Retrieval ---")
    test_cross_lingual_retrieval()
    print("PASS: Cross-lingual retrieval verified.")

    print("\n--- RUNNING TEST 4: Eligibility Reasoning Engine ---")
    test_eligibility_engine_rules()
    print("PASS: Deterministic eligibility engine verified.")

    print("\n--- RUNNING TEST 5: Claim Verification Engine ---")
    test_claim_level_verification()
    print("PASS: Claim verification verified.")

    print("\n--- RUNNING TEST 6: Contradiction Detection ---")
    test_contradiction_detection()
    print("PASS: Contradictions verified.")

    print("\n--- RUNNING TEST 7: FastAPI Endpoints ---")
    test_api_endpoints()
    print("PASS: All FastAPI endpoints verified.")

    print("\n==========================================")
    print(" ALL 7 BACKEND TEST SUITES PASSED (100%)! ")
    print("==========================================\n")
