import copy
import json
import logging
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.config import settings
from app.models.conversation import ChatMessage, Conversation, VerifiedClaim
from app.services.llm.factory import LLMProviderFactory
from app.services.llm.local_provider import LocalGroundedProvider
from app.services.multilingual.language_detector import LanguageDetector
from app.services.multilingual.translation import CrossLingualService
from app.services.reasoning.abstention import AbstentionEngine
from app.services.reasoning.claim_extractor import ClaimExtractor
from app.services.reasoning.nli_verifier import NLIVerifier, VerifiedClaimResult
from app.services.reasoning.prompt_guard import PromptInjectionGuard
from app.services.vector_store.chroma_service import ChromaVectorService

logger = logging.getLogger(__name__)


class ChatPipelineResult:
    def __init__(
        self,
        conversation_id: str,
        message_id: str,
        response_text: str,
        detected_language: str,
        response_language: str,
        is_abstained: bool,
        abstention_reason: Optional[str],
        verified_claims: List[VerifiedClaimResult],
        citations: List[Dict[str, Any]],
    ):
        self.conversation_id = conversation_id
        self.message_id = message_id
        self.response_text = response_text
        self.detected_language = detected_language
        self.response_language = response_language
        self.is_abstained = is_abstained
        self.abstention_reason = abstention_reason
        self.verified_claims = verified_claims
        self.citations = citations

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "message_id": self.message_id,
            "response_text": self.response_text,
            "detected_language": self.detected_language,
            "response_language": self.response_language,
            "is_abstained": self.is_abstained,
            "abstention_reason": self.abstention_reason,
            "verified_claims": [c.to_dict() for c in self.verified_claims],
            "citations": self.citations,
        }


def _cap_context_window(passages: List[Any]) -> List[Any]:
    """Bounds per-passage and total character context sent to the LLM."""
    per_limit = max(200, int(settings.MAX_CONTEXT_CHARS_PER_PASSAGE))
    total_limit = max(per_limit, int(settings.MAX_TOTAL_CONTEXT_CHARS))
    remaining = total_limit
    bounded: List[Any] = []
    for p in passages:
        if remaining <= 0:
            break
        text = getattr(p, "content", "") or ""
        allowed = min(per_limit, remaining)
        if len(text) > allowed:
            p_copy = copy.copy(p)
            p_copy.content = text[:allowed].rstrip() + "..."
            bounded.append(p_copy)
            remaining = 0
        else:
            bounded.append(p)
            remaining -= len(text)
    return bounded


