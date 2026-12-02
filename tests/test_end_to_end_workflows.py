"""
GR Sarthi – End-to-End Acceptance Test Suite (Tests A through G).

Tests real PDF upload, permanent DOC-XXXXX IDs, FAISS persistence,
semantic retrieval across newly uploaded PDFs, cross-conversation document reuse,
conversation history + document reference restoration, strict anti-hallucination,
and clean document deletion.
"""

import io
import fitz
import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.core.dependencies import initialize_services
from app.database.engine import init_db
from app.rag.generator import UNAVAILABLE_MESSAGES


def _create_real_pdf_bytes(title: str, body_lines: list[str]) -> bytes:
    """Create a real multi-page PDF in memory using PyMuPDF."""
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text(fitz.Point(50, 60), title, fontsize=14)
    y = 100
    for line in body_lines[:10]:
        p1.insert_text(fitz.Point(50, y), line, fontsize=11)
        y += 22

    if len(body_lines) > 10:
        p2 = doc.new_page()
        y = 60
        for line in body_lines[10:]:
            p2.insert_text(fitz.Point(50, y), line, fontsize=11)
            y += 22

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.mark.asyncio
async def test_full_end_to_end_document_library_and_rag_workflows():
    await init_db()
    await initialize_services()

    transport = ASGITransport(app=app)
    created_doc_id = None
    conv1_id = None
    conv2_id = None

    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # ── Test A & C: Upload a real PDF and verify permanent DOC-XXXXX ID & indexing ──
            pdf_bytes = _create_real_pdf_bytes(
                "MAHARASHTRA SOLAR IRRIGATION SUBSIDY RESOLUTION",
                [
                    "Department of Agriculture and Farmers Welfare, Mantralaya, Mumbai.",
                    "Government Resolution No.: AGRI-2026/CR-912/SOLAR-04",
                    "Date: 14 October 2026",
                    "Subject: Financial subsidy of Rs. 75,000 for solar agricultural water pumps under Kusum-B.",
                    "Eligibility Conditions:",
                    "1. Applicant must be a registered marginal farmer owning up to 2.5 hectares of arable land.",
                    "2. Land parcel must have an active 7/12 extract (Satbara Utara) without pending bank default.",
                    "3. Subsidy disbursement of Rs. 75,000 shall be credited directly via DBT within 30 days.",
                    "Signed by Deputy Secretary, Department of Agriculture.",
                ],
            )

            files = {"file": ("Solar-Pump-Subsidy-2026.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
            up_res = await ac.post("/api/documents/upload?wait=true", files=files)
            assert up_res.status_code == 200
            up_data = up_res.json()

            created_doc_id = up_data["doc_id"]
            assert created_doc_id.startswith("DOC-")
            assert up_data["status"] == "indexed"
            assert up_data["indexing_status"] == "indexed"
            assert up_data["total_chunks"] >= 1

            # Verify duplicate upload returns same permanent DOC-ID without duplicating
            dup_files = {"file": ("Solar-Pump-Subsidy-2026.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
            dup_res = await ac.post("/api/documents/upload?wait=true", files=dup_files)
            assert dup_res.status_code == 200
            assert dup_res.json()["duplicate"] is True
            assert dup_res.json()["doc_id"] == created_doc_id

            # Verify visible in Document Library listing
            list_res = await ac.get(f"/api/documents?search={created_doc_id}")
            assert list_res.status_code == 200
            assert any(d["doc_id"] == created_doc_id for d in list_res.json()["documents"])

            # ── Test B: Semantic & differently-worded question retrieval in Conversation 1 ──
            q1_res = await ac.post(
                "/api/chat",
                json={
                    "query": "How much financial grant is approved for farmers under the solar pump scheme?",
                    "language": "en",
                    "document_ids": [created_doc_id],
                    "search_scope": "selected",
                },
            )
            assert q1_res.status_code == 200
            q1_data = q1_res.json()
            conv1_id = q1_data["conversation_id"]
            assert "75,000" in q1_data["answer"]
            assert any(c["doc_id"] == created_doc_id for c in q1_data["citations"])
            assert any(ad["doc_id"] == created_doc_id for ad in q1_data["associated_documents"])

            # ── Test D: Cross-conversation reuse WITHOUT re-uploading or selecting filename ──
            q2_res = await ac.post(
                "/api/chat",
                json={
                    "query": "What is the maximum hectares land eligibility condition for solar pump subsidy?",
                    "language": "en",
                    "search_scope": "all",
                },
            )
            assert q2_res.status_code == 200
            q2_data = q2_res.json()
            conv2_id = q2_data["conversation_id"]
            assert conv2_id != conv1_id
            assert "2.5 hectares" in q2_data["answer"] or "75,000" in q2_data["answer"]
            assert any(c["doc_id"] == created_doc_id for c in q2_data["citations"])

            # ── Test E: Reopen Conversation 1 -> messages & document refs restored + follow-up ──
            reopen_res = await ac.get(f"/api/conversations/{conv1_id}")
            assert reopen_res.status_code == 200
            reopen_data = reopen_res.json()
            assert len(reopen_data["messages"]) >= 2
            assert any(ad["doc_id"] == created_doc_id for ad in reopen_data["associated_documents"])

            # Rename conversation
            ren_res = await ac.patch(f"/api/conversations/{conv1_id}", json={"title": "Solar Subsidy Discussion"})
            assert ren_res.status_code == 200
            assert ren_res.json()["title"] == "Solar Subsidy Discussion"

            # Follow-up question inside reopened conversation
            followup_res = await ac.post(
                "/api/chat",
                json={
                    "query": "When was this order dated?",
                    "conversation_id": conv1_id,
                    "language": "en",
                },
            )
            assert followup_res.status_code == 200
            assert "14 October 2026" in followup_res.json()["answer"]

            # ── Test F: Strict Zero-Hallucination on absent topic ──
            absent_res = await ac.post(
                "/api/chat",
                json={
                    "query": "What is the capital of France and height of the Eiffel Tower?",
                    "language": "en",
                },
            )
            assert absent_res.status_code == 200
            assert absent_res.json()["answer"] == UNAVAILABLE_MESSAGES["en"]
            assert absent_res.json()["citations"] == []

            # ── Test G: Delete document -> vectors purged, no longer retrieved, conv history preserved ──
            del_res = await ac.delete(f"/api/documents/{created_doc_id}")
            assert del_res.status_code == 200
            deleted_id = created_doc_id
            created_doc_id = None

            after_del_res = await ac.post(
                "/api/chat",
                json={
                    "query": "What is the Kusum-B solar agricultural pump Rs. 75,000 DBT subsidy rule?",
                    "language": "en",
                    "search_scope": "all",
                },
            )
            assert after_del_res.status_code == 200
            ans_after_del = after_del_res.json()["answer"]
            assert "75,000" not in ans_after_del
            await ac.delete(f"/api/conversations/{after_del_res.json()['conversation_id']}")

            # Verify Conversation 1 still loads cleanly and marks deleted document as unavailable
            reopen_after_del = await ac.get(f"/api/conversations/{conv1_id}")
            assert reopen_after_del.status_code == 200
            deleted_refs = [ad for ad in reopen_after_del.json()["associated_documents"] if ad["doc_id"] == deleted_id]
            assert len(deleted_refs) == 1
            assert deleted_refs[0]["is_deleted"] is True

    finally:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            if conv1_id:
                await ac.delete(f"/api/conversations/{conv1_id}")
            if conv2_id:
                await ac.delete(f"/api/conversations/{conv2_id}")
            if created_doc_id:
                await ac.delete(f"/api/documents/{created_doc_id}")
