import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.config import settings
from app.core.security import sign_anon_session, verify_anon_session
from app.schemas.chat import ChatRequest, ChatResponse, ClaimResponse, CitationResponse
from app.services.chat_service import ChatService
from app.models.conversation import Conversation, ChatMessage
from app.models.user import User

ANON_COOKIE_NAME = "mathiai_anon_sid"

router = APIRouter(prefix="/chat", tags=["Multilingual Chat Assistant"])
chat_service = ChatService()

@router.post("", response_model=ChatResponse)
def send_message(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
    request: Request = None,
    response: Response = None,
):
    anon_sid = None
    should_set_cookie = False
    if not current_user and request is not None:
        anon_sid = verify_anon_session(request.cookies.get(ANON_COOKIE_NAME))
        if not anon_sid:
            anon_sid = str(uuid.uuid4())
            should_set_cookie = True

    try:
        result = chat_service.process_query(
            db=db,
            query=payload.query,
            conversation_id=payload.conversation_id,
            preferred_language=payload.preferred_language,
            scheme_filter=payload.scheme_filter,
            user_id=current_user.id if current_user else None,
            anon_session_id=anon_sid,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        code = 401 if not current_user else 403
        raise HTTPException(status_code=code, detail=str(exc))

    if should_set_cookie and anon_sid and response is not None:
        response.set_cookie(
            key=ANON_COOKIE_NAME,
            value=sign_anon_session(anon_sid),
            httponly=True,
            samesite="lax",
            secure=settings.ANON_COOKIE_SECURE,
            max_age=60 * 60 * 24 * 7,
        )

    return ChatResponse(
        conversation_id=result.conversation_id,
        message_id=result.message_id,
        response_text=result.response_text,
        detected_language=result.detected_language,
        response_language=result.response_language,
        is_abstained=result.is_abstained,
        abstention_reason=result.abstention_reason,
        verified_claims=[
            ClaimResponse(
                claim_text=c.claim_text,
                status=c.status,
                confidence=c.confidence,
                source_doc_number=c.source_doc_number,
                source_page=c.source_page,
                evidence_excerpt=c.evidence_excerpt
            ) for c in result.verified_claims
        ],
        citations=[
            CitationResponse(
                document_id=cit["document_id"],
                doc_number=cit["doc_number"],
                scheme_title=cit["scheme_title"],
                page_number=cit["page_number"],
                effective_date=cit["effective_date"],
                source_url=cit["source_url"],
                excerpt=cit["excerpt"],
                amendment_note=cit.get("amendment_note"),
            ) for cit in result.citations
        ]
    )

@router.get("/conversations")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    if not current_user:
        raise HTTPException(status_code=401, detail="Authentication required to view conversations")
    return (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
        .limit(20)
        .all()
    )

@router.get("/conversations/{conversation_id}")
def get_conversation_history(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
    request: Request = None,
):
    convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not convo:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if convo.user_id:
        if not current_user:
            raise HTTPException(status_code=401, detail="Authentication required")
        if convo.user_id != current_user.id and current_user.role != "admin":
            raise HTTPException(status_code=403, detail="Access denied to this conversation")
    elif convo.anon_session_id:
        anon_sid = verify_anon_session(request.cookies.get(ANON_COOKIE_NAME)) if request is not None else None
        if not (current_user and current_user.role == "admin") and anon_sid != convo.anon_session_id:
            raise HTTPException(status_code=403, detail="Access denied to this conversation")

    messages = db.query(ChatMessage).filter(ChatMessage.conversation_id == conversation_id).order_by(ChatMessage.created_at.asc()).all()
    
    formatted_messages = []
    for m in messages:
        formatted_messages.append({
            "id": m.id,
            "sender": m.sender,
            "content": m.content,
            "language": m.response_language,
            "is_abstained": m.is_abstained,
            "created_at": str(m.created_at),
            "claims": [
                {
                    "claim_text": c.claim_text,
                    "status": c.verification_status,
                    "confidence": c.confidence_score,
                    "source_doc_number": c.source_doc_number,
                    "source_page": c.source_page
                } for c in m.verified_claims
            ]
        })

    return {
        "conversation_id": convo.id,
        "title": convo.title,
        "language": convo.language,
        "messages": formatted_messages
    }

@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user)
):
    if not current_user:
        raise HTTPException(status_code=401, detail="Authentication required")
    convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not convo:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if convo.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied to delete this conversation")
    db.delete(convo)
    db.commit()
    return {"deleted": True, "id": conversation_id}
