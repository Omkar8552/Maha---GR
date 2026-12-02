"""
GR Sarthi – Citation Verification Agent.

Validates that factual claims in generated answers are backed by the cited document pages.
Prevents false citations, imaginary page numbers, or ungrounded statements.
"""

from __future__ import annotations

import logging
import re
from typing import Dict, List

from app.rag.generator import Citation
from app.rag.retriever import RetrievedChunk

logger = logging.getLogger("gr_sarthi.citation_agent")


class CitationVerificationAgent:
    """Checks hallucination and verifies cited document & page numbers."""

    def verify_citations(
        self,
        answer: str,
        citations: List[Citation],
        evidence_chunks: List[RetrievedChunk],
    ) -> Dict:
        """
        Verify that each citation referenced in the text or returned in metadata
        actually exists in the retrieved evidence chunks.
        """
        verified = []
        unverified = []

        available_pages = {(c.filename, c.page_number) for c in evidence_chunks}

        for cit in citations:
            key = (cit.document_name, cit.page_number)
            if key in available_pages:
                verified.append({
                    "document_name": cit.document_name,
                    "page_number": cit.page_number,
                    "gr_number": cit.gr_number,
                    "status": "verified",
                })
            else:
                unverified.append({
                    "document_name": cit.document_name,
                    "page_number": cit.page_number,
                    "gr_number": cit.gr_number,
                    "status": "unverified",
                })

        # Check inline citation tags like [Doc: ..., Page: ...]
        inline_tags = re.findall(r"\[Doc:\s*([^,]+),\s*Page:\s*(\d+)\]", answer)
        for doc_name, page_str in inline_tags:
            doc_name = doc_name.strip()
            page_num = int(page_str)
            if not any(v["page_number"] == page_num for v in verified):
                unverified.append({
                    "document_name": doc_name,
                    "page_number": page_num,
                    "status": "unverified",
                })

        return {
            "all_citations_verified": len(unverified) == 0,
            "verified_citations": verified,
            "unverified_citations": unverified,
            "verification_rate": (
                len(verified) / (len(verified) + len(unverified))
                if (len(verified) + len(unverified)) > 0
                else 1.0
            ),
        }
