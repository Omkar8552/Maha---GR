"""
GR Sarthi – SQLAlchemy ORM models for all database entities.

Supports:
- Users & Preferences
- Departments
- Documents with permanent IDs (DOC-10001...) and version tracking
- Document Versions & Processing Jobs
- Document Chunks & FAISS Index References
- Conversations, Messages, Citations & Conversation-Document Associations
"""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


def _generate_uuid() -> str:
    return str(uuid.uuid4())


# ── Users & Preferences ──────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(120), unique=True, nullable=False)
    email = Column(String(255), unique=True, nullable=True)
    phone_number = Column(String(32), unique=True, nullable=True)
    full_name = Column(String(255), default="Demo User")
    password_hash = Column(String(255), nullable=True)
    auth_provider = Column(String(32), default="local")  # local, google, hybrid
    google_sub = Column(String(255), unique=True, nullable=True)
    avatar_url = Column(String(500), nullable=True)
    is_email_verified = Column(Boolean, default=False)
    is_phone_verified = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    last_login_at = Column(DateTime, nullable=True)
    role = Column(String(50), default="citizen")
    preferences_json = Column(Text, default='{"language": "mr", "theme": "light"}')
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    def to_dict(self) -> dict:
        try:
            prefs = json.loads(self.preferences_json) if self.preferences_json else {}
        except Exception:
            prefs = {}
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "phone_number": self.phone_number,
            "full_name": self.full_name,
            "auth_provider": self.auth_provider or "local",
            "avatar_url": self.avatar_url,
            "is_email_verified": bool(self.is_email_verified),
            "is_phone_verified": bool(self.is_phone_verified),
            "role": self.role,
            "preferences": prefs,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class OTPVerification(Base):
    __tablename__ = "otp_verifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    destination = Column(String(255), nullable=False, index=True)
    channel = Column(String(16), nullable=False)  # email, sms
    purpose = Column(String(32), default="login")  # login, reset, verify
    otp_hash = Column(String(128), nullable=False)
    salt = Column(String(64), nullable=False)
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=5)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(500), nullable=True)
    is_revoked = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    last_seen_at = Column(DateTime, server_default=func.now())
    created_at = Column(DateTime, server_default=func.now())


class SavedSummary(Base):
    __tablename__ = "saved_summaries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    summary_id = Column(String(64), unique=True, nullable=False, default=_generate_uuid)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    doc_id_snapshot = Column(String(64), nullable=False)
    title_snapshot = Column(String(500), nullable=True)
    language = Column(String(10), nullable=False, default="mr")
    summary_type = Column(String(32), nullable=False, default="detailed")
    summary_markdown = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "summary_id": self.summary_id,
            "user_id": self.user_id,
            "document_id": self.document_id,
            "doc_id": self.doc_id_snapshot,
            "title": self.title_snapshot,
            "language": self.language,
            "summary_type": self.summary_type,
            "summary_markdown": self.summary_markdown,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ── Departments ──────────────────────────────────────────────────────

class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False, unique=True)
    name_mr = Column(String(255), nullable=True)
    name_hi = Column(String(255), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    documents = relationship("Document", back_populates="department")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "name_mr": self.name_mr,
            "name_hi": self.name_hi,
        }


# ── Documents ────────────────────────────────────────────────────────

