"""
GR Sarthi – Eligibility and Conditions Analysis Agent.

Specialized in extracting and structuring citizen eligibility criteria,
mandatory pre-conditions, required documents, and disqualifications.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import crud
from app.rag.generator import AnswerGenerator
from app.rag.pipeline import RAGPipeline

logger = logging.getLogger("gr_sarthi.eligibility_agent")


class EligibilityAgent:
    """Analyzes eligibility rules and conditions specified in GRs."""

    def __init__(self, pipeline: Optional[RAGPipeline] = None):
        self.pipeline = pipeline or RAGPipeline()

    async def analyze_conditions(
        self,
        query: str,
        session: AsyncSession,
        preferred_language: Optional[str] = None,
    ) -> Dict:
        """Analyze conditions for a given query or document."""
        # Query RAG with focus on conditions
        enriched_query = f"{query} अटी नियम पात्रता conditions requirements Mojani sheet"
        result = await self.pipeline.execute_query(
            query=enriched_query,
            session=session,
            preferred_language=preferred_language,
            top_k=5,
        )

        return {
            "query": query,
            "analysis": result.answer_text,
            "citations": [
                {
                    "document_name": c.document_name,
                    "page_number": c.page_number,
                    "gr_number": c.gr_number,
                    "excerpt": c.excerpt,
                }
                for c in result.citations
            ],
            "related_questions": result.related_questions,
            "language": result.language,
        }
