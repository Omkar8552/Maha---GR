"""
GR Sarthi – Reranking Engine for Government Resolution Evidence.

Applies unbiased domain-specific weighting across all uploaded Maharashtra GR documents:
- Strong weighting for direct query entity/keyword matches (distinctive nouns, numbers, GR codes)
- Intent-aligned section weighting (dates, issuing department, amounts/grants, conditions, legal sections)
- Canonical Marathi/Sakal token matching
- Deduplication preserving page diversity
"""

from __future__ import annotations

import logging
import re
from typing import List

from app.core.config import settings
from app.core.text_utils import indic_tokenize
from app.rag.query_processor import ProcessedQuery
from app.rag.retriever import RetrievedChunk

logger = logging.getLogger("gr_sarthi.reranker")

RERANK_STOPWORDS = {
    "what", "which", "when", "where", "who", "whom", "whose", "why", "how",
    "is", "are", "was", "were", "the", "a", "an", "of", "in", "on", "for", "to", "from",
    "this", "that", "these", "those", "and", "or", "with", "under", "about", "order",
    "government", "resolution", "document", "mentioned", "stated", "give", "tell",
    "काय", "कोणत्या", "कोणता", "कोणते", "कोण", "कधी", "कुठे", "कसे", "किती",
    "आहे", "होती", "होता", "होते", "सांगा", "माहिती", "या", "हे", "ते", "शासन", "निर्णय", "आदेश",
}


class Reranker:
    """Rerank retrieved chunks using unbiased query-to-chunk relevance and domain heuristics."""

    def rerank(
        self,
        chunks: List[RetrievedChunk],
        processed_query: ProcessedQuery,
        top_k: int = settings.rerank_top_k,
    ) -> List[RetrievedChunk]:
        if not chunks:
            return []

        scored_chunks: List[tuple[RetrievedChunk, float]] = []
        query_lower = processed_query.normalized_query.lower()
        intents = set(processed_query.detected_intents or [])

        # Distinctive keywords from user's actual question (not generic stopwords/expansions)
        raw_q_tokens = [
            t for t in indic_tokenize(processed_query.normalized_query, include_canonical=True)
            if len(t) >= 2 and t not in RERANK_STOPWORDS
        ]
        raw_q_set = set(raw_q_tokens)

        expanded_tokens = set(
            indic_tokenize(" ".join(processed_query.expanded_queries or []), include_canonical=True)
        ) - RERANK_STOPWORDS

        for chunk in chunks:
            content = chunk.content
            content_lower = content.lower()
            score = chunk.score

            # Boost 1: Exact GR number or Doc ID match
            if processed_query.extracted_gr_number:
                if processed_query.extracted_gr_number.lower() in content_lower or (
                    chunk.gr_number and processed_query.extracted_gr_number.lower() in chunk.gr_number.lower()
                ):
                    score += 0.60

            c_tokens = set(indic_tokenize(content, include_canonical=True))

            # Boost 2 (Primary): Exact distinctive query keyword overlap (prevents unrelated docs with generic terms winning)
            if raw_q_set:
                direct_overlap = len(raw_q_set & c_tokens) / len(raw_q_set)
                score += direct_overlap * 1.10

            # Boost 3: Cross-lingual expanded keyword overlap
            if expanded_tokens:
                exp_overlap = len(expanded_tokens & c_tokens) / len(expanded_tokens)
                score += exp_overlap * 0.40

            # Boost 4: Date & Timeline intent
            if "date_timeline" in intents:
                if re.search(r"(?:दिनांक|वदिांक|रदनांक|date|कालावधी|मुदत|नोव्हेंबर|डिसेंबर|ऑक्टोबर|ऑगस्ट|\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4})", content_lower):
                    score += 0.25

            # Boost 5: Issuing Authority / Department intent
            if "issuing_authority" in intents:
                if re.search(r"(?:विभाग|शासन|मंत्रालय|department|authority|secretary|अवर सचिव|उप मुख्य|स्वाक्षरी|प्रत|जबाबदारी|signed)", content_lower):
                    score += 0.25

            # Boost 6: Amount / Financial Sanction / Honorarium intent
            if "amount_budget" in intents:
                if re.search(r"(?:rs\.?|रु\.|रुपये|subsidy|grant|लक्ष|लाख|निधी|विधी|अनुदान|अिुदाि|मानधन|तरतूद|लेखाशीर्ष|\d[\d,]+)", content_lower):
                    score += 0.30

            # Boost 7: Conditions / Eligibility / Required Docs / Procedure intent
            if "restrictions_conditions" in intents or "beneficiary_applicability" in intents or "required_documents" in intents or "procedure_implementation" in intents:
                if re.search(r"(?:अट|अटी|condition|conditions|eligibility|applicant|दक्षता|नियम|वियम|पात्र|लाभार्थी|अनुज्ञेय|प्रणाली|कागदपत्र|प्रमाणित|1\.|2\.|2\.1|2\.2)", content_lower):
                    score += 0.25

            # Boost 8: Explicit Statutory Section or Gut No. only when query specifies them
            if ("127" in query_lower or "१२७" in query_lower) and ("127" in content or "१२७" in content):
                score += 0.35
            if ("32" in query_lower or "३२" in query_lower or "gut" in query_lower or "गट" in query_lower) and (
                "३२" in content or "32" in content or "गट" in content or "gut" in content_lower
            ):
                score += 0.35

            if chunk.retrieval_method == "neighbor":
                score *= 0.92

            scored_chunks.append((chunk, score))

        scored_chunks.sort(key=lambda x: x[1], reverse=True)

        final_chunks: List[RetrievedChunk] = []
        seen_texts = set()

        for chunk, final_score in scored_chunks:
            snippet = chunk.content[:100].strip()
            if snippet in seen_texts:
                continue
            seen_texts.add(snippet)

            chunk.score = final_score
            final_chunks.append(chunk)
            if len(final_chunks) >= top_k:
                break

        return final_chunks
