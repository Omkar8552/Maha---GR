"""
GR Sarthi – Chat & Conversation REST, SSE Streaming, Document Associations, and Dynamic Suggestions Endpoints.
"""

from __future__ import annotations

import json
import logging
import time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.security import check_rate_limit, get_client_ip, sanitize_text_input
from app.database import crud
from app.database.engine import get_session
from app.database.models import User
from app.rag.pipeline import RAGPipeline

logger = logging.getLogger("gr_sarthi.api.chat")

router = APIRouter(prefix="/api", tags=["Chat"])


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = None
    language: Optional[str] = Field(default=None, pattern="^(mr|hi|en)$")
    document_id: Optional[str] = None
    document_ids: Optional[List[str]] = None
    attached_document_id: Optional[str] = None
    search_scope: Optional[str] = Field(default="all", pattern="^(all|selected)$")


class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    language: str
    citations: List[dict]
    related_questions: List[str]
    associated_documents: List[dict] = []
    response_time: float


class RenameConversationRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)


async def _resolve_chat_doc_context(
    session: AsyncSession,
    conv_db_id: int,
    req: ChatRequest,
    user_id: Optional[int] = None,
) -> tuple[Optional[str], List[str], str]:
    """
    Resolve priority document ID, explicit document_ids list, and search_scope,
    and persist attached/selected document associations to the conversation.
    """
    selected_ids = list(dict.fromkeys([d for d in (req.document_ids or []) if d]))
    if req.document_id and req.document_id not in selected_ids:
        selected_ids.append(req.document_id)

    attached_id = req.attached_document_id
    if attached_id and attached_id not in selected_ids:
        selected_ids.insert(0, attached_id)

    # Link explicitly attached or selected documents owned by this user to the conversation permanently
    valid_selected_ids: List[str] = []
    valid_attached_id: Optional[str] = None
    for did in selected_ids:
        doc = await crud.get_document_by_id(session, did, user_id=user_id)
        if doc:
            valid_selected_ids.append(did)
            if did == attached_id:
                valid_attached_id = attached_id
            src_type = "attached" if did == attached_id else "selected"
            await crud.associate_document_with_conversation(session, conv_db_id, doc, source_type=src_type)

    # Priority boost: attached doc > first selected doc > most recent conversation doc
    priority_id = valid_attached_id or (valid_selected_ids[0] if valid_selected_ids else None)
    if not priority_id:
        conv_docs = await crud.get_conversation_document_ids(session, conv_db_id)
        if conv_docs:
            priority_id = conv_docs[0]

    scope = req.search_scope or "all"
    if valid_attached_id and scope == "all":
        pass

    return priority_id, valid_selected_ids, scope