class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    doc_id = Column(String(64), unique=True, nullable=False, default=_generate_uuid)  # Permanent ID: DOC-10001
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    gr_number = Column(String(255), nullable=True)
    title = Column(String(500), nullable=True)
    title_mr = Column(String(500), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    publication_date = Column(Date, nullable=True)
    filename = Column(String(255), nullable=False)
    filepath = Column(String(500), nullable=False)
    file_hash = Column(String(64), nullable=True)
    file_size_bytes = Column(Integer, default=0)
    status = Column(String(50), default="uploaded")  # uploaded, processing, indexed, failed
    processing_stage = Column(String(64), default="uploaded")  # uploaded, processing, text_extracted, ocr_required, embedding_in_progress, indexed, failed
    indexing_status = Column(String(64), default="pending")  # pending, in_progress, indexed, failed
    ocr_required = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)
    current_version = Column(Integer, default=1)
    total_pages = Column(Integer, default=0)
    total_chunks = Column(Integer, default=0)
    description = Column(Text, nullable=True)
    language = Column(String(50), default="mr")
    source_url = Column(String(1000), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    department = relationship("Department", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    processing_jobs = relationship("ProcessingJob", back_populates="document", cascade="all, delete-orphan")
    versions = relationship("DocumentVersion", back_populates="document", cascade="all, delete-orphan",
                            order_by="DocumentVersion.version_number.desc()")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "doc_id": self.doc_id,
            "user_id": self.user_id,
            "gr_number": self.gr_number,
            "title": self.title,
            "title_mr": self.title_mr,
            "department": self.department.to_dict() if self.department else None,
            "publication_date": self.publication_date.isoformat() if self.publication_date else None,
            "filename": self.filename,
            "file_size_bytes": self.file_size_bytes or 0,
            "status": self.status,
            "processing_stage": self.processing_stage or self.status,
            "indexing_status": self.indexing_status or ("indexed" if self.status == "indexed" else "pending"),
            "ocr_required": bool(self.ocr_required),
            "error_message": self.error_message,
            "current_version": self.current_version or 1,
            "total_pages": self.total_pages,
            "total_chunks": self.total_chunks,
            "description": self.description,
            "language": self.language,
            "source_url": self.source_url,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


# ── Document Versions ────────────────────────────────────────────────

class DocumentVersion(Base):
    __tablename__ = "document_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    version_number = Column(Integer, nullable=False, default=1)
    file_hash = Column(String(64), nullable=False)
    filepath = Column(String(500), nullable=False)
    file_size_bytes = Column(Integer, default=0)
    total_pages = Column(Integer, default=0)
    changelog = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    document = relationship("Document", back_populates="versions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "document_id": self.document_id,
            "version_number": self.version_number,
            "file_hash": self.file_hash,
            "file_size_bytes": self.file_size_bytes,
            "total_pages": self.total_pages,
            "changelog": self.changelog,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ── Document Chunks ──────────────────────────────────────────────────

class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chunk_id = Column(String(64), unique=True, nullable=False, default=_generate_uuid)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    page_number = Column(Integer, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    section_heading = Column(Text, nullable=True)
    faiss_index_id = Column(Integer, nullable=True)
    language = Column(String(10), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    document = relationship("Document", back_populates="chunks")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "page_number": self.page_number,
            "chunk_index": self.chunk_index,
            "content": self.content,
            "section_heading": self.section_heading,
            "faiss_index_id": self.faiss_index_id,
            "language": self.language,
        }


# ── Conversations ────────────────────────────────────────────────────

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String(64), unique=True, nullable=False, default=_generate_uuid)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(500), default="New Conversation")
    language = Column(String(10), default="en")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )
    associated_documents = relationship(
        "ConversationDocument",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ConversationDocument.created_at",
    )

    def to_dict(self, include_messages: bool = False) -> dict:
        result = {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "title": self.title,
            "language": self.language,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_messages:
            result["messages"] = [m.to_dict() for m in self.messages]
            result["associated_documents"] = [ad.to_dict() for ad in self.associated_documents]
        return result


# ── Conversation-Document Associations ───────────────────────────────

class ConversationDocument(Base):
    __tablename__ = "conversation_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    doc_id_snapshot = Column(String(64), nullable=False)  # Permanent DOC-10001 reference preserved even if deleted
    filename_snapshot = Column(String(255), nullable=False)
    title_snapshot = Column(String(500), nullable=True)
    source_type = Column(String(32), default="referenced")  # attached, selected, cited, referenced
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("conversation_id", "doc_id_snapshot", name="uq_conv_doc_snapshot"),
    )

    conversation = relationship("Conversation", back_populates="associated_documents")
    document = relationship("Document")

    def to_dict(self) -> dict:
        doc_exists = self.document is not None and not self.is_deleted
        return {
            "id": self.id,
            "doc_id": self.document.doc_id if self.document else self.doc_id_snapshot,
            "filename": self.document.filename if self.document else self.filename_snapshot,
            "title": (self.document.title_mr or self.document.title) if self.document else self.title_snapshot,
            "status": self.document.status if self.document else "deleted",
            "source_type": self.source_type,
            "is_deleted": not doc_exists,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ── Messages ─────────────────────────────────────────────────────────

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)  # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    sources_json = Column(Text, nullable=True)  # JSON array of citation objects
    related_questions_json = Column(Text, nullable=True)  # JSON array of strings
    language = Column(String(10), nullable=True)
    response_time = Column(Float, nullable=True)  # seconds
    created_at = Column(DateTime, server_default=func.now())

    conversation = relationship("Conversation", back_populates="messages")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "role": self.role,
            "content": self.content,
            "sources": json.loads(self.sources_json) if self.sources_json else [],
            "related_questions": json.loads(self.related_questions_json) if self.related_questions_json else [],
            "language": self.language,
            "response_time": self.response_time,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# ── Processing Jobs ──────────────────────────────────────────────────

class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), default="uploaded")  # uploaded, processing, text_extracted, ocr_required, embedding_in_progress, completed, failed
    stage = Column(String(64), default="uploaded")
    error_message = Column(Text, nullable=True)
    progress = Column(Float, default=0.0)  # 0.0 to 1.0
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    document = relationship("Document", back_populates="processing_jobs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "document_id": self.document_id,
            "status": self.status,
            "stage": self.stage or self.status,
            "error_message": self.error_message,
            "progress": self.progress,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
