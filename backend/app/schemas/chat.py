from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(None, max_length=64)
    preferred_language: Optional[Literal["ta", "en", "hi"]] = None
    scheme_filter: Optional[str] = Field(None, max_length=64, pattern=r"^[A-Z0-9_]+$")

    @field_validator("query")
    @classmethod
    def _strip_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Query must not be empty or whitespace only.")
        return cleaned

    @field_validator("scheme_filter", mode="before")
    @classmethod
    def _empty_filter_to_none(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

class ClaimResponse(BaseModel):
    claim_text: str
    status: str  # "supported", "partially_supported", "contradicted", "unsupported"
    confidence: float
    source_doc_number: Optional[str] = None
    source_page: Optional[int] = None
    evidence_excerpt: Optional[str] = None

class CitationResponse(BaseModel):
    document_id: str
    doc_number: str
    scheme_title: str
    page_number: int
    effective_date: str
    source_url: str
    excerpt: str
    amendment_note: Optional[str] = None

class ChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    response_text: str
    detected_language: str
    response_language: str
    is_abstained: bool
    abstention_reason: Optional[str] = None
    verified_claims: List[ClaimResponse]
    citations: List[CitationResponse]
