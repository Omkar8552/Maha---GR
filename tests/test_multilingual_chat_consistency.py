"""
GR Sarthi – Mandatory Acceptance Test Suite for:
1. All 9 combinations: {en, hi, mr} question language x {en, hi, mr} selected response language
2. Mid-conversation language switching & follow-ups
3. Conciseness, relevance & zero boilerplate/summary on specific factual questions
4. Multi-condition questions, unavailable facts, long multi-page GR retrieval
5. Gemini language drift correction guard
"""

from __future__ import annotations

import io
import json
import uuid
from unittest.mock import MagicMock, patch

import fitz
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.agents.summary_translator import validate_output_language
from app.core.dependencies import initialize_services
from app.database.engine import async_session_factory, init_db
from app.database.models import User, UserSession
from app.main import app
from app.rag.generator import AnswerGenerator, UNAVAILABLE_MESSAGES
from app.rag.query_processor import QueryProcessor
from app.rag.retriever import RetrievedChunk


def _build_pdf(pages: list[list[str]]) -> bytes:
    from pathlib import Path
    mangal = Path(r"C:\Windows\Fonts\mangal.ttf")
    doc = fitz.open()
    for p_lines in pages:
        page = doc.new_page()
        y = 60
        for line in p_lines:
            if mangal.exists():
                page.insert_text(
                    fitz.Point(40, y),
                    line,
                    fontsize=11,
                    fontname="mangal",
                    fontfile=str(mangal),
                )
            else:
                page.insert_text(fitz.Point(40, y), line, fontsize=11)
            y += 24
    raw = doc.tobytes()
    doc.close()
    return raw


