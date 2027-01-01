from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db
from app.models.scheme import Scheme
from app.schemas.scheme import DocumentBrief, RuleBrief, SchemeDetailResponse, SchemeResponse

router = APIRouter(prefix="/schemes", tags=["Schemes"])


@router.get("", response_model=List[SchemeResponse])
def list_schemes(
    category: Optional[str] = Query(None, max_length=64, description="Filter by category: education, agriculture, healthcare"),
    jurisdiction: Optional[str] = Query(None, max_length=64, description="Filter: 'Tamil Nadu' or 'Central'"),
    search: Optional[str] = Query(None, max_length=120, description="Keyword search across EN/TA/HI titles & descriptions"),
    limit: int = Query(50, ge=1, le=100, description="Maximum records to return"),
    offset: int = Query(0, ge=0, description="Records to skip for pagination"),
    db: Session = Depends(get_db),
):
    query = db.query(Scheme).filter(Scheme.is_active == True)  # noqa: E712
    if category:
        query = query.filter(Scheme.category == category)
    if jurisdiction:
        query = query.filter(Scheme.jurisdiction == jurisdiction)
    if search and search.strip():
        search_fmt = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Scheme.title_en.ilike(search_fmt),
                Scheme.title_ta.ilike(search_fmt),
                Scheme.title_hi.ilike(search_fmt),
                Scheme.description_en.ilike(search_fmt),
                Scheme.description_ta.ilike(search_fmt),
            )
        )
    return query.order_by(Scheme.code.asc()).offset(offset).limit(limit).all()


@router.get("/{code}", response_model=SchemeDetailResponse)
def get_scheme_by_code(code: str, db: Session = Depends(get_db)):
    scheme = (
        db.query(Scheme)
        .options(
            selectinload(Scheme.documents),
            selectinload(Scheme.eligibility_rules),
        )
        .filter(Scheme.code == code, Scheme.is_active == True)  # noqa: E712
        .first()
    )
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")

    docs = [
        DocumentBrief(
            id=d.id,
            title=d.title,
            document_number=d.document_number,
            version=d.version,
            publication_date=str(d.publication_date),
            effective_date=str(d.effective_date),
            status=d.status,
            source_url=d.source_url,
            authority_issuer=d.authority_issuer,
            total_pages=d.total_pages,
        )
        for d in scheme.documents
    ]

    rules = [
        RuleBrief(
            id=r.id,
            rule_name=r.rule_name,
            rule_category=r.rule_category,
            attribute_name=r.attribute_name,
            operator=r.operator,
            target_value=r.target_value,
            is_mandatory=r.is_mandatory,
            explanation_en=r.explanation_en,
            explanation_ta=r.explanation_ta,
            source_page=r.source_page,
            clause_reference=r.clause_reference,
        )
        for r in scheme.eligibility_rules
    ]

    return SchemeDetailResponse(
        id=scheme.id,
        code=scheme.code,
        title_en=scheme.title_en,
        title_ta=scheme.title_ta,
        title_hi=scheme.title_hi,
        description_en=scheme.description_en,
        description_ta=scheme.description_ta,
        category=scheme.category,
        jurisdiction=scheme.jurisdiction,
        department=scheme.department,
        official_portal_url=scheme.official_portal_url,
        benefit_summary_en=scheme.benefit_summary_en,
        benefit_summary_ta=scheme.benefit_summary_ta,
        application_mode=scheme.application_mode,
        is_active=scheme.is_active,
        documents=docs,
        eligibility_rules=rules,
    )