async def _link_cited_documents(
    session: AsyncSession,
    conv_db_id: int,
    citations_data: List[dict],
    user_id: Optional[int] = None,
) -> None:
    """Persist permanent references for any documents cited in an assistant response."""
    seen = set()
    for c in citations_data:
        did = c.get("doc_id")
        if not did or did in seen:
            continue
        seen.add(did)
        doc = await crud.get_document_by_id(session, str(did), user_id=user_id)
        if doc:
            await crud.associate_document_with_conversation(session, conv_db_id, doc, source_type="cited")


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(
    req: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Non-streaming conversational endpoint with per-user isolation and permanent document references."""
    check_rate_limit(get_client_ip(request))
    query = sanitize_text_input(req.query)

    conv = None
    history_list = []
    if req.conversation_id:
        conv = await crud.get_conversation(session, req.conversation_id, user_id=current_user.id)
        if conv and conv.messages:
            history_list = [{"role": m.role, "content": m.content} for m in conv.messages]

    if not conv:
        conv = await crud.create_conversation(
            session,
            user_id=current_user.id,
            language=req.language or "mr",
            title=query[:60],
        )

    start_time = time.time()

    await crud.add_message(
        session=session,
        conversation_id=conv.id,
        role="user",
        content=query,
        language=req.language,
    )

    priority_id, selected_ids, scope = await _resolve_chat_doc_context(
        session, conv.id, req, user_id=current_user.id
    )

    pipeline = RAGPipeline()
    result = await pipeline.execute_query(
        query=query,
        session=session,
        preferred_language=req.language,
        chat_history=history_list,
        priority_document_id=priority_id,
        document_ids=selected_ids if scope == "selected" else None,
        search_scope=scope,
        user_id=current_user.id,
    )

    elapsed = round(time.time() - start_time, 2)

    citations_data = [
        {
            "document_name": c.document_name,
            "gr_number": c.gr_number,
            "page_number": c.page_number,
            "department": c.department,
            "excerpt": c.excerpt,
            "doc_id": c.doc_id,
            "document_id": c.document_id,
        }
        for c in result.citations
    ]

    if citations_data and not result.is_unavailable:
        await _link_cited_documents(session, conv.id, citations_data, user_id=current_user.id)

    await crud.add_message(
        session=session,
        conversation_id=conv.id,
        role="assistant",
        content=result.answer_text,
        sources=citations_data,
        related_questions=result.related_questions,
        language=result.language,
        response_time=elapsed,
    )
    conv.language = result.language
    await session.commit()

    refreshed_conv = await crud.get_conversation(session, conv.conversation_id, user_id=current_user.id)
    assoc_docs = [ad.to_dict() for ad in refreshed_conv.associated_documents] if refreshed_conv else []

    return ChatResponse(
        conversation_id=conv.conversation_id,
        answer=result.answer_text,
        language=result.language,
        citations=citations_data,
        related_questions=result.related_questions,
        associated_documents=assoc_docs,
        response_time=elapsed,
    )


@router.post("/chat/stream")
async def chat_stream_endpoint(
    req: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """SSE streaming endpoint with per-user isolation and persistent conversation-document associations."""
    check_rate_limit(get_client_ip(request))
    query = sanitize_text_input(req.query)

    conv = None
    history_list = []
    if req.conversation_id:
        conv = await crud.get_conversation(session, req.conversation_id, user_id=current_user.id)
        if conv and conv.messages:
            history_list = [{"role": m.role, "content": m.content} for m in conv.messages]

    if not conv:
        conv = await crud.create_conversation(
            session,
            user_id=current_user.id,
            language=req.language or "mr",
            title=query[:60],
        )

    await crud.add_message(
        session=session,
        conversation_id=conv.id,
        role="user",
        content=query,
        language=req.language,
    )

    priority_id, selected_ids, scope = await _resolve_chat_doc_context(
        session, conv.id, req, user_id=current_user.id
    )
    await session.commit()

    conv_id = conv.conversation_id
    db_conv_id = conv.id
    user_id = current_user.id

    async def sse_event_generator():
        pipeline = RAGPipeline()
        full_text = ""
        citations_data = []
        related_q = []
        resolved_lang = req.language or "en"
        start_t = time.time()

        try:
            async for event in pipeline.execute_query_stream(
                query=query,
                session=session,
                preferred_language=req.language,
                chat_history=history_list,
                priority_document_id=priority_id,
                document_ids=selected_ids if scope == "selected" else None,
                search_scope=scope,
                user_id=user_id,
            ):
                if event["type"] == "metadata":
                    event["conversation_id"] = conv_id
                    resolved_lang = event.get("detected_language") or resolved_lang
                    citations_data = event.get("citations", [])
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                elif event["type"] == "token":
                    full_text += event["token"]
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                elif event["type"] == "done":
                    related_q = event.get("related_questions", [])
                    if citations_data:
                        await _link_cited_documents(session, db_conv_id, citations_data, user_id=user_id)
                        await session.flush()
                    refreshed = await crud.get_conversation(session, conv_id, user_id=user_id)
                    if refreshed:
                        refreshed.language = resolved_lang
                    event["associated_documents"] = (
                        [ad.to_dict() for ad in refreshed.associated_documents] if refreshed else []
                    )
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

            elapsed = round(time.time() - start_t, 2)
            await crud.add_message(
                session=session,
                conversation_id=db_conv_id,
                role="assistant",
                content=full_text,
                sources=citations_data,
                related_questions=related_q,
                language=resolved_lang,
                response_time=elapsed,
            )
            await session.commit()

        except Exception as e:
            logger.error(f"SSE streaming exception: {e}", exc_info=True)
            err_payload = {"type": "error", "message": str(e)}
            yield f"data: {json.dumps(err_payload)}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        sse_event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ── Dynamic Suggested Questions ──────────────────────────────────────

@router.get("/suggestions")
async def get_dynamic_suggestions(
    conversation_id: Optional[str] = None,
    doc_id: Optional[str] = None,
    language: str = Query("mr", pattern="^(mr|hi|en)$"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Return dynamic suggested questions derived from user's indexed documents and active conversation."""
    if conversation_id:
        conv = await crud.get_conversation(session, conversation_id, user_id=current_user.id)
        if conv and conv.messages:
            last_msg = conv.messages[-1]
            if last_msg.related_questions_json:
                try:
                    stored_q = json.loads(last_msg.related_questions_json)
                    if stored_q and isinstance(stored_q, list):
                        return {"suggestions": stored_q, "source": "conversation"}
                except Exception:
                    pass

    docs, _ = await crud.list_documents(session, status="indexed", limit=10, user_id=current_user.id)
    if not docs:
        return {"suggestions": [], "source": "empty"}

    dynamic_questions = []
    for doc in docs:
        if "Golwadi" in (doc.title or "") or doc.gr_number == "TPS-3026/69/CR-300/2026/UD-30":
            if language == "mr":
                dynamic_questions.extend([
                    "मौजे गोलवाडी येथील जमीन कोणत्या कारणासाठी आरक्षित होती?",
                    "जमीन मालकांना कोणत्या दोन अटींचे पालन करावे लागेल?",
                    "आरक्षण कोणत्या कायद्याच्या कोणत्या कलमानुसार व्यपगत झाले?",
                ])
            elif language == "hi":
                dynamic_questions.extend([
                    "मौजे गोलवाडी की जमीन किस प्रयोजन हेतु आरक्षित थी?",
                    "जमीन मालिकों के लिए दो अनिवार्य शर्तें क्या हैं?",
                ])
            else:
                dynamic_questions.extend([
                    "What was the original reservation for Gut No. 32 (Part), Mouje Golwadi?",
                    "What are the two mandatory conditions imposed on the landowners?",
                ])
        else:
            title = doc.title_mr if language == "mr" and doc.title_mr else (doc.title or doc.filename)
            if language == "mr":
                dynamic_questions.append(f"{title} या आदेशाचा दिनांक व विषय काय आहे?")
            elif language == "hi":
                dynamic_questions.append(f"{title} आदेश की तिथि और मुख्य विषय क्या है?")
            else:
                dynamic_questions.append(f"What is the date and key decision in {title}?")

    return {"suggestions": dynamic_questions[:6], "source": "documents"}


# ── Conversations Management ─────────────────────────────────────────

@router.get("/conversations")
async def list_conversations(
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    convs = await crud.list_conversations(session, user_id=current_user.id, limit=limit, offset=offset)
    return [c.to_dict(include_messages=False) for c in convs]


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conv = await crud.get_conversation(session, conversation_id, user_id=current_user.id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv.to_dict(include_messages=True)


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: str,
    req: RenameConversationRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    conv = await crud.update_conversation(
        session, conversation_id, title=req.title.strip(), user_id=current_user.id
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await session.commit()
    return conv.to_dict(include_messages=False)


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    success = await crud.delete_conversation(session, conversation_id, user_id=current_user.id)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")
    await session.commit()
    return {"status": "deleted", "conversation_id": conversation_id}
