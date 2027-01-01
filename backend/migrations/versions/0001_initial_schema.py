"""Initial canonical schema for MathiAI (SQLite & PostgreSQL compatible).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2027-01-01
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="citizen"),
        sa.Column("preferred_language", sa.String(10), nullable=False, server_default="ta"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "schemes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("title_en", sa.String(255), nullable=False),
        sa.Column("title_ta", sa.String(255), nullable=False),
        sa.Column("title_hi", sa.String(255), nullable=True),
        sa.Column("description_en", sa.Text(), nullable=False),
        sa.Column("description_ta", sa.Text(), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("jurisdiction", sa.String(64), nullable=False),
        sa.Column("department", sa.String(255), nullable=False),
        sa.Column("official_portal_url", sa.Text(), nullable=False),
        sa.Column("benefit_summary_en", sa.Text(), nullable=False),
        sa.Column("benefit_summary_ta", sa.Text(), nullable=False),
        sa.Column("application_mode", sa.String(64), nullable=True, server_default="Online"),
        sa.Column("is_active", sa.Boolean(), nullable=True, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_schemes_code", "schemes", ["code"], unique=True)
    op.create_index("ix_schemes_category", "schemes", ["category"])
    op.create_index("ix_schemes_jurisdiction", "schemes", ["jurisdiction"])
    op.create_index("ix_schemes_is_active", "schemes", ["is_active"])

    op.create_table(
        "government_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("scheme_id", sa.String(36), sa.ForeignKey("schemes.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("document_number", sa.String(128), nullable=False),
        sa.Column("version", sa.String(32), nullable=False, server_default="1.0"),
        sa.Column("publication_date", sa.Date(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("superseded_by_id", sa.String(36), sa.ForeignKey("government_documents.id"), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("file_hash_sha256", sa.String(64), nullable=True),
        sa.Column("authority_issuer", sa.String(255), nullable=False),
        sa.Column("total_pages", sa.Integer(), nullable=True, server_default="1"),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_government_documents_scheme_id", "government_documents", ["scheme_id"])
    op.create_index("ix_government_documents_status", "government_documents", ["status"])

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("government_documents.id"), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("section_heading", sa.String(255), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("language", sa.String(10), nullable=False, server_default="en"),
        sa.Column("vector_id", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])

    op.create_table(
        "eligibility_rules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("scheme_id", sa.String(36), sa.ForeignKey("schemes.id"), nullable=False),
        sa.Column("rule_name", sa.String(255), nullable=False),
        sa.Column("rule_category", sa.String(64), nullable=True, server_default="general"),
        sa.Column("attribute_name", sa.String(64), nullable=False),
        sa.Column("operator", sa.String(32), nullable=False),
        sa.Column("target_value", sa.Text(), nullable=False),
        sa.Column("is_mandatory", sa.Boolean(), nullable=True, server_default=sa.true()),
        sa.Column("explanation_en", sa.Text(), nullable=False),
        sa.Column("explanation_ta", sa.Text(), nullable=False),
        sa.Column("source_doc_id", sa.String(36), sa.ForeignKey("government_documents.id"), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True, server_default="1"),
        sa.Column("clause_reference", sa.String(128), nullable=True),
    )
    op.create_index("ix_eligibility_rules_scheme_id", "eligibility_rules", ["scheme_id"])

    op.create_table(
        "eligibility_assessments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("scheme_id", sa.String(36), sa.ForeignKey("schemes.id"), nullable=False),
        sa.Column("input_attributes_json", sa.Text(), nullable=False),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("evaluated_conditions_json", sa.Text(), nullable=False),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_eligibility_assessments_user_id", "eligibility_assessments", ["user_id"])
    op.create_index("ix_eligibility_assessments_scheme_id", "eligibility_assessments", ["scheme_id"])

    op.create_table(
        "contradictions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("scheme_id", sa.String(36), sa.ForeignKey("schemes.id"), nullable=False),
        sa.Column("primary_doc_id", sa.String(36), sa.ForeignKey("government_documents.id"), nullable=False),
        sa.Column("conflicting_doc_id", sa.String(36), sa.ForeignKey("government_documents.id"), nullable=False),
        sa.Column("topic", sa.String(128), nullable=False),
        sa.Column("primary_passage", sa.Text(), nullable=False),
        sa.Column("conflicting_passage", sa.Text(), nullable=False),
        sa.Column("primary_page", sa.Integer(), nullable=True, server_default="1"),
        sa.Column("conflicting_page", sa.Integer(), nullable=True, server_default="1"),
        sa.Column("resolution_status", sa.String(64), nullable=True, server_default="unresolved"),
        sa.Column("resolution_explanation", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_contradictions_scheme_id", "contradictions", ["scheme_id"])

    op.create_table(
        "clause_supersessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("scheme_code", sa.String(64), nullable=False),
        sa.Column("old_doc_number", sa.String(128), nullable=False),
        sa.Column("old_page_number", sa.Integer(), nullable=False),
        sa.Column("old_chunk_id", sa.String(36), nullable=False),
        sa.Column("old_clause_ref", sa.String(128), nullable=False),
        sa.Column("new_doc_number", sa.String(128), nullable=False),
        sa.Column("new_page_number", sa.Integer(), nullable=False),
        sa.Column("new_chunk_id", sa.String(36), nullable=False),
        sa.Column("new_clause_ref", sa.String(128), nullable=False),
        sa.Column("relation_type", sa.String(64), nullable=False, server_default="amended_in_part"),
        sa.Column("citation_note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_clause_supersessions_old_chunk_id", "clause_supersessions", ["old_chunk_id"])
    op.create_index("ix_clause_supersessions_new_chunk_id", "clause_supersessions", ["new_chunk_id"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("anon_session_id", sa.String(64), nullable=True),
        sa.Column("title", sa.String(255), nullable=True, server_default="Scheme Inquiry"),
        sa.Column("language", sa.String(10), nullable=True, server_default="ta"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"])
    op.create_index("ix_conversations_anon_session_id", "conversations", ["anon_session_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("conversation_id", sa.String(36), sa.ForeignKey("conversations.id"), nullable=False),
        sa.Column("sender", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("query_language", sa.String(10), nullable=True, server_default="ta"),
        sa.Column("response_language", sa.String(10), nullable=True, server_default="ta"),
        sa.Column("is_abstained", sa.Boolean(), nullable=True, server_default=sa.false()),
        sa.Column("abstention_reason", sa.Text(), nullable=True),
        sa.Column("citations_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"])

    op.create_table(
        "verified_claims",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("chat_message_id", sa.String(36), sa.ForeignKey("chat_messages.id"), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True, server_default="0.0"),
        sa.Column("source_doc_number", sa.String(128), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("evidence_passage", sa.Text(), nullable=True),
    )
    op.create_index("ix_verified_claims_chat_message_id", "verified_claims", ["chat_message_id"])

    op.create_table(
        "user_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("stored_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_user_documents_user_id", "user_documents", ["user_id"])


def downgrade() -> None:
    for tbl in (
        "user_documents",
        "verified_claims",
        "chat_messages",
        "conversations",
        "clause_supersessions",
        "contradictions",
        "eligibility_assessments",
        "eligibility_rules",
        "document_chunks",
        "government_documents",
        "schemes",
        "users",
    ):
        op.drop_table(tbl)
