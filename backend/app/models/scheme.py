import uuid
from sqlalchemy import Column, String, Text, Boolean, DateTime
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.utils import utcnow

class Scheme(Base):
    __tablename__ = "schemes"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    code = Column(String(64), unique=True, index=True, nullable=False)
    title_en = Column(String(255), nullable=False)
    title_ta = Column(String(255), nullable=False)
    title_hi = Column(String(255), nullable=True)
    description_en = Column(Text, nullable=False)
    description_ta = Column(Text, nullable=False)
    category = Column(String(64), index=True, nullable=False)  # "education", "agriculture", "healthcare"
    jurisdiction = Column(String(64), index=True, nullable=False)  # "Tamil Nadu", "Central"
    department = Column(String(255), nullable=False)
    official_portal_url = Column(Text, nullable=False)
    benefit_summary_en = Column(Text, nullable=False)
    benefit_summary_ta = Column(Text, nullable=False)
    application_mode = Column(String(64), default="Online")
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    # Relationships
    documents = relationship("GovernmentDocument", back_populates="scheme", cascade="all, delete-orphan")
    eligibility_rules = relationship("EligibilityRule", back_populates="scheme", cascade="all, delete-orphan")
    contradictions = relationship("Contradiction", back_populates="scheme", cascade="all, delete-orphan")
