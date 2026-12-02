"""
GR Sarthi – Custom exceptions and global error handlers.
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse


class GRSarthiError(Exception):
    """Base exception for GR Sarthi."""

    def __init__(self, message: str = "An internal error occurred", status_code: int = 500):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


class DocumentNotFoundError(GRSarthiError):
    def __init__(self, doc_id: str = ""):
        super().__init__(f"Document not found: {doc_id}", 404)


class DocumentProcessingError(GRSarthiError):
    def __init__(self, message: str = "Failed to process document"):
        super().__init__(message, 422)


class InvalidPDFError(GRSarthiError):
    def __init__(self, message: str = "Invalid or corrupted PDF file"):
        super().__init__(message, 400)


class FileTooLargeError(GRSarthiError):
    def __init__(self, max_mb: int = 50):
        super().__init__(f"File exceeds maximum size of {max_mb}MB", 413)


class GeminiAPIError(GRSarthiError):
    def __init__(self, message: str = "Gemini API request failed"):
        super().__init__(message, 502)


class EmbeddingError(GRSarthiError):
    def __init__(self, message: str = "Failed to generate embeddings"):
        super().__init__(message, 500)


class RetrievalError(GRSarthiError):
    def __init__(self, message: str = "Document retrieval failed"):
        super().__init__(message, 500)


class ConversationNotFoundError(GRSarthiError):
    def __init__(self, conversation_id: str = ""):
        super().__init__(f"Conversation not found: {conversation_id}", 404)


class RateLimitError(GRSarthiError):
    def __init__(self):
        super().__init__("Too many requests. Please wait and try again.", 429)


# --- FastAPI Error Handlers ---

async def grsarthi_exception_handler(request: Request, exc: GRSarthiError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.message, "type": type(exc).__name__},
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": "An unexpected error occurred", "type": "InternalServerError"},
    )
