"""
GR Sarthi – Database CRUD operations (async).
Supports permanent Document IDs (DOC-10001...), Document Versions,
Conversation-Document Associations, and advanced Document Library filtering.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import List, Optional

from sqlalchemy import asc, desc, func, select, delete, or_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import (
    Conversation,
    ConversationDocument,
    Department,
    Document,
    DocumentChunk,
    DocumentVersion,
    Message,
    ProcessingJob,
    SavedSummary,
    User,
)


# ── Users ────────────────────────────────────────────────────────────

async def generate_unique_username(session: AsyncSession, base: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_]", "_", (base or "citizen").lower()).strip("_") or "citizen"
    slug = slug[:40]
    candidate = slug
    counter = 1
    while True:
        res = await session.execute(select(User.id).where(User.username == candidate))
        if res.scalar_one_or_none() is None:
            return candidate
        candidate = f"{slug}_{counter}"
        counter += 1


async def get_or_create_default_user(session: AsyncSession) -> User:
    result = await session.execute(select(User).where(User.username == "demo_user"))
    user = result.scalar_one_or_none()
    if user:
        return user
    user = User(
        username="demo_user",
        email="citizen@grsarthi.gov.in",
        full_name="Demo User",
        role="citizen",
    )
    session.add(user)
    await session.flush()
    return user


async def claim_legacy_records_for_default_user(session: AsyncSession) -> None:
    """
    Non-destructive migration: attach any legacy documents or conversations
    created before multi-user isolation (user_id IS NULL) to demo_user.
    """
    doc_null = (await session.execute(select(func.count(Document.id)).where(Document.user_id.is_(None)))).scalar() or 0
    conv_null = (await session.execute(select(func.count(Conversation.id)).where(Conversation.user_id.is_(None)))).scalar() or 0
    if doc_null == 0 and conv_null == 0:
        return
    default_user = await get_or_create_default_user(session)
    if doc_null > 0:
        await session.execute(
            update(Document).where(Document.user_id.is_(None)).values(user_id=default_user.id)
        )
    if conv_null > 0:
        await session.execute(
            update(Conversation).where(Conversation.user_id.is_(None)).values(user_id=default_user.id)
        )
    await session.commit()


# ── Departments ──────────────────────────────────────────────────────

async def get_or_create_department(
    session: AsyncSession, name: str, name_mr: str = "", name_hi: str = ""
) -> Department:
    result = await session.execute(select(Department).where(Department.name == name))
    dept = result.scalar_one_or_none()
    if dept:
        return dept
    dept = Department(name=name, name_mr=name_mr or name, name_hi=name_hi or name)
    session.add(dept)
    await session.flush()
    return dept


async def list_departments(session: AsyncSession) -> List[Department]:
    result = await session.execute(select(Department).order_by(Department.name))
    return list(result.scalars().all())


# ── Permanent Document ID Generator ──────────────────────────────────

async def generate_next_doc_id(session: AsyncSession) -> str:
    """
    Generate the next permanent sequential Document ID (e.g. DOC-10001, DOC-10002).
    """
    result = await session.execute(select(Document.doc_id))
    existing_ids = [row[0] for row in result.all() if row[0]]
    max_num = 10000
    for did in existing_ids:
        m = re.match(r"^DOC-(\d+)$", str(did).strip(), re.IGNORECASE)
        if m:
            num = int(m.group(1))
            if num > max_num:
                max_num = num
    return f"DOC-{max_num + 1}"


# ── Documents ────────────────────────────────────────────────────────

async def create_document(session: AsyncSession, **kwargs) -> Document:
    if not kwargs.get("doc_id"):
        kwargs["doc_id"] = await generate_next_doc_id(session)
    doc = Document(**kwargs)
    session.add(doc)
    await session.flush()
    return doc


async def get_document_by_id(
    session: AsyncSession, doc_id: str, user_id: Optional[int] = None
) -> Optional[Document]:
    if not doc_id:
        return None
    doc_id_str = str(doc_id).strip()
    if doc_id_str.isdigit():
        stmt = (
            select(Document)
            .options(selectinload(Document.department), selectinload(Document.versions))
            .where(or_(Document.doc_id == doc_id_str, Document.id == int(doc_id_str)))
        )
    else:
        stmt = (
            select(Document)
            .options(selectinload(Document.department), selectinload(Document.versions))
            .where(or_(Document.doc_id == doc_id_str, Document.gr_number == doc_id_str))
        )
    if user_id is not None:
        stmt = stmt.where(Document.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def get_document_by_hash(
    session: AsyncSession, file_hash: str, user_id: Optional[int] = None
) -> Optional[Document]:
    if not file_hash:
        return None
    stmt = (
        select(Document)
        .options(selectinload(Document.department))
        .where(Document.file_hash == file_hash)
    )
    if user_id is not None:
        stmt = stmt.where(Document.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def get_document_by_source_url(
    session: AsyncSession, source_url: str, user_id: Optional[int] = None
) -> Optional[Document]:
    if not source_url:
        return None
    stmt = (
        select(Document)
        .options(selectinload(Document.department))
        .where(Document.source_url == source_url)
    )
    if user_id is not None:
        stmt = stmt.where(Document.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def get_document_by_filename(
    session: AsyncSession, filename: str, user_id: Optional[int] = None
) -> Optional[Document]:
    stmt = (
        select(Document)
        .options(selectinload(Document.department))
        .where(Document.filename == filename)
        .order_by(Document.created_at.desc())
    )
    if user_id is not None:
        stmt = stmt.where(Document.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalars().first()


async def list_documents(
    session: AsyncSession,
    department_id: Optional[int] = None,
    status: Optional[str] = None,
    language: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
    limit: int = 50,
    offset: int = 0,
    user_id: Optional[int] = None,
) -> tuple[List[Document], int]:
    query = select(Document).options(selectinload(Document.department))

    if user_id is not None:
        query = query.where(Document.user_id == user_id)
    if department_id:
        query = query.where(Document.department_id == department_id)
    if status:
        query = query.where(Document.status == status)
    if language:
        query = query.where(Document.language == language)
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from)
            query = query.where(Document.created_at >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to)
            # Include entire day if date-only string provided
            if len(date_to) == 10:
                dt_to = dt_to.replace(hour=23, minute=59, second=59)
            query = query.where(Document.created_at <= dt_to)
        except ValueError:
            pass
    if search:
        search_pattern = f"%{search}%"
        query = query.where(
            (Document.title.ilike(search_pattern))
            | (Document.gr_number.ilike(search_pattern))
            | (Document.title_mr.ilike(search_pattern))
            | (Document.doc_id.ilike(search_pattern))
            | (Document.filename.ilike(search_pattern))
        )

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await session.execute(count_query)).scalar() or 0

    # Sorting
    sort_col = Document.created_at
    if sort_by in ("title", "name"):
        sort_col = Document.filename
    elif sort_by == "doc_id":
        sort_col = Document.doc_id

    order_fn = asc if sort_order == "asc" else desc
    query = query.order_by(order_fn(sort_col)).limit(limit).offset(offset)
    result = await session.execute(query)
    return list(result.scalars().all()), total


async def update_document(
    session: AsyncSession, doc_id: str, user_id: Optional[int] = None, **kwargs
) -> Optional[Document]:
    doc = await get_document_by_id(session, doc_id, user_id=user_id)
    if not doc:
        return None
    for k, v in kwargs.items():
        setattr(doc, k, v)
    await session.flush()
    return doc


async def delete_document(
    session: AsyncSession, doc_id: str, user_id: Optional[int] = None
) -> bool:
    doc = await get_document_by_id(session, doc_id, user_id=user_id)
    if not doc:
        return False

    # Preserve conversation history references by marking snapshot as deleted
    await session.execute(
        update(ConversationDocument)
        .where(
            or_(
                ConversationDocument.document_id == doc.id,
                ConversationDocument.doc_id_snapshot == doc.doc_id,
            )
        )
        .values(is_deleted=True, document_id=None)
    )

    await session.delete(doc)
    await session.flush()
    return True


async def get_document_stats(session: AsyncSession, user_id: Optional[int] = None) -> dict:
    doc_filter = [Document.user_id == user_id] if user_id is not None else []
    conv_filter = [Conversation.user_id == user_id] if user_id is not None else []

    total_docs = (await session.execute(select(func.count(Document.id)).where(*doc_filter))).scalar() or 0
    indexed_docs = (
        await session.execute(
            select(func.count(Document.id)).where(Document.status == "indexed", *doc_filter)
        )
    ).scalar() or 0
    total_depts = (await session.execute(select(func.count(Department.id)))).scalar() or 0

    chunk_stmt = select(func.count(DocumentChunk.id)).join(Document, DocumentChunk.document_id == Document.id)
    if doc_filter:
        chunk_stmt = chunk_stmt.where(*doc_filter)
    total_chunks = (await session.execute(chunk_stmt)).scalar() or 0

    total_conversations = (
        await session.execute(select(func.count(Conversation.id)).where(*conv_filter))
    ).scalar() or 0

    recent_q = (
        select(Document)
        .options(selectinload(Document.department))
        .where(*doc_filter)
        .order_by(Document.created_at.desc())
        .limit(5)
    )
    recent = list((await session.execute(recent_q)).scalars().all())

    return {
        "total_documents": total_docs,
        "indexed_documents": indexed_docs,
        "total_departments": total_depts,
        "total_chunks": total_chunks,
        "total_conversations": total_conversations,
        "recent_documents": [d.to_dict() for d in recent],
    }


# ── Document Versions ────────────────────────────────────────────────

async def create_document_version(
    session: AsyncSession,
    document_id: int,
    version_number: int,
    file_hash: str,
    filepath: str,
    file_size_bytes: int = 0,
    total_pages: int = 0,
    changelog: Optional[str] = None,
) -> DocumentVersion:
    ver = DocumentVersion(
        document_id=document_id,
        version_number=version_number,
        file_hash=file_hash,
        filepath=filepath,
        file_size_bytes=file_size_bytes,
        total_pages=total_pages,
        changelog=changelog,
    )
    session.add(ver)
    await session.flush()
    return ver


# ── Document Chunks ──────────────────────────────────────────────────

async def create_chunks_batch(session: AsyncSession, chunks: List[dict]) -> List[DocumentChunk]:
    db_chunks = [DocumentChunk(**c) for c in chunks]
    session.add_all(db_chunks)
    await session.flush()
    return db_chunks


async def get_chunks_by_document(session: AsyncSession, document_id: int) -> List[DocumentChunk]:
    result = await session.execute(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
    )
    return list(result.scalars().all())


async def get_chunks_by_ids(session: AsyncSession, chunk_ids: List[str]) -> List[DocumentChunk]:
    if not chunk_ids:
        return []
    result = await session.execute(
        select(DocumentChunk)
        .options(selectinload(DocumentChunk.document).selectinload(Document.department))
        .where(DocumentChunk.chunk_id.in_(chunk_ids))
    )
    return list(result.scalars().all())


async def get_chunks_by_faiss_ids(session: AsyncSession, faiss_ids: List[int]) -> List[DocumentChunk]:
    if not faiss_ids:
        return []
    result = await session.execute(
        select(DocumentChunk)
        .options(selectinload(DocumentChunk.document).selectinload(Document.department))
        .where(DocumentChunk.faiss_index_id.in_(faiss_ids))
    )
    return list(result.scalars().all())


async def delete_chunks_by_document(session: AsyncSession, document_id: int) -> int:
    result = await session.execute(
        delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
    )
    return result.rowcount


# ── Conversations & Document Associations ────────────────────────────

async def create_conversation(
    session: AsyncSession,
    language: str = "en",
    title: str = "New Conversation",
    user_id: Optional[int] = None,
) -> Conversation:
    conv = Conversation(language=language, title=title, user_id=user_id)
    session.add(conv)
    await session.flush()
    return conv


async def get_conversation(
    session: AsyncSession, conversation_id: str, user_id: Optional[int] = None
) -> Optional[Conversation]:
    stmt = (
        select(Conversation)
        .options(
            selectinload(Conversation.messages),
            selectinload(Conversation.associated_documents).selectinload(ConversationDocument.document),
        )
        .where(Conversation.conversation_id == conversation_id)
    )
    if user_id is not None:
        stmt = stmt.where(Conversation.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def list_conversations(
    session: AsyncSession, limit: int = 50, offset: int = 0, user_id: Optional[int] = None
) -> List[Conversation]:
    stmt = select(Conversation)
    if user_id is not None:
        stmt = stmt.where(Conversation.user_id == user_id)
    stmt = stmt.order_by(Conversation.updated_at.desc()).limit(limit).offset(offset)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def update_conversation(
    session: AsyncSession, conversation_id: str, user_id: Optional[int] = None, **kwargs
) -> Optional[Conversation]:
    conv = await get_conversation(session, conversation_id, user_id=user_id)
    if not conv:
        return None
    for k, v in kwargs.items():
        if hasattr(conv, k):
            setattr(conv, k, v)
    conv.updated_at = datetime.utcnow()
    await session.flush()
    return conv


async def delete_conversation(
    session: AsyncSession, conversation_id: str, user_id: Optional[int] = None
) -> bool:
    conv = await get_conversation(session, conversation_id, user_id=user_id)
    if not conv:
        return False
    await session.delete(conv)
    await session.flush()
    return True


async def associate_document_with_conversation(
    session: AsyncSession,
    conversation_db_id: int,
    doc: Document,
    source_type: str = "referenced",
) -> None:
    """Create or update permanent association between a conversation and a document."""
    existing_q = await session.execute(
        select(ConversationDocument).where(
            ConversationDocument.conversation_id == conversation_db_id,
            ConversationDocument.doc_id_snapshot == doc.doc_id,
        )
    )
    existing = existing_q.scalar_one_or_none()
    if existing:
        existing.document_id = doc.id
        existing.is_deleted = False
        if source_type in ("attached", "selected"):
            existing.source_type = source_type
        return

    assoc = ConversationDocument(
        conversation_id=conversation_db_id,
        document_id=doc.id,
        doc_id_snapshot=doc.doc_id,
        filename_snapshot=doc.filename,
        title_snapshot=doc.title_mr or doc.title or doc.filename,
        source_type=source_type,
        is_deleted=False,
    )
    session.add(assoc)
    await session.flush()


async def get_conversation_document_ids(session: AsyncSession, conversation_db_id: int) -> List[str]:
    """Return active (non-deleted) permanent doc_ids linked to a conversation."""
    result = await session.execute(
        select(ConversationDocument)
        .options(selectinload(ConversationDocument.document))
        .where(ConversationDocument.conversation_id == conversation_db_id)
        .order_by(ConversationDocument.created_at.desc())
    )
    assocs = result.scalars().all()
    active_ids = []
    for ad in assocs:
        if ad.document and not ad.is_deleted and ad.document.status == "indexed":
            active_ids.append(ad.document.doc_id)
    return active_ids


# ── Messages ─────────────────────────────────────────────────────────

async def add_message(
    session: AsyncSession,
    conversation_id: int,
    role: str,
    content: str,
    sources: Optional[list] = None,
    related_questions: Optional[list] = None,
    language: Optional[str] = None,
    response_time: Optional[float] = None,
) -> Message:
    msg = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        sources_json=json.dumps(sources, ensure_ascii=False) if sources else None,
        related_questions_json=json.dumps(related_questions, ensure_ascii=False) if related_questions else None,
        language=language,
        response_time=response_time,
    )
    session.add(msg)
    await session.flush()
    return msg


# ── Processing Jobs ──────────────────────────────────────────────────

async def create_processing_job(session: AsyncSession, document_id: int) -> ProcessingJob:
    job = ProcessingJob(document_id=document_id, status="uploaded", stage="uploaded")
    session.add(job)
    await session.flush()
    return job


async def update_processing_job(session: AsyncSession, job_id: int, **kwargs) -> None:
    result = await session.execute(select(ProcessingJob).where(ProcessingJob.id == job_id))
    job = result.scalar_one_or_none()
    if job:
        for k, v in kwargs.items():
            setattr(job, k, v)
        await session.flush()


# ── Saved Summaries (Per-User Isolated) ──────────────────────────────

async def create_saved_summary(
    session: AsyncSession,
    user_id: int,
    document: Document,
    language: str,
    summary_type: str,
    summary_markdown: str,
    title: Optional[str] = None,
) -> SavedSummary:
    saved = SavedSummary(
        user_id=user_id,
        document_id=document.id,
        doc_id_snapshot=document.doc_id,
        title_snapshot=title or document.title_mr or document.title or document.filename,
        language=language,
        summary_type=summary_type,
        summary_markdown=summary_markdown,
    )
    session.add(saved)
    await session.flush()
    return saved


async def list_saved_summaries(
    session: AsyncSession, user_id: int, doc_id: Optional[str] = None, limit: int = 30
) -> List[SavedSummary]:
    stmt = select(SavedSummary).where(SavedSummary.user_id == user_id)
    if doc_id:
        stmt = stmt.where(SavedSummary.doc_id_snapshot == doc_id)
    stmt = stmt.order_by(SavedSummary.created_at.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def delete_saved_summary(session: AsyncSession, summary_id: str | int, user_id: int) -> bool:
    if isinstance(summary_id, int) or (isinstance(summary_id, str) and summary_id.isdigit()):
        cond = SavedSummary.id == int(summary_id)
    else:
        cond = SavedSummary.summary_id == str(summary_id)
    res = await session.execute(
        select(SavedSummary).where(cond, SavedSummary.user_id == user_id)
    )
    rec = res.scalar_one_or_none()
    if not rec:
        return False
    await session.delete(rec)
    await session.flush()
    return True
