from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.conversation import Conversation, ChatMessage, VerifiedClaim
from app.services.multilingual.language_detector import LanguageDetector
from app.services.multilingual.translation import CrossLingualService
from app.services.vector_store.chroma_service import ChromaVectorService
from app.services.llm.factory import LLMProviderFactory
from app.services.reasoning.claim_extractor import ClaimExtractor
from app.services.reasoning.nli_verifier import NLIVerifier, VerifiedClaimResult
from app.services.reasoning.abstention import AbstentionEngine, AbstentionDecision
from app.services.reasoning.prompt_guard import PromptInjectionGuard
import json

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
        citations: List[Dict[str, Any]]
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
            "citations": self.citations
        }

class ChatService:
    def __init__(self):
        self.vector_service = ChromaVectorService()
        self.llm_provider = LLMProviderFactory.get_provider()
        self.nli_verifier = NLIVerifier()

    def process_query(
        self,
        db: Session,
        query: str,
        conversation_id: Optional[str] = None,
        preferred_language: Optional[str] = None,
        scheme_filter: Optional[str] = None
    ) -> ChatPipelineResult:
        # 1. Detect query language
        detected_lang = LanguageDetector.detect_language(query)
        target_lang = preferred_language if preferred_language else detected_lang

        # 2. Get or create conversation session
        if conversation_id:
            convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
        else:
            convo = None

        if not convo:
            convo = Conversation(
                title=query[:60] + "...",
                language=target_lang
            )
            db.add(convo)
            db.commit()
            db.refresh(convo)

        # Record User ChatMessage
        user_msg = ChatMessage(
            conversation_id=convo.id,
            sender="user",
            content=query,
            query_language=detected_lang,
            response_language=target_lang
        )
        db.add(user_msg)
        db.commit()

        # 3. Optional Cross-lingual Query Expansion (controlled by settings.USE_CROSS_LINGUAL_GLOSSARY)
        from app.config import settings
        expanded_query = (
            CrossLingualService.expand_cross_lingual_query(query, detected_lang)
            if settings.USE_CROSS_LINGUAL_GLOSSARY
            else query
        )

        # 4. Vector Retrieval
        metadata_filter = {"scheme_code": scheme_filter} if scheme_filter else None
        retrieved_passages = self.vector_service.search(
            query=expanded_query,
            top_k=4,
            filter_metadata=metadata_filter,
            prefer_active=True
        )

        # 5. Check Initial Abstention
        abstention_check = AbstentionEngine.evaluate_abstention(query, retrieved_passages)
        if abstention_check.should_abstain:
            abstain_text = (
                abstention_check.abstention_message_ta
                if target_lang == "ta"
                else abstention_check.abstention_message_en
            )

            assistant_msg = ChatMessage(
                conversation_id=convo.id,
                sender="assistant",
                content=abstain_text,
                query_language=detected_lang,
                response_language=target_lang,
                is_abstained=True,
                abstention_reason=abstention_check.reason
            )
            db.add(assistant_msg)
            db.commit()
            db.refresh(assistant_msg)

            return ChatPipelineResult(
                conversation_id=convo.id,
                message_id=assistant_msg.id,
                response_text=abstain_text,
                detected_language=detected_lang,
                response_language=target_lang,
                is_abstained=True,
                abstention_reason=abstention_check.missing_information,
                verified_claims=[],
                citations=[]
            )

        # 6. Heuristic Prompt-Injection Guard before LLM context construction
        safe_passages, _injection_flags = PromptInjectionGuard.sanitize_passages(retrieved_passages)

        # 7. Generate Response using LLM
        generated_response = self.llm_provider.generate_response(
            query=query,
            retrieved_passages=safe_passages,
            response_lang=target_lang
        )

        # 7. Extract Claims
        claims = ClaimExtractor.extract_atomic_claims(generated_response)

        # 8. Natural Language Inference Verification
        verified_claims = self.nli_verifier.verify_claims(claims, retrieved_passages)

        # 9. Check Post-Verification Abstention
        post_abstention = AbstentionEngine.evaluate_abstention(query, retrieved_passages, verified_claims)
        if post_abstention.should_abstain:
            abstain_text = (
                post_abstention.abstention_message_ta
                if target_lang == "ta"
                else post_abstention.abstention_message_en
            )
            assistant_msg = ChatMessage(
                conversation_id=convo.id,
                sender="assistant",
                content=abstain_text,
                query_language=detected_lang,
                response_language=target_lang,
                is_abstained=True,
                abstention_reason=post_abstention.reason
            )
            db.add(assistant_msg)
            db.commit()
            db.refresh(assistant_msg)

            return ChatPipelineResult(
                conversation_id=convo.id,
                message_id=assistant_msg.id,
                response_text=abstain_text,
                detected_language=detected_lang,
                response_language=target_lang,
                is_abstained=True,
                abstention_reason=post_abstention.missing_information,
                verified_claims=verified_claims,
                citations=[]
            )

        # Format Citations (preserving amendment_note if a flagged chunk is cited)
        citations = []
        amendment_notes = []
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
                    "excerpt": p.content[:200] + "...",
                    "amendment_note": note,
                })
            elif note:
                for cit in citations:
                    if cit["doc_number"] == p.doc_number and cit["page_number"] == p.page_number and not cit["amendment_note"]:
                        cit["amendment_note"] = note

        if amendment_notes:
            missing_notes = [n for n in amendment_notes if n not in generated_response]
            if missing_notes:
                generated_response = (
                    generated_response.rstrip()
                    + "\n\nNote: "
                    + " ".join(missing_notes)
                )

        # Save assistant message & verified claims
        assistant_msg = ChatMessage(
            conversation_id=convo.id,
            sender="assistant",
            content=generated_response,
            query_language=detected_lang,
            response_language=target_lang,
            is_abstained=False,
            citations_json=json.dumps(citations)
        )
        db.add(assistant_msg)
        db.flush()

        for vc in verified_claims:
            claim_rec = VerifiedClaim(
                chat_message_id=assistant_msg.id,
                claim_text=vc.claim_text,
                verification_status=vc.status,
                confidence_score=vc.confidence,
                source_doc_number=vc.source_doc_number,
                source_page=vc.source_page,
                evidence_passage=vc.evidence_excerpt
            )
            db.add(claim_rec)

        db.commit()
        db.refresh(assistant_msg)

        return ChatPipelineResult(
            conversation_id=convo.id,
            message_id=assistant_msg.id,
            response_text=generated_response,
            detected_language=detected_lang,
            response_language=target_lang,
            is_abstained=False,
            abstention_reason=None,
            verified_claims=verified_claims,
            citations=citations
        )
