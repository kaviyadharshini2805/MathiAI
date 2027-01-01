import uuid
from sqlalchemy import Column, String, DateTime
from app.db.session import Base
from app.models.utils import utcnow

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(32), default="citizen", nullable=False)  # "citizen", "admin"
    preferred_language = Column(String(10), default="ta", nullable=False)  # "ta", "en", "hi"
    created_at = Column(DateTime(timezone=True), default=utcnow)
