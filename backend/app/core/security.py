"""
GR Sarthi – Security utilities: input sanitization, file validation, rate limiting.
"""

from __future__ import annotations

import hashlib
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Optional

from fastapi import Request, UploadFile

from app.core.config import settings
from app.core.exceptions import FileTooLargeError, InvalidPDFError, RateLimitError

# --- Rate Limiter (in-memory, per-IP) ---

_request_log: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(client_ip: str) -> None:
    """Raise RateLimitError if the client exceeds RPM limit."""
    now = time.time()
    window = 60.0
    _request_log[client_ip] = [
        t for t in _request_log[client_ip] if now - t < window
    ]
    if len(_request_log[client_ip]) >= settings.rate_limit_rpm:
        raise RateLimitError()
    _request_log[client_ip].append(now)


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# --- File Validation ---

PDF_MAGIC_BYTES = b"%PDF"


async def validate_pdf_upload(file: UploadFile) -> bytes:
    """
    Validate uploaded PDF: check extension, magic bytes, and file size.
    Returns the full file content bytes.
    """
    # Check filename extension
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise InvalidPDFError("File must have a .pdf extension")

    # Read content
    content = await file.read()
    await file.seek(0)

    # Check size
    if len(content) > settings.max_pdf_size_bytes:
        raise FileTooLargeError(settings.max_pdf_size_mb)

    # Check empty
    if len(content) == 0:
        raise InvalidPDFError("Uploaded file is empty")

    # Check magic bytes
    if not content[:4].startswith(PDF_MAGIC_BYTES):
        raise InvalidPDFError("File does not appear to be a valid PDF")

    return content


def compute_file_hash(content: bytes) -> str:
    """SHA-256 hash for duplicate detection."""
    return hashlib.sha256(content).hexdigest()


# --- Input Sanitization ---

def sanitize_text_input(text: str, max_length: int = 2000) -> str:
    """Clean user text input: strip, limit length, remove control characters."""
    if not text:
        return ""
    # Remove null bytes and control characters (keep newlines, tabs)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = text.strip()
    return text[:max_length]


def sanitize_filename(filename: str) -> str:
    """Create a safe filename preserving Devanagari characters."""
    # Remove path separators and null bytes
    filename = filename.replace("/", "_").replace("\\", "_").replace("\x00", "")
    # Keep alphanumeric, Devanagari (U+0900-U+097F), dots, hyphens, underscores
    filename = re.sub(r"[^\w\u0900-\u097F.\-]", "_", filename)
    return filename[:255]
