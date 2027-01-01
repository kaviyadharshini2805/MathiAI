from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.models.scheme import Scheme
from app.models.contradiction import Contradiction
from app.schemas.contradiction import ContradictionItemResponse

router = APIRouter(prefix="/contradictions", tags=["Contradiction Detection & Policy Conflicts"])

@router.get("", response_model=List[ContradictionItemResponse])
def list_all_contradictions(db: Session = Depends(get_db)):
    contradictions = db.query(Contradiction).all()
    results = []
    for c in contradictions:
        results.append(ContradictionItemResponse(
            id=c.id,
            scheme_code=c.scheme.code if c.scheme else "UNKNOWN",
            scheme_title=c.scheme.title_en if c.scheme else "Unknown Scheme",
            topic=c.topic,
            primary_doc_number=c.primary_doc.document_number if c.primary_doc else "Active G.O.",
            primary_page=c.primary_page,
            primary_passage=c.primary_passage,
            conflicting_doc_number=c.conflicting_doc.document_number if c.conflicting_doc else "Superseded G.O.",
            conflicting_page=c.conflicting_page,
            conflicting_passage=c.conflicting_passage,
            resolution_status=c.resolution_status,
            resolution_explanation=c.resolution_explanation
        ))
    return results

@router.get("/scheme/{scheme_code}", response_model=List[ContradictionItemResponse])
def get_contradictions_by_scheme(scheme_code: str, db: Session = Depends(get_db)):
    scheme = db.query(Scheme).filter(Scheme.code == scheme_code).first()
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")

    contradictions = db.query(Contradiction).filter(Contradiction.scheme_id == scheme.id).all()
    results = []
    for c in contradictions:
        results.append(ContradictionItemResponse(
            id=c.id,
            scheme_code=scheme.code,
            scheme_title=scheme.title_en,
            topic=c.topic,
            primary_doc_number=c.primary_doc.document_number if c.primary_doc else "Active G.O.",
            primary_page=c.primary_page,
            primary_passage=c.primary_passage,
            conflicting_doc_number=c.conflicting_doc.document_number if c.conflicting_doc else "Superseded G.O.",
            conflicting_page=c.conflicting_page,
            conflicting_passage=c.conflicting_passage,
            resolution_status=c.resolution_status,
            resolution_explanation=c.resolution_explanation
        ))
    return results
