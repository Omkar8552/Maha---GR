"""
GR Sarthi – Multi-Document Comparison Agent.

Compares multiple Government Resolutions side-by-side:
- Compares decisions, conditions, dates, departments, and financial allocations
- Generates structured comparison tables with citations to each source document
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_gemini_model
from app.database import crud
from app.database.models import Document

logger = logging.getLogger("gr_sarthi.comparison_agent")


class ComparisonAgent:
    """Compares two or more government resolutions in a structured matrix."""

    async def compare_documents(
        self,
        doc_ids: List[str],
        session: AsyncSession,
        language: str = "mr",
        user_id: Optional[int] = None,
    ) -> Dict:
        if len(doc_ids) < 2:
            return {"error": "At least two document IDs are required for comparison."}

        docs: List[Document] = []
        for d_id in doc_ids:
            doc = await crud.get_document_by_id(session, d_id, user_id=user_id)
            if doc:
                docs.append(doc)

        if len(docs) < 2:
            return {"error": "Could not find at least two valid documents in database."}

        model = get_gemini_model()
        doc_summaries = []
        for d in docs:
            chunks = await crud.get_chunks_by_document(session, d.id)
            preview = "\n".join([c.content for c in chunks[:5]])
            doc_summaries.append(
                f"DOCUMENT: {d.filename} (GR: {d.gr_number}, Date: {d.publication_date})\n{preview}\n"
            )

        combined_input = "\n\n===\n\n".join(doc_summaries)

        lang_name = "Marathi" if language == "mr" else ("Hindi" if language == "hi" else "English")
        if model:
            prompt = f"""Compare the following Maharashtra Government Resolutions side-by-side in {lang_name}.
Highlight:
1. Executive Decisions
2. Target Department and Location
3. Legal/Statutory Provisions
4. Conditions & Citizen Obligations
5. Important Dates
6. Differences and Supersessions

Format the comparison as a clean Markdown table followed by key insights.

DOCUMENTS:
{combined_input}
"""
            try:
                res = model.generate_content(prompt)
                return {
                    "comparison_markdown": res.text,
                    "documents_compared": [
                        {"doc_id": d.doc_id, "title": d.title, "gr_number": d.gr_number}
                        for d in docs
                    ],
                    "language": language,
                }
            except Exception as e:
                logger.error(f"Gemini comparison failed: {e}")

        # Deterministic fallback comparison table (supports 2 to 5 documents dynamically)
        col_sep = "|" + "|".join(["---"] * (len(docs) + 1)) + "|"
        headers = " | ".join([f"{d.doc_id} ({d.gr_number or d.filename})" for d in docs])
        depts = " | ".join([d.department.name if d.department else "General" for d in docs])
        dates = " | ".join([d.publication_date.isoformat() if d.publication_date else "N/A" for d in docs])
        pages = " | ".join([str(d.total_pages) for d in docs])
        titles = " | ".join([(d.title_mr if language == "mr" and d.title_mr else d.title) or d.filename for d in docs])

        attr_label = "तुलना घटक (Attribute)" if language == "mr" else ("तुलना घटक (Attribute)" if language == "hi" else "Attribute")
        dept_label = "**विभाग (Department)**" if language in ("mr", "hi") else "**Department**"
        date_label = "**दिनांक (Date)**" if language in ("mr", "hi") else "**Date**"
        page_label = "**एकूण पृष्ठे (Total Pages)**" if language in ("mr", "hi") else "**Total Pages**"
        subj_label = "**विषय (Subject)**" if language in ("mr", "hi") else "**Subject**"

        table_md = (
            f"| {attr_label} | {headers} |\n"
            f"{col_sep}\n"
            f"| {dept_label} | {depts} |\n"
            f"| {date_label} | {dates} |\n"
            f"| {page_label} | {pages} |\n"
            f"| {subj_label} | {titles} |\n"
        )

        return {
            "comparison_markdown": table_md,
            "documents_compared": [
                {"doc_id": d.doc_id, "title": d.title, "gr_number": d.gr_number}
                for d in docs
            ],
            "language": language,
        }
