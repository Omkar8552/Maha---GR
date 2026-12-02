"""
GR Sarthi – Multi-Document Comparison API Endpoint.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.comparison_agent import ComparisonAgent
from app.database.engine import get_session

logger = logging.getLogger("gr_sarthi.api.compare")

router = APIRouter(prefix="/api/compare", tags=["Compare"])


class CompareRequest(BaseModel):
    doc_ids: List[str] = Field(..., min_length=2, max_length=5)
    language: Optional[str] = Field(default="mr", pattern="^(mr|hi|en)$")


@router.post("")
async def compare_documents(
    req: CompareRequest,
    session: AsyncSession = Depends(get_session),
):
    agent = ComparisonAgent()
    result = await agent.compare_documents(
        doc_ids=req.doc_ids,
        session=session,
        language=req.language or "mr",
    )
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result
