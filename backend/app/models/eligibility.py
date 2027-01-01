import uuid
from sqlalchemy import Column, String, Text, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.utils import utcnow

class EligibilityRule(Base):
    __tablename__ = "eligibility_rules"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scheme_id = Column(String(36), ForeignKey("schemes.id"), nullable=False, index=True)
    rule_name = Column(String(255), nullable=False)
    rule_category = Column(String(64), default="general")  # demographic, economic, educational, occupational, land
    attribute_name = Column(String(64), nullable=False)    # e.g., "gender", "annual_income", "schooling_type", "is_landholder"
    operator = Column(String(32), nullable=False)          # "eq", "lte", "gte", "in", "boolean_is", "not_in"
    target_value = Column(Text, nullable=False)            # JSON-stringified target: e.g. '"Female"', '250000', '["Government", "Aided"]'
    is_mandatory = Column(Boolean, default=True)
    explanation_en = Column(Text, nullable=False)
    explanation_ta = Column(Text, nullable=False)
    source_doc_id = Column(String(36), ForeignKey("government_documents.id"), nullable=True)
    source_page = Column(Integer, default=1)
    clause_reference = Column(String(128), nullable=True)   # e.g., "Section 4.1(a)"

    # Relationships
    scheme = relationship("Scheme", back_populates="eligibility_rules")
    source_doc = relationship("GovernmentDocument")

class EligibilityAssessment(Base):
    __tablename__ = "eligibility_assessments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    scheme_id = Column(String(36), ForeignKey("schemes.id"), nullable=False, index=True)
    input_attributes_json = Column(Text, nullable=False)
    verdict = Column(String(32), nullable=False)  # "eligible", "potentially_eligible", "ineligible", "insufficient_data"
    evaluated_conditions_json = Column(Text, nullable=False)
    assessed_at = Column(DateTime(timezone=True), default=utcnow)

    # Relationships
    scheme = relationship("Scheme")
    user = relationship("User")
