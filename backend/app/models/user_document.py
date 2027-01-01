import uuid
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from app.db.session import Base
from app.models.utils import utcnow


class UserDocument(Base):
    """Private per-user uploaded document metadata (files stored isolated by user_id)."""
    __tablename__ = "user_documents"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    sha256_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
