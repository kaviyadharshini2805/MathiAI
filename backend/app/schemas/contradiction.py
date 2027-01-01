from typing import Optional
from pydantic import BaseModel

class ContradictionItemResponse(BaseModel):
    id: str
    scheme_code: str
    scheme_title: str
    topic: str
    primary_doc_number: str
    primary_page: int
    primary_passage: str
    conflicting_doc_number: str
    conflicting_page: int
    conflicting_passage: str
    resolution_status: str
    resolution_explanation: Optional[str] = None
