from typing import List, Optional
from datetime import date
from pydantic import BaseModel

class DocumentBrief(BaseModel):
    id: str
    title: str
    document_number: str
    version: str
    publication_date: str
    effective_date: str
    status: str
    source_url: str
    authority_issuer: str
    total_pages: int

    class Config:
        from_attributes = True

class RuleBrief(BaseModel):
    id: str
    rule_name: str
    rule_category: str
    attribute_name: str
    operator: str
    target_value: str
    is_mandatory: bool
    explanation_en: str
    explanation_ta: str
    source_page: int
    clause_reference: Optional[str] = None

    class Config:
        from_attributes = True

class SchemeResponse(BaseModel):
    id: str
    code: str
    title_en: str
    title_ta: str
    title_hi: Optional[str] = None
    description_en: str
    description_ta: str
    category: str
    jurisdiction: str
    department: str
    official_portal_url: str
    benefit_summary_en: str
    benefit_summary_ta: str
    application_mode: str
    is_active: bool

    class Config:
        from_attributes = True

class SchemeDetailResponse(SchemeResponse):
    documents: List[DocumentBrief]
    eligibility_rules: List[RuleBrief]
