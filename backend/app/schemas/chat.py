from typing import List, Optional, Dict, Any
from pydantic import BaseModel

class ChatRequest(BaseModel):
    query: str
    conversation_id: Optional[str] = None
    preferred_language: Optional[str] = None  # "ta", "en", "hi"
    scheme_filter: Optional[str] = None       # e.g., "TN_PUDHUMAI_PENN"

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
