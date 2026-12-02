"""
GR Sarthi – Document Search Agent.

Finds and filters Government Resolutions by GR Number, Department, Date, or Title.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import crud
from app.database.models import Document
from app.rag.query_processor import QueryProcessor

logger = logging.getLogger("gr_sarthi.search_agent")


class SearchAgent:
    """Locates government resolution documents in the repository."""

    def __init__(self):
        self.query_processor = QueryProcessor()

    async def search(
        self,
        query: str,
        session: AsyncSession,
        department_id: Optional[int] = None,
        limit: int = 10,
    ) -> Dict:
        processed = self.query_processor.process(query)

        search_term = processed.extracted_gr_number or processed.normalized_query
        docs, total = await crud.list_documents(
            session=session,
            department_id=department_id,
            status="indexed",
            search=search_term,
            limit=limit,
        )

        doc_items = [
            {
                "doc_id": d.doc_id,
                "gr_number": d.gr_number,
                "title": d.title,
                "title_mr": d.title_mr,
                "department": d.department.name if d.department else "General",
                "department_mr": d.department.name_mr if d.department else "सामान्य प्रशासन",
                "publication_date": d.publication_date.isoformat() if d.publication_date else None,
                "filename": d.filename,
                "total_pages": d.total_pages,
            }
            for d in docs
        ]

        # Generate helpful assistant message
        lang = processed.detected_language
        if docs:
            if lang == "mr":
                msg = f"तुमच्या शोधानुसार **{total}** शासन निर्णय सापडले आहेत:"
            elif lang == "hi":
                msg = f"आपकी खोज के अनुसार **{total}** सरकारी आदेश मिले हैं:"
            else:
                msg = f"Found **{total}** Government Resolutions matching your search:"
        else:
            if lang == "mr":
                msg = "या शोधाशी संबंधित कोणताही शासन निर्णय सापडला नाही. कृपया GR क्रमांक किंवा विभाग तपासा."
            elif lang == "hi":
                msg = "इस खोज से संबंधित कोई सरकारी आदेश नहीं मिला। कृपया आदेश संख्या या विभाग जांचें।"
            else:
                msg = "No Government Resolutions found matching your query. Try searching by GR number or department."

        return {
            "message": msg,
            "documents": doc_items,
            "total": total,
            "detected_language": lang,
        }
