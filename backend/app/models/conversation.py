import uuid
from sqlalchemy import Column, String, Text, Boolean, Float, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.db.session import Base
from app.models.utils import utcnow


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    anon_session_id = Column(String(64), nullable=True, index=True)
    title = Column(String(255), default="Scheme Inquiry")
    language = Column(String(10), default="ta")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan")
    user = relationship("User")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    conversation_id = Column(String(36), ForeignKey("conversations.id"), nullable=False, index=True)
    sender = Column(String(16), nullable=False)  # "user", "assistant"
    content = Column(Text, nullable=False)
    query_language = Column(String(10), default="ta")
    response_language = Column(String(10), default="ta")
    is_abstained = Column(Boolean, default=False)
    abstention_reason = Column(Text, nullable=True)
    citations_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    conversation = relationship("Conversation", back_populates="messages")
    verified_claims = relationship("VerifiedClaim", back_populates="chat_message", cascade="all, delete-orphan")


class VerifiedClaim(Base):
    __tablename__ = "verified_claims"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    chat_message_id = Column(String(36), ForeignKey("chat_messages.id"), nullable=False, index=True)
    claim_text = Column(Text, nullable=False)
    verification_status = Column(String(32), nullable=False)
    confidence_score = Column(Float, default=0.0)
    source_doc_number = Column(String(128), nullable=True)
    source_page = Column(Integer, nullable=True)
    evidence_passage = Column(Text, nullable=True)

    chat_message = relationship("ChatMessage", back_populates="verified_claims")
