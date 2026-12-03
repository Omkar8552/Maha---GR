"""
GR Sarthi – End-to-End Multilingual RAG Orchestration Pipeline.

Coordinates:
Query Processing -> Hybrid Retrieval -> Reranking -> Evidence Validation -> Streaming Generation -> Citations
Also integrates conversational summary triggers with SummaryAgent and full diagnostic telemetry.
"""

from __future__ import annotations

import logging
import time
from typing import AsyncGenerator, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.summary_agent import SummaryAgent
from app.database import crud
from app.rag.generator import AnswerGenerator, Citation, GeneratedAnswer, UNAVAILABLE_MESSAGES
from app.rag.query_processor import ProcessedQuery, QueryProcessor
from app.rag.reranker import Reranker
from app.rag.retriever import HybridRetriever, RetrievedChunk

logger = logging.getLogger("gr_sarthi.rag_pipeline")


class RAGPipeline:
    """Complete RAG Execution Engine with multi-turn context awareness, summarization, and strict evidence bounds."""

    def __init__(self):
        self.query_processor = QueryProcessor()
        self.retriever = HybridRetriever()
        self.reranker = Reranker()
        self.generator = AnswerGenerator()
        self.summary_agent = SummaryAgent()

    async def execute_query(
        self,
        query: str,
        session: AsyncSession,
        preferred_language: Optional[str] = None,
        top_k: int = 5,
        chat_history: Optional[List[dict]] = None,
        priority_document_id: Optional[str] = None,
        document_ids: Optional[List[str]] = None,
        search_scope: str = "all",
        user_id: Optional[int] = None,
    ) -> GeneratedAnswer:
        """Execute full RAG pipeline and return a complete answer with citations."""
        start_time = time.time()

        processed: ProcessedQuery = self.query_processor.process(
            query, chat_history=chat_history
        )
        lang = preferred_language if preferred_language in ("mr", "hi", "en") else processed.detected_language
        if lang not in ("mr", "hi", "en"):
            lang = "en"

        logger.info(
            "RAG Start | query='%s' | detected_lang=%s | preferred_lang=%s | selected_docs=%s | priority_doc=%s | scope=%s",
            processed.original_query,
            processed.detected_language,
            lang,
            document_ids or [],
            priority_document_id,
            search_scope,
        )

        # Check if user explicitly selected a document whose processing failed or requires OCR
        if search_scope == "selected" and document_ids:
            for d_id in document_ids:
                target_doc = await crud.get_document_by_id(session, d_id, user_id=user_id)
                if target_doc and target_doc.status == "failed":
                    err_detail = target_doc.error_message or "Text/OCR extraction failed."
                    return GeneratedAnswer(
                        answer_text=(
                            f"Document `{target_doc.filename}` ({target_doc.doc_id}) could not be indexed: {err_detail}. "
                            "Please reprocess the document in the Document Library."
                        ),
                        language=lang,
                        citations=[],
                        related_questions=[],
                        is_unavailable=True,
                    )

        candidates: List[RetrievedChunk] = await self.retriever.retrieve(
            processed,
            session,
            top_k=20,
            expand_neighbors=True,
            priority_document_id=priority_document_id,
            document_ids=document_ids,
            search_scope=search_scope,
            user_id=user_id,
        )

        top_chunks: List[RetrievedChunk] = self.reranker.rerank(
            candidates, processed, top_k=top_k
        )

        if not top_chunks:
            logger.info("RAG Result | No candidate chunks retrieved. Returning unavailable message.")
            return GeneratedAnswer(
                answer_text=UNAVAILABLE_MESSAGES[lang],
                language=lang,
                citations=[],
                related_questions=[],
                is_unavailable=True,
            )

        # Conversational summary trigger (uses the exact same SummaryAgent logic as Summary Generator)
        if processed.is_summary_query and top_chunks:
            target_doc_id = (
                (document_ids[0] if document_ids else None)
                or priority_document_id
                or top_chunks[0].doc_id
            )
            if target_doc_id:
                q_low = processed.normalized_query.lower()
                sum_type = (
                    "short"
                    if any(k in q_low for k in ("short", "brief", "थोडक्यात", "संक्षिप्त"))
                    else ("section_wise" if any(k in q_low for k in ("section", "page-by-page", "विभागवार", "पृष्ठनिहाय")) else "detailed")
                )
                sum_res = await self.summary_agent.summarize_document(
                    doc_id=target_doc_id,
                    session=session,
                    language=lang,
                    summary_type=sum_type,
                    user_id=user_id,
                )
                summary_text = sum_res.get("summary_markdown", "")
                if summary_text:
                    citations = self.generator.extract_citations(top_chunks)
                    return GeneratedAnswer(
                        answer_text=summary_text,
                        language=lang,
                        citations=citations,
                        related_questions=[],
                        is_unavailable=False,
                    )

        citations: List[Citation] = self.generator.extract_citations(top_chunks)

        accumulated_text = ""
        async for token in self.generator.generate_stream(
            processed,
            top_chunks,
            preferred_language=lang,
            chat_history=chat_history,
        ):
            accumulated_text += token

        clean_body, related_q = self.generator.parse_related_questions(accumulated_text)
        is_unavail = clean_body.strip() == UNAVAILABLE_MESSAGES[lang]
        if is_unavail:
            citations = []
            related_q = []

        elapsed = time.time() - start_time
        logger.info("RAG Complete | elapsed=%.2fs | unavailable=%s", elapsed, is_unavail)

        return GeneratedAnswer(
            answer_text=clean_body,
            language=lang,
            citations=citations,
            related_questions=related_q,
            is_unavailable=is_unavail,
        )

    async def execute_query_stream(
        self,
        query: str,
        session: AsyncSession,
        preferred_language: Optional[str] = None,
        top_k: int = 5,
        chat_history: Optional[List[dict]] = None,
        priority_document_id: Optional[str] = None,
        document_ids: Optional[List[str]] = None,
        search_scope: str = "all",
        user_id: Optional[int] = None,
    ) -> AsyncGenerator[Dict, None]:
        """Stream SSE event dictionary payloads with full diagnostic telemetry."""
        start_time = time.time()

        processed: ProcessedQuery = self.query_processor.process(
            query, chat_history=chat_history
        )
        lang = preferred_language if preferred_language in ("mr", "hi", "en") else processed.detected_language
        if lang not in ("mr", "hi", "en"):
            lang = "en"

        logger.info(
            "RAG Stream Start | query='%s' | detected_lang=%s | preferred_lang=%s | selected_docs=%s | priority_doc=%s | scope=%s",
            processed.original_query,
            processed.detected_language,
            lang,
            document_ids or [],
            priority_document_id,
            search_scope,
        )

        # Check explicit failed document selection
        if search_scope == "selected" and document_ids:
            for d_id in document_ids:
                target_doc = await crud.get_document_by_id(session, d_id, user_id=user_id)
                if target_doc and target_doc.status == "failed":
                    err_msg = (
                        f"Document `{target_doc.filename}` ({target_doc.doc_id}) failed processing: "
                        f"{target_doc.error_message or 'OCR/Extraction error'}. Please reprocess it in the Document Library."
                    )
                    yield {"type": "metadata", "detected_language": lang, "citations": [], "total_evidence_chunks": 0}
                    yield {"type": "token", "token": err_msg}
                    yield {"type": "done", "full_answer": err_msg, "related_questions": [], "elapsed_seconds": 0.1}
                    return

        candidates = await self.retriever.retrieve(
            processed,
            session,
            top_k=20,
            expand_neighbors=True,
            priority_document_id=priority_document_id,
            document_ids=document_ids,
            search_scope=search_scope,
            user_id=user_id,
        )
        top_chunks = self.reranker.rerank(candidates, processed, top_k=top_k)

        if not top_chunks:
            yield {
                "type": "metadata",
                "detected_language": lang,
                "citations": [],
                "total_evidence_chunks": 0,
            }
            unavail = UNAVAILABLE_MESSAGES[lang]
            yield {"type": "token", "token": unavail}
            yield {
                "type": "done",
                "full_answer": unavail,
                "related_questions": [],
                "elapsed_seconds": round(time.time() - start_time, 2),
            }
            return

        # Conversational summary trigger (uses the exact same SummaryAgent logic as Summary Generator)
        if processed.is_summary_query and top_chunks:
            target_doc_id = (
                (document_ids[0] if document_ids else None)
                or priority_document_id
                or top_chunks[0].doc_id
            )
            if target_doc_id:
                q_low = processed.normalized_query.lower()
                sum_type = (
                    "short"
                    if any(k in q_low for k in ("short", "brief", "थोडक्यात", "संक्षिप्त"))
                    else ("section_wise" if any(k in q_low for k in ("section", "page-by-page", "विभागवार", "पृष्ठनिहाय")) else "detailed")
                )
                sum_res = await self.summary_agent.summarize_document(
                    doc_id=target_doc_id,
                    session=session,
                    language=lang,
                    summary_type=sum_type,
                    user_id=user_id,
                )
                summary_text = sum_res.get("summary_markdown", "")
                if summary_text:
                    citations = self.generator.extract_citations(top_chunks)
                    yield {
                        "type": "metadata",
                        "detected_language": lang,
                        "citations": [
                            {
                                "document_name": c.document_name,
                                "gr_number": c.gr_number,
                                "page_number": c.page_number,
                                "department": c.department,
                                "excerpt": c.excerpt,
                                "doc_id": c.doc_id,
                                "document_id": c.document_id,
                            }
                            for c in citations
                        ],
                        "total_evidence_chunks": len(top_chunks),
                    }
                    yield {"type": "token", "token": summary_text}
                    yield {
                        "type": "done",
                        "full_answer": summary_text,
                        "related_questions": [],
                        "elapsed_seconds": round(time.time() - start_time, 2),
                    }
                    return

        # Pre-validate evidence BEFORE emitting citations in metadata so unavailable answers never show false citations!
        is_valid, val_reason = self.generator.validate_evidence(processed, top_chunks)
        if not is_valid:
            logger.info("RAG Stream Evidence Rejected | reason=%s", val_reason)
            yield {
                "type": "metadata",
                "detected_language": lang,
                "citations": [],
                "total_evidence_chunks": 0,
            }
            unavail = UNAVAILABLE_MESSAGES[lang]
            yield {"type": "token", "token": unavail}
            yield {
                "type": "done",
                "full_answer": unavail,
                "related_questions": [],
                "elapsed_seconds": round(time.time() - start_time, 2),
            }
            return

        citations = self.generator.extract_citations(top_chunks)

        yield {
            "type": "metadata",
            "detected_language": lang,
            "citations": [
                {
                    "document_name": c.document_name,
                    "gr_number": c.gr_number,
                    "page_number": c.page_number,
                    "department": c.department,
                    "excerpt": c.excerpt,
                    "doc_id": c.doc_id,
                    "document_id": c.document_id,
                }
                for c in citations
            ],
            "total_evidence_chunks": len(top_chunks),
        }

        accumulated = ""
        async for token in self.generator.generate_stream(
            processed,
            top_chunks,
            preferred_language=lang,
            chat_history=chat_history,
        ):
            accumulated += token
            yield {"type": "token", "token": token}

        clean_body, related_q = self.generator.parse_related_questions(accumulated)
        if clean_body.strip() == UNAVAILABLE_MESSAGES[lang]:
            citations = []
            related_q = []

        elapsed = time.time() - start_time
        yield {
            "type": "done",
            "full_answer": clean_body,
            "related_questions": related_q,
            "elapsed_seconds": round(elapsed, 2),
        }
