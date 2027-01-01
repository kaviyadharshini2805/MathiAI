import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.models.scheme import Scheme
from app.models.eligibility import EligibilityRule, EligibilityAssessment
from app.models.user import User
from app.schemas.eligibility import EligibilityCheckRequest, EligibilityCheckResponse, ConditionResultSchema
from app.services.reasoning.eligibility_engine import DeterministicEligibilityEngine

router = APIRouter(prefix="/eligibility", tags=["Eligibility Reasoning Engine"])

@router.post("/evaluate", response_model=EligibilityCheckResponse)
def evaluate_eligibility(
    payload: EligibilityCheckRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    scheme = db.query(Scheme).filter(Scheme.code == payload.scheme_code).first()
    if not scheme:
        raise HTTPException(status_code=404, detail=f"Scheme '{payload.scheme_code}' not found")

    rules = db.query(EligibilityRule).filter(EligibilityRule.scheme_id == scheme.id).all()
    
    assessment = DeterministicEligibilityEngine.evaluate_scheme(
        scheme_code=scheme.code,
        scheme_title=scheme.title_en,
        rules=rules,
        user_profile=payload.user_profile,
        lang=payload.preferred_language or "en"
    )

    # Persist assessment record
    rec = EligibilityAssessment(
        user_id=current_user.id if current_user else None,
        scheme_id=scheme.id,
        input_attributes_json=json.dumps(payload.user_profile),
        verdict=assessment.verdict,
        evaluated_conditions_json=json.dumps([c.to_dict() for c in assessment.conditions])
    )
    db.add(rec)
    db.commit()

    return EligibilityCheckResponse(
        scheme_code=assessment.scheme_code,
        scheme_title=assessment.scheme_title,
        verdict=assessment.verdict,
        conditions=[
            ConditionResultSchema(
                rule_name=c.rule_name,
                attribute_name=c.attribute_name,
                status=c.status,
                user_value=c.user_value,
                required_condition=c.required_condition,
                explanation=c.explanation,
                source_doc_no=c.source_doc_no,
                source_page=c.source_page,
                clause_ref=c.clause_ref,
                is_mandatory=c.is_mandatory
            ) for c in assessment.conditions
        ],
        summary_explanation=assessment.summary_explanation,
        disclaimer=assessment.disclaimer
    )
