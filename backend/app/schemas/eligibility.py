from typing import List, Literal, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator

class EligibilityCheckRequest(BaseModel):
    scheme_code: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Z0-9_]+$")
    user_profile: Dict[str, Any] = Field(default_factory=dict)
    preferred_language: Optional[Literal["ta", "en", "hi"]] = "en"

    @field_validator("user_profile")
    @classmethod
    def _bound_profile(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if len(v) > 40:
            raise ValueError("Too many profile attributes (max 40).")
        for k, val in v.items():
            if len(str(k)) > 64:
                raise ValueError("Profile attribute name exceeds 64 characters.")
            if isinstance(val, str) and len(val) > 256:
                raise ValueError(f"Profile value for '{k}' exceeds 256 characters.")
        return v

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
