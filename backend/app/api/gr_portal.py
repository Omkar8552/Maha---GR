"""
GR Sarthi – Official Maharashtra GR Portal Admin Endpoints.
Supports live listing, single import, and multi-GR batch import with SSE progress streaming.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.database.engine import get_session
from app.database.models import User
from app.ingestion.maharashtra_gr_downloader import (
    MaharashtraGRDownloader,
    PortalGRItem,
)

logger = logging.getLogger("gr_sarthi.api.gr_portal")
router = APIRouter(prefix="/api/admin/gr-portal", tags=["Maharashtra GR Portal"])

downloader = MaharashtraGRDownloader()


class ImportGRRequest(BaseModel):
    gr_code: str
    title: str
    department: str
    pdf_url: str
    gr_date: Optional[str] = None
    file_size_kb: Optional[str] = None
    language: Optional[str] = "mr"


class BatchImportRequest(BaseModel):
    items: List[ImportGRRequest] = Field(..., min_length=1, max_length=25)


@router.get("/latest")
async def get_latest_portal_grs(
    department: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = Query(20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """
    Fetch live listings of Government Resolutions from the official Maharashtra portal.
    Checks whether each GR is already genuinely indexed in the user's local database.
    """
    try:
        gr_items = await downloader.fetch_latest_grs(session=session, limit=limit, user_id=current_user.id)

        filtered = gr_items
        if department and department.strip():
            d_low = department.strip().lower()
            filtered = [item for item in filtered if d_low in item.department.lower()]
        if keyword and keyword.strip():
            k_low = keyword.strip().lower()
            filtered = [
                item
                for item in filtered
                if k_low in item.title.lower() or k_low in item.gr_code.lower() or k_low in item.department.lower()
            ]

        return {
            "status": "success",
            "source": downloader.last_fetch_source,
            "portal_error": downloader.last_fetch_error,
            "total": len(filtered),
            "items": [
                {
                    "sr_no": item.sr_no,
                    "department": item.department,
                    "title": item.title,
                    "gr_code": item.gr_code,
                    "gr_date": item.gr_date,
                    "file_size_kb": item.file_size_kb,
                    "pdf_url": item.pdf_url,
                    "language": item.language,
                    "is_indexed": item.is_indexed,
                    "doc_id": item.doc_id,
                    "existing_status": item.existing_status,
                }
                for item in filtered
            ],
        }
    except Exception as e:
        logger.error(f"Error fetching portal GRs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import")
async def import_portal_gr(
    req: ImportGRRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """
    Download a selected Government Resolution from the official portal and index it for current user.
    Prevents duplicates by GR Code, Source URL, and SHA-256 hash.
    """
    try:
        gr_item = PortalGRItem(
            sr_no=1,
            department=req.department,
            title=req.title,
            gr_code=req.gr_code,
            gr_date=req.gr_date or "",
            file_size_kb=req.file_size_kb or "",
            pdf_url=req.pdf_url,
            language=req.language or "mr",
        )

        result = await downloader.download_and_import(gr_item, session, user_id=current_user.id)
        return result
    except Exception as e:
        logger.error(f"Error importing GR {req.gr_code}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to import GR {req.gr_code}: {str(e)}")


@router.post("/import-batch")
async def import_portal_gr_batch(
    req: BatchImportRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """
    Import multiple selected GRs sequentially with polite portal pacing and SSE progress events.
    """
    user_id = current_user.id

    async def event_stream():
        total = len(req.items)
        succeeded = 0
        skipped = 0
        failed = 0
        results: List[Dict] = []

        yield f"data: {json.dumps({'type': 'batch_start', 'total': total}, ensure_ascii=False)}\n\n"

        for idx, item in enumerate(req.items, 1):
            gr_item = PortalGRItem(
                sr_no=idx,
                department=item.department,
                title=item.title,
                gr_code=item.gr_code,
                gr_date=item.gr_date or "",
                file_size_kb=item.file_size_kb or "",
                pdf_url=item.pdf_url,
                language=item.language or "mr",
            )
            yield f"data: {json.dumps({'type': 'item_start', 'index': idx, 'total': total, 'gr_code': item.gr_code, 'title': item.title}, ensure_ascii=False)}\n\n"

            stage_queue: asyncio.Queue = asyncio.Queue()

            async def progress_cb(stage: str, msg: str):
                await stage_queue.put({"type": "item_stage", "gr_code": item.gr_code, "stage": stage, "message": msg})

            task = asyncio.create_task(
                downloader.download_and_import(gr_item, session, progress_cb=progress_cb, user_id=user_id)
            )
            while not task.done() or not stage_queue.empty():
                try:
                    ev = await asyncio.wait_for(stage_queue.get(), timeout=0.15)
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    continue

            res = await task
            status = res.get("status")
            if status == "success":
                succeeded += 1
            elif status == "already_indexed":
                skipped += 1
            else:
                failed += 1

            results.append(res)
            yield f"data: {json.dumps({'type': 'item_done', 'index': idx, 'total': total, 'gr_code': item.gr_code, 'result': res, 'succeeded': succeeded, 'skipped': skipped, 'failed': failed}, ensure_ascii=False)}\n\n"

            # Respect the official portal: brief polite pause between downloads
            if idx < total:
                await asyncio.sleep(0.5)

        yield f"data: {json.dumps({'type': 'batch_complete', 'total': total, 'succeeded': succeeded, 'skipped': skipped, 'failed': failed, 'results': results}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
