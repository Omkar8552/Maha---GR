"""
GR Sarthi – Official Maharashtra GR Portal Admin Endpoints.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.engine import get_session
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


@router.get("/latest")
async def get_latest_portal_grs(
    department: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = Query(20, ge=1, le=50),
    session: AsyncSession = Depends(get_session),
):
    """
    Fetch live listings of Government Resolutions from the official Maharashtra portal.
    Checks whether each GR is already indexed in the local database.
    """
    try:
        gr_items = await downloader.fetch_latest_grs(session=session, limit=limit)

        # Apply in-memory keyword / department filters if provided
        filtered = gr_items
        if department and department.strip():
            filtered = [
                item for item in filtered if department.lower() in item.department.lower()
            ]
        if keyword and keyword.strip():
            k_lower = keyword.lower()
            filtered = [
                item
                for item in filtered
                if k_lower in item.title.lower() or k_lower in item.gr_code.lower()
            ]

        return {
            "status": "success",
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
                    "is_indexed": item.is_indexed,
                    "doc_id": item.doc_id,
                }
                for item in filtered
            ],
        }
    except Exception as e:
        logger.error(f"Error fetching portal GRs: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import")
async def import_portal_gr(
    req: ImportGRRequest, session: AsyncSession = Depends(get_session)
):
    """
    Download a selected Government Resolution from the official portal and index it.
    Prevents duplicates by GR Code and SHA-256 hash.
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
        )

        result = await downloader.download_and_import(gr_item, session)
        return result
    except Exception as e:
        logger.error(f"Error importing GR {req.gr_code}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to import GR: {str(e)}")
