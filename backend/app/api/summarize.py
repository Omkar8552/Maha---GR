"""
GR Sarthi – GR Summarizer API Endpoint.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.summary_agent import SummaryAgent
from app.database.engine import get_session

logger = logging.getLogger("gr_sarthi.api.summarize")

router = APIRouter(prefix="/api/summarize", tags=["Summarize"])


class SummarizeRequest(BaseModel):
    doc_id: str
    language: Optional[str] = Field(default="mr", pattern="^(mr|hi|en)$")
    summary_type: Optional[str] = Field(default="detailed", pattern="^(short|detailed|section_wise)$")


@router.post("")
async def summarize_document(
    req: SummarizeRequest,
    session: AsyncSession = Depends(get_session),
):
    agent = SummaryAgent()
    result = await agent.summarize_document(
        doc_id=req.doc_id,
        session=session,
        language=req.language or "mr",
        summary_type=req.summary_type or "detailed",
    )
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result
