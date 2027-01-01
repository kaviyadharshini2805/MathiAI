import json
import os
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_db, require_admin_user
from app.models.scheme import Scheme
from app.models.document import GovernmentDocument, DocumentChunk
from app.models.contradiction import Contradiction
from app.models.conversation import Conversation, ChatMessage, VerifiedClaim
from app.models.eligibility import EligibilityRule, EligibilityAssessment
from app.models.user import User

router = APIRouter(prefix="/admin", tags=["Admin Governance & System Inspection"])

@router.get("/stats")
def get_system_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_user),
):
    total_schemes = db.query(Scheme).count()
    total_docs = db.query(GovernmentDocument).count()
    active_docs = db.query(GovernmentDocument).filter(GovernmentDocument.status.in_(["active", "ACTIVE", "active_superseding", "ACTIVE_AMENDMENT"])).count()
    superseded_docs = db.query(GovernmentDocument).filter(GovernmentDocument.status.in_(["superseded", "SUPERSEDED", "superseded_in_part"])).count()
    total_chunks = db.query(DocumentChunk).count()
    total_rules = db.query(EligibilityRule).count()
    total_contradictions = db.query(Contradiction).count()
    total_assessments = db.query(EligibilityAssessment).count()
    total_conversations = db.query(Conversation).count()
    total_claims = db.query(VerifiedClaim).count()
    
    # Claim verification status breakdown
    supported_claims = db.query(VerifiedClaim).filter(VerifiedClaim.verification_status == "supported").count()
    contradicted_claims = db.query(VerifiedClaim).filter(VerifiedClaim.verification_status == "contradicted").count()
    unsupported_claims = db.query(VerifiedClaim).filter(VerifiedClaim.verification_status == "unsupported").count()

    return {
        "knowledge_base": {
            "total_schemes": total_schemes,
            "total_documents": total_docs,
            "active_documents": active_docs,
            "superseded_documents": superseded_docs,
            "total_indexed_chunks": total_chunks,
            "total_structured_rules": total_rules,
            "detected_contradictions": total_contradictions
        },
        "system_activity": {
            "total_conversations": total_conversations,
            "eligibility_assessments_run": total_assessments,
            "total_claims_verified": total_claims,
            "claims_breakdown": {
                "supported": supported_claims,
                "contradicted": contradicted_claims,
                "unsupported": unsupported_claims
            }
        }
    }


@router.get("/evaluation")
def get_latest_evaluation_metrics(
    current_user: User = Depends(require_admin_user),
):
    """Returns measured metrics from evaluation/results/phase1_metrics.json, if present."""
    metrics_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "evaluation", "results", "phase1_metrics.json")
    )
    if not os.path.exists(metrics_path):
        return {
            "available": False,
            "note": "No saved benchmark output found. Run python -u evaluation/run_benchmark.py."
        }
    with open(metrics_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {"available": True, **data}
