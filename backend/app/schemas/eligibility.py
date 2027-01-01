from typing import List, Optional, Dict, Any
from pydantic import BaseModel

class EligibilityCheckRequest(BaseModel):
    scheme_code: str
    user_profile: Dict[str, Any]
    preferred_language: Optional[str] = "en"

class ConditionResultSchema(BaseModel):
    rule_name: str
    attribute_name: str
    status: str  # "SATISFIED", "UNSATISFIED", "UNKNOWN"
    user_value: Any
    required_condition: str
    explanation: str
    source_doc_no: Optional[str] = None
    source_page: Optional[int] = None
    clause_ref: Optional[str] = None
    is_mandatory: bool

class EligibilityCheckResponse(BaseModel):
    scheme_code: str
    scheme_title: str
    verdict: str  # "ELIGIBLE", "POTENTIALLY_ELIGIBLE", "INELIGIBLE", "INSUFFICIENT_INFORMATION"
    conditions: List[ConditionResultSchema]
    summary_explanation: str
    disclaimer: str
