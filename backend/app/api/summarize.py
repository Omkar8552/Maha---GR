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
from app.core.auth import get_current_user
from app.database import crud
from app.database.engine import get_session
from app.database.models import User

logger = logging.getLogger("gr_sarthi.api.summarize")

router = APIRouter(prefix="/api/summarize", tags=["Summarize"])


class SummarizeRequest(BaseModel):
    doc_id: str
    language: Optional[str] = Field(default="mr", pattern="^(mr|hi|en)$")
    summary_type: Optional[str] = Field(default="detailed", pattern="^(short|detailed|section_wise)$")


class SaveSummaryRequest(BaseModel):
    doc_id: str
    title: str = Field(..., min_length=1, max_length=500)
    language: str = Field(default="mr", pattern="^(mr|hi|en)$")
    summary_type: str = Field(default="detailed", pattern="^(short|detailed|section_wise)$")
    summary_markdown: str = Field(..., min_length=1)


@router.post("")
async def summarize_document(
    req: SummarizeRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    agent = SummaryAgent()
    result = await agent.summarize_document(
        doc_id=req.doc_id,
        session=session,
        language=req.language or "mr",
        summary_type=req.summary_type or "detailed",
        user_id=current_user.id,
    )
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@router.get("/saved")
async def list_saved_summaries(
    doc_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    items = await crud.list_saved_summaries(session, user_id=current_user.id, doc_id=doc_id)
    return {"summaries": [item.to_dict() for item in items]}


@router.post("/saved")
async def save_summary(
    req: SaveSummaryRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    doc = await crud.get_document_by_id(session, req.doc_id, user_id=current_user.id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    saved = await crud.create_saved_summary(
        session,
        user_id=current_user.id,
        document=doc,
        language=req.language,
        summary_type=req.summary_type,
        summary_markdown=req.summary_markdown,
        title=req.title.strip(),
    )
    await session.commit()
    return saved.to_dict()


@router.delete("/saved/{summary_id}")
async def delete_saved_summary(
    summary_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    ok = await crud.delete_saved_summary(session, summary_id=summary_id, user_id=current_user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="Saved summary not found")
    await session.commit()
    return {"status": "deleted", "id": summary_id}
