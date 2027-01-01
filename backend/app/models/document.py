import uuid
from sqlalchemy import Column, String, Text, Integer, Date, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.utils import utcnow

class GovernmentDocument(Base):
    __tablename__ = "government_documents"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scheme_id = Column(String(36), ForeignKey("schemes.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    document_number = Column(String(128), nullable=False)  # e.g., "G.O. (Ms) No. 12"
    version = Column(String(32), default="1.0", nullable=False)
    publication_date = Column(Date, nullable=False)
    effective_date = Column(Date, nullable=False)
    status = Column(String(32), default="active", nullable=False, index=True)  # "active", "superseded", "amendment"
    superseded_by_id = Column(String(36), ForeignKey("government_documents.id"), nullable=True)
    source_url = Column(Text, nullable=False)
    file_path = Column(Text, nullable=True)
    file_hash_sha256 = Column(String(64), nullable=True)
    authority_issuer = Column(String(255), nullable=False)
    total_pages = Column(Integer, default=1)
    ingested_at = Column(DateTime(timezone=True), default=utcnow)

    # Relationships
    scheme = relationship("Scheme", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    superseded_by = relationship("GovernmentDocument", remote_side=[id])

class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(String(36), ForeignKey("government_documents.id"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    section_heading = Column(String(255), nullable=True)
    content = Column(Text, nullable=False)
    language = Column(String(10), default="en", nullable=False)  # "en", "ta", "hi"
    vector_id = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    # Relationships
    document = relationship("GovernmentDocument", back_populates="chunks")
