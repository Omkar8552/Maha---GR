"""
GR Sarthi – Hybrid Multilingual Retriever (FAISS + BM25 + Scoped Fallback + Neighbor Expansion).

Combines:
- Dense semantic vector search via FAISS
- Sparse keyword search via BM25 with Devanagari & Sakal-bridged tokenization
- Reciprocal Rank Fusion (RRF)
- Strict scoping when specific documents are selected, or Global Document Library search
- Direct scoped scoring fallback so selected documents are never missed due to global top-K caps
- Neighbor chunk expansion (chunk_index ± 1) for context continuity
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.dependencies import (
    get_bm25_corpus_ids,
    get_bm25_index,
    get_faiss_index,
)
from app.core.text_utils import indic_tokenize
from app.database import crud
from app.database.models import Document, DocumentChunk
from app.ingestion.embedder import MultilingualEmbedder
from app.rag.query_processor import ProcessedQuery

logger = logging.getLogger("gr_sarthi.retriever")


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: int
    filename: str
    gr_number: Optional[str]
    title: Optional[str]
    department_name: Optional[str]
    page_number: int
    chunk_index: int
    content: str
    section_heading: Optional[str]
    score: float
    retrieval_method: str  # 'hybrid', 'semantic', 'keyword', 'scoped', 'neighbor'
    doc_id: Optional[str] = None
    publication_date: Optional[str] = None
    semantic_score: float = 0.0


class HybridRetriever:
    """Orchestrates multi-stage hybrid retrieval across FAISS and BM25."""

    def __init__(self):
        self.embedder = MultilingualEmbedder()

    async def retrieve(
        self,
        processed_query: ProcessedQuery,
        session: AsyncSession,
        top_k: int = settings.retrieval_top_k,
        expand_neighbors: bool = True,
        min_threshold: float = 0.18,
        priority_document_id: Optional[str] = None,
        document_ids: Optional[List[str]] = None,
        search_scope: str = "all",
        user_id: Optional[int] = None,
    ) -> List[RetrievedChunk]:
        """
        Execute hybrid retrieval, score fusion, and neighbor expansion.
        Strictly scoped to `user_id` when provided so users can never retrieve another user's documents.
        """
        count_stmt = select(func.count(Document.id)).where(Document.status == "indexed")
        if user_id is not None:
            count_stmt = count_stmt.where(Document.user_id == user_id)
        indexed_count_res = await session.execute(count_stmt)
        total_indexed_docs = indexed_count_res.scalar() or 0

        if total_indexed_docs == 0:
            logger.warning("RAG Diagnostic | 0 indexed documents exist for user_id=%s.", user_id)
            return []

        target_doc_ids = list(dict.fromkeys([d for d in (document_ids or []) if d]))
        if priority_document_id and priority_document_id not in target_doc_ids:
            boost_ids = {priority_document_id}
        else:
            boost_ids = set(target_doc_ids)

        if processed_query.extracted_doc_id:
            boost_ids.add(processed_query.extracted_doc_id)

        # 1. Semantic Retrieval via FAISS
        effective_top_k = max(top_k * 3, 40) if (boost_ids or target_doc_ids) else max(top_k, 20)
        semantic_scores = self._semantic_search(
            processed_query, top_k=effective_top_k, min_threshold=min_threshold
        )

        # 2. Keyword Retrieval via BM25 (using both raw and expanded cross-lingual tokens)
        keyword_scores = self._bm25_search(processed_query, top_k=effective_top_k)

        # 3. Reciprocal Rank Fusion
        fused_scores = self._reciprocal_rank_fusion(
            semantic_scores,
            keyword_scores,
            k=60,
            semantic_weight=settings.semantic_weight,
            bm25_weight=settings.bm25_weight,
        )

        sorted_chunk_uuids = sorted(
            fused_scores.keys(), key=lambda uid: fused_scores[uid], reverse=True
        )[: max(top_k * 3, 30)]

        # 4. Fetch chunk records from DB (strictly filtering to status == 'indexed' AND user_id)
        chunk_records = await crud.get_chunks_by_ids(session, sorted_chunk_uuids)
        chunk_map = {
            c.chunk_id: c
            for c in chunk_records
            if c.document
            and c.document.status == "indexed"
            and (user_id is None or c.document.user_id == user_id)
        }

        retrieved_list: List[RetrievedChunk] = []
        for uid in sorted_chunk_uuids:
            chunk = chunk_map.get(uid)
            if not chunk or not chunk.document:
                continue

            doc = chunk.document
            # Enforce strict scope if user selected specific documents
            if search_scope == "selected" and target_doc_ids:
                if doc.doc_id not in target_doc_ids and str(doc.id) not in target_doc_ids and doc.filename not in target_doc_ids:
                    continue

            dept_name = doc.department.name if doc.department else None
            score = fused_scores[uid]
            sem_s = semantic_scores.get(uid, 0.0)

            # Priority boost for attached / active / mentioned doc_id
            if boost_ids and (
                doc.doc_id in boost_ids
                or str(doc.id) in boost_ids
                or doc.filename in boost_ids
            ):
                score += 1.5

            # Boost if GR number explicitly matches query
            if processed_query.extracted_gr_number and doc.gr_number:
                if processed_query.extracted_gr_number.lower() in doc.gr_number.lower():
                    score += 0.8

            retrieved_list.append(
                RetrievedChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    filename=doc.filename,
                    gr_number=doc.gr_number,
                    title=doc.title_mr or doc.title,
                    department_name=dept_name,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    section_heading=chunk.section_heading,
                    score=score,
                    retrieval_method="hybrid",
                    doc_id=doc.doc_id,
                    publication_date=doc.publication_date.isoformat() if doc.publication_date else None,
                    semantic_score=sem_s,
                )
            )

        # 5. Scoped Fallback: If specific docs were targeted (attached/selected) and fewer than 3 chunks found,
        # directly score chunks of those targeted documents so nothing is lost to global top-K truncation!
        scoped_target_ids = target_doc_ids if (search_scope == "selected" and target_doc_ids) else (
            [priority_document_id] if priority_document_id else []
        )
        if scoped_target_ids and len(retrieved_list) < 4:
            scoped_chunks = await self._direct_scoped_search(
                processed_query,
                session,
                scoped_target_ids,
                existing_uuids={c.chunk_id for c in retrieved_list},
                user_id=user_id,
            )
            retrieved_list.extend(scoped_chunks)

        # Global safety fallback: scan user's own indexed chunks directly if global FAISS top-K missed them
        if not retrieved_list:
            retrieved_list = await self._direct_global_fallback(
                processed_query, session, limit=top_k, user_id=user_id
            )

        retrieved_list.sort(key=lambda c: c.score, reverse=True)
        retrieved_list = retrieved_list[:top_k]

        # 6. Neighbor Chunk Expansion
        if expand_neighbors and retrieved_list:
            retrieved_list = await self._expand_neighbors(retrieved_list, session, user_id=user_id)

        logger.info(
            "RAG Retrieval Diagnostic | docs_searched=%d | scope=%s | target_docs=%s | retrieved=%d | top=%s",
            total_indexed_docs,
            search_scope,
            target_doc_ids or ([priority_document_id] if priority_document_id else "ALL"),
            len(retrieved_list),
            [(c.doc_id, c.filename, f"P.{c.page_number}", round(c.score, 4)) for c in retrieved_list[:5]],
        )

        return retrieved_list

    def _semantic_search(
        self, processed_query: ProcessedQuery, top_k: int, min_threshold: float = 0.18
    ) -> Dict[str, float]:
        """Query FAISS index using normalized embedding vectors across query + expansions."""
        faiss_idx = get_faiss_index()
        if not faiss_idx or faiss_idx.total_vectors == 0:
            return {}

        queries_to_run = [processed_query.normalized_query]
        for alt in (processed_query.expanded_queries or [])[:3]:
            if alt not in queries_to_run:
                queries_to_run.append(alt)

        scores: Dict[str, float] = {}
        for q_text in queries_to_run:
            q_vec = self.embedder.embed_query(q_text)
            results = faiss_idx.search(q_vec, top_k=top_k)
            for chunk_uid, score, _ in results:
                if score >= min_threshold:
                    if chunk_uid not in scores or score > scores[chunk_uid]:
                        scores[chunk_uid] = score

        return scores

    def _bm25_search(self, processed_query: ProcessedQuery, top_k: int) -> Dict[str, float]:
        """Perform BM25 keyword search with Devanagari + Sakal canonical tokenization across expansions."""
        bm25 = get_bm25_index()
        corpus_ids = get_bm25_corpus_ids()

        if not bm25 or not corpus_ids:
            return {}

        combined_q = " ".join([processed_query.normalized_query] + (processed_query.expanded_queries or []))
        tokens = indic_tokenize(combined_q)
        if not tokens:
            return {}

        raw_scores = bm25.get_scores(tokens)
        top_indices = sorted(
            range(len(raw_scores)), key=lambda i: raw_scores[i], reverse=True
        )[:top_k]

        max_s = float(max(raw_scores)) if len(raw_scores) > 0 and max(raw_scores) > 0 else 1.0
        scores: Dict[str, float] = {}
        for idx in top_indices:
            if raw_scores[idx] > 0.2:
                chunk_uid = corpus_ids[idx]
                scores[chunk_uid] = float(raw_scores[idx] / max_s)

        return scores

    async def _direct_scoped_search(
        self,
        processed_query: ProcessedQuery,
        session: AsyncSession,
        doc_identifiers: List[str],
        existing_uuids: Set[str],
        user_id: Optional[int] = None,
    ) -> List[RetrievedChunk]:
        """Score chunks belonging directly to targeted document(s) when explicitly attached/selected."""
        id_filters = [
            Document.doc_id.in_(doc_identifiers),
            Document.filename.in_(doc_identifiers),
        ]
        numeric_ids = [int(x) for x in doc_identifiers if str(x).isdigit()]
        if numeric_ids:
            id_filters.append(Document.id.in_(numeric_ids))

        where_clauses = [Document.status == "indexed", or_(*id_filters)]
        if user_id is not None:
            where_clauses.append(Document.user_id == user_id)

        stmt = (
            select(DocumentChunk)
            .join(Document, DocumentChunk.document_id == Document.id)
            .options(selectinload(DocumentChunk.document).selectinload(Document.department))
            .where(*where_clauses)
            .order_by(DocumentChunk.chunk_index)
        )
        res = await session.execute(stmt)
        chunks = [c for c in res.scalars().all() if c.chunk_id not in existing_uuids]
        if not chunks:
            return []

        q_vec = self.embedder.embed_query(processed_query.normalized_query)
        chunk_vecs = self.embedder.embed_texts([c.content for c in chunks])
        sims = np.dot(chunk_vecs, q_vec)

        q_tokens = set(indic_tokenize(" ".join([processed_query.normalized_query] + processed_query.expanded_queries)))

        scored: List[RetrievedChunk] = []
        for c, sim in zip(chunks, sims):
            c_tokens = set(indic_tokenize(c.content))
            overlap = len(q_tokens & c_tokens) / max(len(q_tokens), 1)
            combined = float(sim) + 0.5 * overlap + 1.2  # scoped priority
            doc = c.document
            scored.append(
                RetrievedChunk(
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    filename=doc.filename,
                    gr_number=doc.gr_number,
                    title=doc.title_mr or doc.title,
                    department_name=doc.department.name if doc.department else None,
                    page_number=c.page_number,
                    chunk_index=c.chunk_index,
                    content=c.content,
                    section_heading=c.section_heading,
                    score=combined,
                    retrieval_method="scoped",
                    doc_id=doc.doc_id,
                    publication_date=doc.publication_date.isoformat() if doc.publication_date else None,
                    semantic_score=float(sim),
                )
            )
        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:6]

    async def _direct_global_fallback(
        self,
        processed_query: ProcessedQuery,
        session: AsyncSession,
        limit: int = 8,
        user_id: Optional[int] = None,
    ) -> List[RetrievedChunk]:
        """Fallback scan across the user's own indexed chunks if global FAISS top-K missed them."""
        if user_id is not None:
            stmt = (
                select(DocumentChunk)
                .join(Document, DocumentChunk.document_id == Document.id)
                .options(selectinload(DocumentChunk.document).selectinload(Document.department))
                .where(Document.status == "indexed", Document.user_id == user_id)
                .limit(200)
            )
            res = await session.execute(stmt)
            user_chunks = list(res.scalars().all())
            if not user_chunks:
                return []
            q_vec = self.embedder.embed_query(processed_query.normalized_query)
            c_vecs = self.embedder.embed_texts([c.content for c in user_chunks])
            sims = np.dot(c_vecs, q_vec)
            scored = []
            for c, sim in zip(user_chunks, sims):
                if float(sim) >= 0.14:
                    doc = c.document
                    scored.append(
                        RetrievedChunk(
                            chunk_id=c.chunk_id,
                            document_id=c.document_id,
                            filename=doc.filename,
                            gr_number=doc.gr_number,
                            title=doc.title_mr or doc.title,
                            department_name=doc.department.name if doc.department else None,
                            page_number=c.page_number,
                            chunk_index=c.chunk_index,
                            content=c.content,
                            section_heading=c.section_heading,
                            score=float(sim),
                            retrieval_method="semantic",
                            doc_id=doc.doc_id,
                            publication_date=doc.publication_date.isoformat() if doc.publication_date else None,
                            semantic_score=float(sim),
                        )
                    )
            scored.sort(key=lambda x: x.score, reverse=True)
            return scored[:limit]

        faiss_idx = get_faiss_index()
        if not faiss_idx or faiss_idx.total_vectors == 0:
            return []

        q_vec = self.embedder.embed_query(processed_query.normalized_query)
        results = faiss_idx.search(q_vec, top_k=limit)
        uuids = [r[0] for r in results if r[1] >= 0.14]
        if not uuids:
            return []

        score_map = {r[0]: r[1] for r in results}
        db_chunks = await crud.get_chunks_by_ids(session, uuids)
        out: List[RetrievedChunk] = []
        for c in db_chunks:
            if not c.document or c.document.status != "indexed":
                continue
            doc = c.document
            sem_s = score_map.get(c.chunk_id, 0.0)
            out.append(
                RetrievedChunk(
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    filename=doc.filename,
                    gr_number=doc.gr_number,
                    title=doc.title_mr or doc.title,
                    department_name=doc.department.name if doc.department else None,
                    page_number=c.page_number,
                    chunk_index=c.chunk_index,
                    content=c.content,
                    section_heading=c.section_heading,
                    score=sem_s,
                    retrieval_method="semantic",
                    doc_id=doc.doc_id,
                    publication_date=doc.publication_date.isoformat() if doc.publication_date else None,
                    semantic_score=sem_s,
                )
            )
        return out

    def _reciprocal_rank_fusion(
        self,
        semantic_scores: Dict[str, float],
        keyword_scores: Dict[str, float],
        k: int = 60,
        semantic_weight: float = 0.6,
        bm25_weight: float = 0.4,
    ) -> Dict[str, float]:
        """RRF combining ranked outputs from multiple search strategies."""
        rrf_scores: Dict[str, float] = {}

        sorted_semantic = sorted(
            semantic_scores.keys(), key=lambda x: semantic_scores[x], reverse=True
        )
        for rank, uid in enumerate(sorted_semantic):
            rrf_scores[uid] = rrf_scores.get(uid, 0.0) + semantic_weight * (1.0 / (k + rank + 1))

        sorted_keyword = sorted(
            keyword_scores.keys(), key=lambda x: keyword_scores[x], reverse=True
        )
        for rank, uid in enumerate(sorted_keyword):
            rrf_scores[uid] = rrf_scores.get(uid, 0.0) + bm25_weight * (1.0 / (k + rank + 1))

        return rrf_scores

    async def _expand_neighbors(
        self, top_chunks: List[RetrievedChunk], session: AsyncSession, user_id: Optional[int] = None
    ) -> List[RetrievedChunk]:
        """Add adjacent ±1 chunks for top retrieved passages to preserve context."""
        existing_indices: Dict[int, Set[int]] = {}
        for c in top_chunks:
            existing_indices.setdefault(c.document_id, set()).add(c.chunk_index)

        expanded = list(top_chunks)
        for primary in top_chunks[:3]:
            for offset in [-1, 1]:
                target_idx = primary.chunk_index + offset
                if target_idx < 0 or target_idx in existing_indices.get(primary.document_id, set()):
                    continue

                stmt = (
                    select(DocumentChunk)
                    .options(selectinload(DocumentChunk.document).selectinload(Document.department))
                    .where(
                        DocumentChunk.document_id == primary.document_id,
                        DocumentChunk.chunk_index == target_idx,
                    )
                )
                res = await session.execute(stmt)
                neighbor = res.scalar_one_or_none()
                if neighbor and neighbor.document and neighbor.document.status == "indexed" and (
                    user_id is None or neighbor.document.user_id == user_id
                ):
                    doc = neighbor.document
                    expanded.append(
                        RetrievedChunk(
                            chunk_id=neighbor.chunk_id,
                            document_id=neighbor.document_id,
                            filename=doc.filename,
                            gr_number=doc.gr_number,
                            title=doc.title_mr or doc.title,
                            department_name=doc.department.name if doc.department else None,
                            page_number=neighbor.page_number,
                            chunk_index=neighbor.chunk_index,
                            content=neighbor.content,
                            section_heading=neighbor.section_heading,
                            score=primary.score * 0.88,
                            retrieval_method="neighbor",
                            doc_id=doc.doc_id,
                            publication_date=doc.publication_date.isoformat() if doc.publication_date else None,
                            semantic_score=primary.semantic_score * 0.88,
                        )
                    )
                    existing_indices[primary.document_id].add(target_idx)

        return expanded