@pytest.mark.asyncio
async def test_all_9_question_x_selected_language_combinations_concise_and_accurate():
    await init_db()
    await initialize_services()

    uid = uuid.uuid4().hex[:8]
    email = f"lang9_{uid}@example.com"
    phone = f"91{int(uid, 16) % 100000000:08d}"
    user_id = None
    doc_ids: list[str] = []
    conv_ids: list[str] = []

    # 5-page Marathi GR PDF testing single-fact accuracy, conditions, and multi-page retrieval
    pdf_bytes = _build_pdf([
        [
            "महाराष्ट्र शासन - कृषी विभाग",
            "शासन निर्णय क्र. AGRI-2026/CR-501/TEST",
            "दिनांक: २० नोव्हेंबर २०२६",
            "विषय: सौर कृषिपंप अनुदान योजना २०२६-२७.",
        ],
        [
            "पात्रता: किमान ०.२० हेक्टर ते कमाल ५.०० हेक्टर जमीनधारणा असलेले शेतकरी पात्र राहतील.",
            "आर्थिक मदत: लाभार्थी शेतकऱ्यांना कमाल रु. ७५,०००/- अनुदान डीबीटी प्रणालीद्वारे वितरीत केले जाईल.",
        ],
        [
            "अटी व नियम १: अर्जदारांनी ७/१२ उतारा व आधार कार्ड पोर्टलवर सादर करणे बंधनकारक आहे.",
            "अटी व नियम २: तीन वर्षे सौर संच कार्यान्वित ठेवणे अनिवार्य राहील.",
        ],
        [
            "अर्ज मुदत: पात्र शेतकऱ्यांनी ३१ डिसेंबर २०२६ पर्यंत महाडीबीटी पोर्टलवर ऑनलाइन अर्ज सादर करावा.",
            "अधिकाऱ्यांची जबाबदारी: तालुका कृषी अधिकारी अर्जांची छाननी करतील.",
        ],
        [
            "निष्कर्ष: महाराष्ट्र शासनाच्या वित्त विभागाच्या सहमतीने हा आदेश निर्गमित करण्यात आला आहे.",
        ],
    ])

    questions_by_lang = {
        "en": "How much financial subsidy is sanctioned for farmers?",
        "hi": "किसानों को इस योजना में कितनी अनुदान राशि स्वीकृत की गई है?",
        "mr": "या योजनेअंतर्गत शेतकऱ्यांना किती अनुदान मंजूर केले आहे?",
    }

    transport = ASGITransport(app=app)
    hdr: dict[str, str] = {}
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            up = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Language Matrix Citizen",
                    "email": email,
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert up.status_code == 201
            user_id = up.json()["user"]["id"]
            hdr = {"Authorization": f"Bearer {up.json()['access_token']}"}

            upload = await ac.post(
                "/api/documents/upload?wait=true",
                headers=hdr,
                files={"file": (f"solar_marathi_{uid}.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
            )
            assert upload.status_code == 200
            did = upload.json()["doc_id"]
            doc_ids.append(did)

            # Verify ALL 9 combinations: {en, hi, mr} question x {en, hi, mr} selected language
            for q_lang, question in questions_by_lang.items():
                for selected_lang in ("en", "hi", "mr"):
                    res = await ac.post(
                        "/api/chat",
                        headers=hdr,
                        json={
                            "query": question,
                            "language": selected_lang,
                            "document_ids": [did],
                            "search_scope": "selected",
                        },
                    )
                    assert res.status_code == 200
                    data = res.json()
                    conv_ids.append(data["conversation_id"])
                    assert data["language"] == selected_lang

                    answer = data["answer"]
                    ok, reason = validate_output_language(answer, selected_lang)
                    assert ok, f"Combo failed (q_lang={q_lang}, selected={selected_lang}): {reason}\nAnswer:\n{answer}"

                    # Fact & page reference checks + conciseness (not a full 11-section summary!)
                    assert "75,000" in answer or "७५,०००" in answer
                    assert "Page:" in answer
                    assert len(answer) < 700, f"Specific factual answer too verbose ({len(answer)} chars): {answer}"
                    assert "1. Document Overview" not in answer and "१. दस्तऐवज आढावा" not in answer
                    assert data.get("related_questions", []) == []

            # Verify Page 4 multi-chunk retrieval when asking specific deadline question
            p4_res = await ac.post(
                "/api/chat",
                headers=hdr,
                json={
                    "query": "What is the deadline to submit online applications?",
                    "language": "en",
                    "document_ids": [did],
                    "search_scope": "selected",
                },
            )
            assert p4_res.status_code == 200
            conv_ids.append(p4_res.json()["conversation_id"])
            p4_ans = p4_res.json()["answer"]
            ok, reason = validate_output_language(p4_ans, "en")
            assert ok, f"Deadline answer leaked non-English: {reason}\n{p4_ans}"
            assert "31" in p4_ans and "2026" in p4_ans
            assert "Page: 4" in p4_ans

            # Verify mid-conversation language switching (mr -> en -> hi) within ONE conversation_id
            t1 = await ac.post(
                "/api/chat",
                headers=hdr,
                json={
                    "query": "अर्ज करण्याची अंतिम मुदत आणि अटी काय आहेत?",
                    "language": "mr",
                    "document_ids": [did],
                    "search_scope": "selected",
                },
            )
            assert t1.status_code == 200
            shared_conv = t1.json()["conversation_id"]
            conv_ids.append(shared_conv)
            ok1, r1 = validate_output_language(t1.json()["answer"], "mr")
            assert ok1, r1

            # Turn 2: Same conversation, user switches UI language selector to English ("en")
            t2 = await ac.post(
                "/api/chat",
                headers=hdr,
                json={
                    "query": "What are the mandatory conditions for this scheme?",
                    "conversation_id": shared_conv,
                    "language": "en",
                    "document_ids": [did],
                    "search_scope": "selected",
                },
            )
            assert t2.status_code == 200
            assert t2.json()["language"] == "en"
            ok2, r2 = validate_output_language(t2.json()["answer"], "en")
            assert ok2, f"Turn 2 mid-chat switch to English failed: {r2}\n{t2.json()['answer']}"

            # Turn 3: Same conversation, user switches UI language selector to Hindi ("hi")
            t3 = await ac.post(
                "/api/chat",
                headers=hdr,
                json={
                    "query": "अधिकारियों की क्या जिम्मेदारी है?",
                    "conversation_id": shared_conv,
                    "language": "hi",
                    "document_ids": [did],
                    "search_scope": "selected",
                },
            )
            assert t3.status_code == 200
            assert t3.json()["language"] == "hi"
            ok3, r3 = validate_output_language(t3.json()["answer"], "hi")
            assert ok3, f"Turn 3 mid-chat switch to Hindi failed: {r3}\n{t3.json()['answer']}"

            # Verify SSE streaming endpoint respects selected language (Hindi on English question)
            sse_res = await ac.post(
                "/api/chat/stream",
                headers=hdr,
                json={
                    "query": "Which department issued this order?",
                    "language": "hi",
                    "document_ids": [did],
                    "search_scope": "selected",
                },
            )
            assert sse_res.status_code == 200
            sse_done = None
            for chunk in sse_res.text.split("\n\n"):
                if chunk.startswith("data:") and "[DONE]" not in chunk:
                    ev = json.loads(chunk.replace("data:", "", 1).strip())
                    if ev.get("type") == "metadata" and ev.get("conversation_id"):
                        conv_ids.append(ev["conversation_id"])
                    if ev.get("type") == "done":
                        sse_done = ev
            assert sse_done is not None
            ok_sse, r_sse = validate_output_language(sse_done["full_answer"], "hi")
            assert ok_sse, f"SSE stream failed language check: {r_sse}\n{sse_done['full_answer']}"

            # Verify unavailable answer matches selected language in all 3 languages
            for unavail_lang in ("en", "hi", "mr"):
                ures = await ac.post(
                    "/api/chat",
                    headers=hdr,
                    json={
                        "query": "What is the price of petrol in London cricket stadium?",
                        "language": unavail_lang,
                        "document_ids": [did],
                        "search_scope": "selected",
                    },
                )
                assert ures.status_code == 200
                conv_ids.append(ures.json()["conversation_id"])
                assert ures.json()["answer"] == UNAVAILABLE_MESSAGES[unavail_lang]
                assert ures.json()["citations"] == []

            for cid in list(dict.fromkeys(conv_ids)):
                await ac.delete(f"/api/conversations/{cid}", headers=hdr)
            conv_ids.clear()
            for doc_id in list(doc_ids):
                await ac.delete(f"/api/documents/{doc_id}", headers=hdr)
            doc_ids.clear()
    finally:
        if hdr and (conv_ids or doc_ids):
            async with AsyncClient(transport=transport, base_url="http://test") as ac_clean:
                for cid in list(dict.fromkeys(conv_ids)):
                    await ac_clean.delete(f"/api/conversations/{cid}", headers=hdr)
                for doc_id in list(doc_ids):
                    await ac_clean.delete(f"/api/documents/{doc_id}", headers=hdr)
        if user_id is not None:
            async with async_session_factory() as s:
                await s.execute(delete(UserSession).where(UserSession.user_id == user_id))
                await s.execute(delete(User).where(User.id == user_id))
                await s.commit()


@pytest.mark.asyncio
async def test_gemini_language_drift_is_automatically_corrected():
    """
    If Gemini mistakenly replies in Marathi (due to Marathi GR context or history)
    when the user selected English ('en'), AnswerGenerator must detect and rewrite it into English.
    """
    qp = QueryProcessor()
    proc = qp.process("What is the subsidy amount?")
    chunks = [
        RetrievedChunk(
            chunk_id="drift-1",
            document_id=1,
            filename="Scheme-2026.pdf",
            gr_number="AGRI-2026/CR-10",
            title="Subsidy Scheme",
            department_name="Agriculture",
            page_number=2,
            chunk_index=0,
            content="पात्र शेतकऱ्यांना कमाल रु. ७५,०००/- अनुदान डीबीटी प्रणालीद्वारे वितरीत केले जाईल.",
            section_heading="अनुदान",
            score=0.95,
            semantic_score=0.85,
            retrieval_method="hybrid",
        )
    ]

    mock_model = MagicMock()
    first_bad_resp = MagicMock()
    first_bad_resp.text = "पात्र शेतकऱ्यांना रु. ७५,०००/- अनुदान डीबीटी प्रणालीद्वारे दिले जाईल. [Doc: Scheme-2026.pdf, Page: २]"
    rewrite_good_resp = MagicMock()
    rewrite_good_resp.text = "Eligible farmers receive a subsidy up to Rs. 75,000/- via DBT. [Doc: Scheme-2026.pdf, Page: 2]"
    mock_model.generate_content.side_effect = [TypeError("no stream"), first_bad_resp, rewrite_good_resp]

    gen = AnswerGenerator()
    with patch("app.rag.generator.get_gemini_model", return_value=mock_model):
        out_parts = []
        async for tok in gen.generate_stream(
            proc,
            chunks,
            preferred_language="en",
            chat_history=[{"role": "assistant", "content": "मागील उत्तर मराठीत होते."}],
        ):
            out_parts.append(tok)

    final_ans = "".join(out_parts)
    ok, reason = validate_output_language(final_ans, "en")
    assert ok, f"Drift correction failed: {reason}\n{final_ans}"
    assert "75,000" in final_ans
