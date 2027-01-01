import uuid
from sqlalchemy import Column, DateTime, Integer, String, Text
from app.db.session import Base
from app.models.utils import utcnow


class ClauseSupersession(Base):
    """
    Maps specific clauses/chunks of an older document that were amended in part
    by clauses/chunks of a newer order, without hiding unaffected clauses.
    """
    __tablename__ = "clause_supersessions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scheme_code = Column(String(64), nullable=False)
    old_doc_number = Column(String(128), nullable=False)
    old_page_number = Column(Integer, nullable=False)
    old_chunk_id = Column(String(36), nullable=False, index=True)
    old_clause_ref = Column(String(128), nullable=False)
    new_doc_number = Column(String(128), nullable=False)
    new_page_number = Column(Integer, nullable=False)
    new_chunk_id = Column(String(36), nullable=False, index=True)
    new_clause_ref = Column(String(128), nullable=False)
    relation_type = Column(String(64), nullable=False, default="amended_in_part")
    citation_note = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