class ChatService:
    def __init__(self):
        self.vector_service = ChromaVectorService()
        self.llm_provider = LLMProviderFactory.get_provider()
        self._local_fallback = LocalGroundedProvider()
        self.nli_verifier = NLIVerifier()

    def process_query(
        self,
        db: Session,
        query: str,
        conversation_id: Optional[str] = None,
        preferred_language: Optional[str] = None,
        scheme_filter: Optional[str] = None,
        user_id: Optional[str] = None,
        anon_session_id: Optional[str] = None,
    ) -> ChatPipelineResult:
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            raise ValueError("Query must not be empty.")
        if len(cleaned_query) > settings.MAX_QUERY_LENGTH:
            cleaned_query = cleaned_query[: settings.MAX_QUERY_LENGTH]

        # 1. Detect query language
        detected_lang = LanguageDetector.detect_language(cleaned_query)
        target_lang = preferred_language if preferred_language else detected_lang

        # 2. Validate conversation ownership BEFORE mutating database state
        convo = None
        if conversation_id:
            convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
            if not convo:
                raise LookupError("Conversation not found.")
            if convo.user_id is not None:
                if not user_id or convo.user_id != user_id:
                    raise PermissionError("Not authorized to access this conversation.")
            elif user_id is not None:
                # Authenticated users may not hijack/adopt an anonymous conversation by ID
                raise PermissionError("Not authorized to modify an anonymous conversation.")
            elif convo.anon_session_id and convo.anon_session_id != anon_session_id:
                raise PermissionError("Not authorized to access this anonymous conversation.")

        # 3. Optional cross-lingual query expansion
        expanded_query = (
            CrossLingualService.expand_cross_lingual_query(cleaned_query, detected_lang)
            if settings.USE_CROSS_LINGUAL_GLOSSARY
            else cleaned_query
        )

        # 4. Vector retrieval (guards empty/stale vector store safely)
        metadata_filter = {"scheme_code": scheme_filter} if scheme_filter else None
        retrieved_passages = self.vector_service.search(
            query=expanded_query,
            top_k=4,
            filter_metadata=metadata_filter,
            prefer_active=True,
        )

        # 5. Pre-generation abstention check
        abstention_check = AbstentionEngine.evaluate_abstention(cleaned_query, retrieved_passages)
        if abstention_check.should_abstain:
            abstain_text = (
                abstention_check.abstention_message_ta
                if target_lang == "ta"
                else abstention_check.abstention_message_en
            )
            return self._persist_turn_atomic(
                db=db,
                convo=convo,
                user_id=user_id,
                anon_session_id=anon_session_id if not user_id else None,
                cleaned_query=cleaned_query,
                detected_lang=detected_lang,
                target_lang=target_lang,
                response_text=abstain_text,
                is_abstained=True,
                abstention_reason=abstention_check.reason,
                abstention_missing=abstention_check.missing_information,
                verified_claims=[],
                citations=[],
            )

        # 6. Heuristic prompt-injection guard + context window cap
        safe_passages, injection_flags = PromptInjectionGuard.sanitize_passages(retrieved_passages)
        if injection_flags:
            logger.warning("Prompt-injection guard flagged %d retrieved chunk(s).", len(injection_flags))
        bounded_passages = _cap_context_window(safe_passages)

        # 7. Generate response (graceful fallback to LocalGroundedProvider on live LLM failure)
        try:
            generated_response = self.llm_provider.generate_response(
                query=cleaned_query,
                retrieved_passages=bounded_passages,
                response_lang=target_lang,
            )
        except Exception as exc:
            logger.warning("Primary LLM provider failed (%s); falling back to LocalGroundedProvider.", type(exc).__name__)
            generated_response = self._local_fallback.generate_response(
                query=cleaned_query,
                retrieved_passages=bounded_passages,
                response_lang=target_lang,
            )

        # 8. Extract & verify claims
        claims = ClaimExtractor.extract_atomic_claims(generated_response)
        verified_claims = self.nli_verifier.verify_claims(claims, retrieved_passages)

        # 9. Post-verification abstention check
        post_abstention = AbstentionEngine.evaluate_abstention(cleaned_query, retrieved_passages, verified_claims)
        if post_abstention.should_abstain:
            abstain_text = (
                post_abstention.abstention_message_ta
                if target_lang == "ta"
                else post_abstention.abstention_message_en
            )
            return self._persist_turn_atomic(
                db=db,
                convo=convo,
                user_id=user_id,
                anon_session_id=anon_session_id if not user_id else None,
                cleaned_query=cleaned_query,
                detected_lang=detected_lang,
                target_lang=target_lang,
                response_text=abstain_text,
                is_abstained=True,
                abstention_reason=post_abstention.reason,
                abstention_missing=post_abstention.missing_information,
                verified_claims=verified_claims,
                citations=[],
            )

        # 10. Format deduplicated citations & preserve amendment_note
        citations: List[Dict[str, Any]] = []
        amendment_notes: List[str] = []
        seen_docs = set()
        for p in retrieved_passages:
            note = getattr(p, "amendment_note", None)
            if note and note not in amendment_notes:
                amendment_notes.append(note)
            doc_key = f"{p.doc_number}_P{p.page_number}"
            if doc_key not in seen_docs:
                seen_docs.add(doc_key)
                citations.append({
                    "document_id": p.document_id,
                    "doc_number": p.doc_number,
                    "scheme_title": p.scheme_title,
                    "page_number": p.page_number,
                    "effective_date": p.effective_date,
                    "source_url": p.source_url,
                    "excerpt": p.content[:200] + ("..." if len(p.content) > 200 else ""),
                    "amendment_note": note,
                })
            elif note:
                for cit in citations:
                    if cit["doc_number"] == p.doc_number and cit["page_number"] == p.page_number and not cit["amendment_note"]:
                        cit["amendment_note"] = note

        if amendment_notes:
            missing_notes = [n for n in amendment_notes if n not in generated_response]
            if missing_notes:
                generated_response = generated_response.rstrip() + "\n\nNote: " + " ".join(missing_notes)

        return self._persist_turn_atomic(
            db=db,
            convo=convo,
            user_id=user_id,
            anon_session_id=anon_session_id if not user_id else None,
            cleaned_query=cleaned_query,
            detected_lang=detected_lang,
            target_lang=target_lang,
            response_text=generated_response,
            is_abstained=False,
            abstention_reason=None,
            abstention_missing=None,
            verified_claims=verified_claims,
            citations=citations,
        )

    @staticmethod
    def _persist_turn_atomic(
        db: Session,
        convo: Optional[Conversation],
        user_id: Optional[str],
        cleaned_query: str,
        detected_lang: str,
        target_lang: str,
        response_text: str,
        is_abstained: bool,
        abstention_reason: Optional[str],
        abstention_missing: Optional[str],
        verified_claims: List[VerifiedClaimResult],
        citations: List[Dict[str, Any]],
        anon_session_id: Optional[str] = None,
    ) -> ChatPipelineResult:
        """Persists conversation, user message, assistant message, and claims in one transaction."""
        try:
            if convo is None:
                title = cleaned_query[:60] + ("..." if len(cleaned_query) > 60 else "")
                convo = Conversation(
                    title=title,
                    language=target_lang,
                    user_id=user_id,
                    anon_session_id=anon_session_id if not user_id else None,
                )
                db.add(convo)
                db.flush()

            user_msg = ChatMessage(
                conversation_id=convo.id,
                sender="user",
                content=cleaned_query,
                query_language=detected_lang,
                response_language=target_lang,
            )
            db.add(user_msg)

            assistant_msg = ChatMessage(
                conversation_id=convo.id,
                sender="assistant",
                content=response_text,
                query_language=detected_lang,
                response_language=target_lang,
                is_abstained=is_abstained,
                abstention_reason=abstention_reason,
                citations_json=json.dumps(citations) if citations else None,
            )
            db.add(assistant_msg)
            db.flush()

            for vc in verified_claims:
                db.add(
                    VerifiedClaim(
                        chat_message_id=assistant_msg.id,
                        claim_text=vc.claim_text,
                        verification_status=vc.status,
                        confidence_score=vc.confidence,
                        source_doc_number=vc.source_doc_number,
                        source_page=vc.source_page,
                        evidence_passage=vc.evidence_excerpt,
                    )
                )

            db.commit()
            db.refresh(assistant_msg)
        except Exception:
            db.rollback()
            logger.exception("Failed persisting chat turn; transaction rolled back.")
            raise

        return ChatPipelineResult(
            conversation_id=convo.id,
            message_id=assistant_msg.id,
            response_text=response_text,
            detected_language=detected_lang,
            response_language=target_lang,
            is_abstained=is_abstained,
            abstention_reason=abstention_missing,
            verified_claims=verified_claims,
            citations=citations,
        )
