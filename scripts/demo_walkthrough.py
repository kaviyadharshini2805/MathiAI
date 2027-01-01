import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.db.session import SessionLocal
from app.services.chat_service import ChatService
from app.api.v1.eligibility import evaluate_eligibility
from app.schemas.eligibility import EligibilityCheckRequest
from app.api.v1.contradictions import list_all_contradictions
from app.api.v1.admin import get_system_stats

def main():
    db = SessionLocal()
    chat_service = ChatService()

    print("\n" + "="*85)
    print("LIVE DEMO: EVIDENCE-GROUNDED MULTILINGUAL AI ASSISTANT FOR GOVERNMENT SCHEMES")
    print("="*85)

    # 1. Cross-Lingual Tamil Inquiry
    print("\n[STEP 1: CROSS-LINGUAL QUERY IN TAMIL]")
    ta_query = "புதுமைப் பெண் திட்டத்தின் கல்வி உதவித்தொகை எவ்வளவு மற்றும் யார் தகுதியுடையவர்கள்?"
    print(f"Citizen Query (Tamil): \"{ta_query}\"")
    t0 = time.time()
    res1 = chat_service.process_query(db, query=ta_query, preferred_language="ta")
    dt1 = (time.time() - t0) * 1000
    print(f"-> Detected Language: {res1.detected_language} | Response Latency: {dt1:.1f}ms")
    print(f"-> Synthesized Response (Tamil):\n{res1.response_text}\n")
    print(f"-> Verified Factual Claims ({len(res1.verified_claims)}):")
    for idx, c in enumerate(res1.verified_claims[:3]):
        print(f"   [{idx+1}] [{c.status.upper()}] (Conf: {c.confidence:.2f}) {c.claim_text}")
        if c.source_doc_number:
            print(f"       Source: {c.source_doc_number} (Page {c.source_page})")

    # 2. English Inquiry with Document Citations
    print("\n" + "-"*85)
    print("[STEP 2: ENGLISH INQUIRY WITH EXACT PAGE-LEVEL CITATIONS]")
    en_query = "What is the annual financial assistance under PM-KISAN and who is excluded?"
    print(f"Citizen Query (English): \"{en_query}\"")
    res2 = chat_service.process_query(db, query=en_query, preferred_language="en")
    print(f"-> Response:\n{res2.response_text}\n")
    print("-> Page-Level Government Citations:")
    for cit in res2.citations[:2]:
        print(f"   * Order: {cit['doc_number']} | Page: {cit['page_number']} | Effective: {cit['effective_date']}")
        print(f"     Excerpt: \"{cit['excerpt'][:120]}...\"")

    # 3. Deterministic Eligibility Checker
    print("\n" + "-"*85)
    print("[STEP 3: DETERMINISTIC 3-VALUED ELIGIBILITY REASONING]")
    eval_req_eligible = EligibilityCheckRequest(
        scheme_code="TN_PUDHUMAI_PENN",
        user_profile={
            "gender": "Female",
            "school_type": "Government School (Class 6-12)",
            "enrolled_in_higher_education": True
        },
        preferred_language="en"
    )
    res3 = evaluate_eligibility(eval_req_eligible, db, None)
    print(f"Applicant Profile A (Female, Govt School 6-12, Higher Ed Enrolled):")
    print(f"-> Verdict: [{res3.verdict}]")
    print(f"-> Summary: {res3.summary_explanation}")
    print("-> Transparent Criteria Breakdown:")
    for cond in res3.conditions:
        print(f"   * {cond.rule_name}: [{cond.status}] | Condition: {cond.required_condition} | Source: {cond.source_doc_no} (Pg {cond.source_page})")

    # Ineligible Case
    eval_req_ineligible = EligibilityCheckRequest(
        scheme_code="TN_PUDHUMAI_PENN",
        user_profile={
            "gender": "Male",
            "school_type": "Government School (Class 6-12)",
            "enrolled_in_higher_education": True
        },
        preferred_language="en"
    )
    res3_b = evaluate_eligibility(eval_req_ineligible, db, None)
    print(f"\nApplicant Profile B (Male, Govt School 6-12):")
    print(f"-> Verdict: [{res3_b.verdict}]")
    print(f"-> Summary: {res3_b.summary_explanation}")

    # 4. Cross-Document Contradiction Detection
    print("\n" + "-"*85)
    print("[STEP 4: CROSS-DOCUMENT CONTRADICTION DETECTION & RESOLUTION]")
    contras = list_all_contradictions(db)
    print(f"Total Detected Policy Inconsistencies: {len(contras)}")
    for c in contras[:1]:
        print(f"Topic: {c.topic} ({c.scheme_title})")
        print(f"-> Active Order:      {c.primary_doc_number} (Pg {c.primary_page})")
        print(f"   Passage: \"{c.primary_passage}\"")
        print(f"-> Superseded Order:  {c.conflicting_doc_number} (Pg {c.conflicting_page})")
        print(f"   Passage: \"{c.conflicting_passage}\"")
        print(f"-> Status: {c.resolution_status.upper()}")
        print(f"   Explanation: {c.resolution_explanation}")

    # 5. Evidence-Aware Abstention
    print("\n" + "-"*85)
    print("[STEP 5: EVIDENCE-AWARE CALIBRATED ABSTENTION]")
    ood_query = "What is the subsidy for purchasing electric flying cars in Tamil Nadu?"
    print(f"Out-of-Domain Query: \"{ood_query}\"")
    res5 = chat_service.process_query(db, query=ood_query, preferred_language="en")
    print(f"-> Should Abstain: {res5.is_abstained}")
    print(f"-> Reason: {res5.abstention_reason}")
    print(f"-> System Response:\n{res5.response_text}")

    # 6. Admin Knowledge Governance Metrics
    print("\n" + "-"*85)
    print("[STEP 6: ADMIN KNOWLEDGE GOVERNANCE STATS]")
    stats = get_system_stats(db)
    kb = stats["knowledge_base"]
    act = stats["system_activity"]
    print(f"• Total Schemes: {kb['total_schemes']} | Total G.O. Documents: {kb['total_documents']} (Active: {kb['active_documents']}, Superseded: {kb['superseded_documents']})")
    print(f"• Vector Chunks: {kb['total_indexed_chunks']} | Structured Rules: {kb['total_structured_rules']} | Contradictions: {kb['detected_contradictions']}")
    print(f"• Claims Verified: {act['total_claims_verified']} (Supported: {act['claims_breakdown']['supported']}, Contradicted: {act['claims_breakdown']['contradicted']}, Unsupported: {act['claims_breakdown']['unsupported']})")
    print("="*85 + "\n")

    db.close()

if __name__ == "__main__":
    main()
