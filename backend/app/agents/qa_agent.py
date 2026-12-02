"""
GR Sarthi – Question Answering Agent.

Executes evidence-grounded QA with inline citations and related follow-up suggestions.
"""

from __future__ import annotations

import logging
from typing import AsyncGenerator, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.generator import GeneratedAnswer
from app.rag.pipeline import RAGPipeline

logger = logging.getLogger("gr_sarthi.qa_agent")


class QAAgent:
    """Answers factual questions based on Maharashtra Government Resolutions."""

    def __init__(self, pipeline: Optional[RAGPipeline] = None):
        self.pipeline = pipeline or RAGPipeline()

    async def answer(
        self,
        query: str,
        session: AsyncSession,
        preferred_language: Optional[str] = None,
    ) -> GeneratedAnswer:
        return await self.pipeline.execute_query(
            query=query,
            session=session,
            preferred_language=preferred_language,
        )

    async def answer_stream(
        self,
        query: str,
        session: AsyncSession,
        preferred_language: Optional[str] = None,
    ) -> AsyncGenerator[Dict, None]:
        async for event in self.pipeline.execute_query_stream(
            query=query,
            session=session,
            preferred_language=preferred_language,
        ):
            yield event
