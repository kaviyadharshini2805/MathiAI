from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class DocumentBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


class RuleBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


class SchemeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


class SchemeDetailResponse(SchemeResponse):
    documents: List[DocumentBrief]
    eligibility_rules: List[RuleBrief]
