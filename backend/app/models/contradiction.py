import uuid
from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.utils import utcnow

class Contradiction(Base):
    __tablename__ = "contradictions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scheme_id = Column(String(36), ForeignKey("schemes.id"), nullable=False, index=True)
    primary_doc_id = Column(String(36), ForeignKey("government_documents.id"), nullable=False)
    conflicting_doc_id = Column(String(36), ForeignKey("government_documents.id"), nullable=False)
    topic = Column(String(128), nullable=False)  # e.g., "income_ceiling", "stipend_amount", "eligibility_age"
    primary_passage = Column(Text, nullable=False)
    conflicting_passage = Column(Text, nullable=False)
    primary_page = Column(Integer, default=1)
    conflicting_page = Column(Integer, default=1)
    resolution_status = Column(String(64), default="unresolved")  # "unresolved", "resolved_by_effective_date", "administrative_override"
    resolution_explanation = Column(Text, nullable=True)
    detected_at = Column(DateTime(timezone=True), default=utcnow)

    # Relationships
    scheme = relationship("Scheme", back_populates="contradictions")
    primary_doc = relationship("GovernmentDocument", foreign_keys=[primary_doc_id])
    conflicting_doc = relationship("GovernmentDocument", foreign_keys=[conflicting_doc_id])
