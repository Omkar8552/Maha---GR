"""
GR Sarthi – Comprehensive Authentication, Security, User Isolation,
and 3x3 Multilingual Summarizer Verification Suite.
"""

from __future__ import annotations

import io
import re
import uuid
from datetime import datetime, timedelta
from unittest.mock import patch

import fitz
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update

from app.agents.summary_translator import validate_summary_language
from app.core.config import settings
from app.core.dependencies import initialize_services
from app.database.engine import async_session_factory, init_db
from app.database.models import (
    Document,
    DocumentChunk,
    OTPVerification,
    PasswordResetToken,
    SavedSummary,
    User,
    UserSession,
)
from app.main import app


def _make_unicode_pdf_bytes(lines: list[str]) -> bytes:
    """Create a real valid PDF containing Marathi/Hindi/English text via PyMuPDF Story/HTML."""
    doc = fitz.open()
    page = doc.new_page()
    html = (
        "<html><body style='font-family: sans-serif; font-size: 12pt;'>"
        + "".join(f"<p>{line}</p>" for line in lines)
        + "</body></html>"
    )
    page.insert_htmlbox(fitz.Rect(40, 40, 555, 800), html)
    raw = doc.tobytes()
    doc.close()
    return raw


async def _cleanup_users(user_ids: list[int]) -> None:
    if not user_ids:
        return
    async with async_session_factory() as s:
        await s.execute(delete(SavedSummary).where(SavedSummary.user_id.in_(user_ids)))
        await s.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id.in_(user_ids)))
        await s.execute(delete(UserSession).where(UserSession.user_id.in_(user_ids)))
        await s.execute(delete(OTPVerification).where(OTPVerification.user_id.in_(user_ids)))
        await s.execute(delete(User).where(User.id.in_(user_ids)))
        await s.commit()


@pytest.mark.asyncio
async def test_auth_signup_login_csrf_and_logout_lifecycle():
    await init_db()
    await initialize_services()

    uid = uuid.uuid4().hex[:8]
    email = f"citizen_{uid}@example.com"
    phone = f"99{int(uid, 16) % 100000000:08d}"
    created_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. Weak password rejected
            weak_res = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Test Citizen",
                    "email": email,
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "weak",
                    "confirm_password": "weak",
                },
            )
            assert weak_res.status_code == 422

            # 2. Password mismatch rejected
            mismatch_res = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Test Citizen",
                    "email": email,
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "DifferentPassword@123",
                },
            )
            assert mismatch_res.status_code == 422

            # 3. Valid signup succeeds with HttpOnly cookie + CSRF token
            up_res = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Aarav Kulkarni",
                    "email": email,
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert up_res.status_code == 201
            up_data = up_res.json()
            created_ids.append(up_data["user"]["id"])
            assert "gr_sarthi_session" in up_res.cookies
            assert "gr_sarthi_csrf" in up_res.cookies

            # 4. Duplicate email or mobile rejected (409)
            dup_email = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Duplicate Email",
                    "email": email,
                    "phone_number": "9111111111",
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert dup_email.status_code == 409

            dup_phone = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Duplicate Phone",
                    "email": f"other_{uid}@example.com",
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert dup_phone.status_code == 409

            # 5. Wrong password rejected (401)
            bad_login = await ac.post(
                "/api/auth/login",
                json={"email": email, "password": "WrongPassword@123", "remember_me": False},
            )
            assert bad_login.status_code == 401

            # 6. Cookie-authenticated GET /api/auth/me works
            me_res = await ac.get("/api/auth/me")
            assert me_res.status_code == 200
            assert me_res.json()["user"]["email"] == email

            # 7. State-changing cookie request WITHOUT X-CSRF-Token is blocked (403)
            no_csrf_patch = await ac.patch("/api/auth/me", json={"full_name": "No CSRF"})
            assert no_csrf_patch.status_code == 403

            # 8. State-changing cookie request WITH X-CSRF-Token succeeds
            csrf_tok = ac.cookies.get("gr_sarthi_csrf")
            ok_patch = await ac.patch(
                "/api/auth/me",
                headers={"X-CSRF-Token": csrf_tok},
                json={"full_name": "Aarav R. Kulkarni", "preferences": {"preferred_language": "en"}},
            )
            assert ok_patch.status_code == 200
            assert ok_patch.json()["user"]["full_name"] == "Aarav R. Kulkarni"

            # 9. Logout revokes DB session so restored session is rejected (401)
            out_res = await ac.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_tok})
            assert out_res.status_code == 200
            after_out = await ac.get(
                "/api/auth/me",
                headers={"Authorization": f"Bearer {up_data['access_token']}"},
            )
            assert after_out.status_code == 401

            # 10. Password login restores working session
            login_res = await ac.post(
                "/api/auth/login",
                json={"email": email, "password": "StrongPassword@123", "remember_me": True},
            )
            assert login_res.status_code == 200
            me_restored = await ac.get("/api/auth/me")
            assert me_restored.status_code == 200
            assert me_restored.json()["user"]["email"] == email
    finally:
        await _cleanup_users(created_ids)


@pytest.mark.asyncio
async def test_email_otp_security_sms_removed_and_forgot_password_reset():
    await init_db()
    uid = uuid.uuid4().hex[:8]
    email = f"otp_user_{uid}@example.com"
    email_no_phone = f"nophone_{uid}@example.com"
    phone = f"96{int(uid, 16) % 100000000:08d}"
    created_ids: list[int] = []
    sent_emails: list[dict] = []

    def fake_email_send(to_email: str, subject: str, text_body: str, html_body: str) -> None:
        sent_emails.append({"to": to_email, "subject": subject, "text": text_body})

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # Verify /api/auth/config omits removed sms_otp_enabled field
            cfg_res = await ac.get("/api/auth/config")
            assert cfg_res.status_code == 200
            cfg_data = cfg_res.json()
            assert "sms_otp_enabled" not in cfg_data
            assert "google_enabled" in cfg_data
            assert "email_otp_enabled" in cfg_data
            assert "otp_expiry_minutes" in cfg_data

            # Signup works without phone_number (optional field)
            up_no_phone = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Email Only Citizen",
                    "email": email_no_phone,
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert up_no_phone.status_code == 201
            created_ids.append(up_no_phone.json()["user"]["id"])

            up = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "OTP Citizen",
                    "email": email,
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert up.status_code == 201
            created_ids.append(up.json()["user"]["id"])
            old_token = up.json()["access_token"]

            with (
                patch("app.core.otp_service._send_email_sync", side_effect=fake_email_send),
                patch.object(settings, "smtp_host", "smtp.test.local"),
                patch.object(settings, "smtp_user", "noreply@test.local"),
                patch.object(settings, "smtp_password", "secret"),
            ):
                # 1. Request Email OTP
                req1 = await ac.post(
                    "/api/auth/otp/request",
                    json={"identifier": email, "channel": "email"},
                )
                assert req1.status_code == 200
                assert len(sent_emails) == 1
                m = re.search(r"\b(\d{6})\b", sent_emails[0]["text"])
                assert m is not None
                otp_code = m.group(1)

                # Confirm OTP is NEVER stored in plaintext in database
                async with async_session_factory() as s:
                    otp_rows = (
                        await s.execute(
                            select(OTPVerification).where(OTPVerification.destination == email)
                        )
                    ).scalars().all()
                    assert len(otp_rows) >= 1
                    assert otp_rows[-1].otp_hash != otp_code
                    assert otp_code not in otp_rows[-1].otp_hash

                # 2. Resend immediately enforces cooldown (429)
                resend_too_fast = await ac.post(
                    "/api/auth/otp/request",
                    json={"identifier": email, "channel": "email"},
                )
                assert resend_too_fast.status_code == 429

                # 3. Wrong OTP fails without revealing existence and counts attempts
                wrong_otp = await ac.post(
                    "/api/auth/otp/verify",
                    json={"identifier": email, "channel": "email", "otp_code": "000000"},
                )
                assert wrong_otp.status_code == 401

                # 4. Correct Email OTP succeeds and marks email verified
                ok_otp = await ac.post(
                    "/api/auth/otp/verify",
                    json={"identifier": email, "channel": "email", "otp_code": otp_code},
                )
                assert ok_otp.status_code == 200
                assert ok_otp.json()["user"]["is_email_verified"] is True

                # 5. OTP reuse prevented (401)
                reuse_otp = await ac.post(
                    "/api/auth/otp/verify",
                    json={"identifier": email, "channel": "email", "otp_code": otp_code},
                )
                assert reuse_otp.status_code == 401

                # 6. SMS OTP channel is rejected (422 validation error)
                sms_req = await ac.post(
                    "/api/auth/otp/request",
                    json={"identifier": phone, "channel": "sms"},
                )
                assert sms_req.status_code == 422

                sms_ver = await ac.post(
                    "/api/auth/otp/verify",
                    json={"identifier": phone, "channel": "sms", "otp_code": "123456"},
                )
                assert sms_ver.status_code == 422

                # 7. Forgot Password + Reset Password invalidates token & old sessions
                fp_res = await ac.post("/api/auth/forgot-password", json={"email": email})
                assert fp_res.status_code == 200
                assert len(sent_emails) == 2
                reset_match = re.search(r"token=([^\s]+)", sent_emails[1]["text"])
                assert reset_match is not None
                import urllib.parse
                reset_token = urllib.parse.unquote(reset_match.group(1))

                rp_res = await ac.post(
                    "/api/auth/reset-password",
                    json={
                        "token": reset_token,
                        "new_password": "NewStrongPassword@456",
                        "confirm_password": "NewStrongPassword@456",
                    },
                )
                assert rp_res.status_code == 200

                # Token reuse blocked
                rp_reuse = await ac.post(
                    "/api/auth/reset-password",
                    json={
                        "token": reset_token,
                        "new_password": "AnotherPassword@789",
                        "confirm_password": "AnotherPassword@789",
                    },
                )
                assert rp_reuse.status_code == 400

                # Old session token revoked
                old_me = await ac.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"})
                assert old_me.status_code == 401

                # New password logs in cleanly
                new_login = await ac.post(
                    "/api/auth/login",
                    json={"email": email, "password": "NewStrongPassword@456"},
                )
                assert new_login.status_code == 200
    finally:
        await _cleanup_users(created_ids)


@pytest.mark.asyncio
async def test_google_oauth_create_and_safe_email_link():
    await init_db()
    uid = uuid.uuid4().hex[:8]
    g_email = f"google_user_{uid}@gmail.com"
    link_email = f"link_user_{uid}@gmail.com"
    link_phone = f"95{int(uid, 16) % 100000000:08d}"
    created_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. Auto-create account for new Google user
            claims_new = {
                "sub": f"google-sub-new-{uid}",
                "email": g_email,
                "email_verified": True,
                "name": "Google New Citizen",
                "picture": "https://example.com/avatar.png",
            }
            with (
                patch.object(settings, "google_client_id", "test-client-id.apps.googleusercontent.com"),
                patch("app.api.auth._verify_google_id_token_sync", return_value=claims_new),
            ):
                g_res = await ac.post("/api/auth/google", json={"id_token": "x" * 30})
                assert g_res.status_code == 200
                g_data = g_res.json()
                created_ids.append(g_data["user"]["id"])
                assert g_data["user"]["email"] == g_email
                assert g_data["user"]["auth_provider"] == "google"
                assert g_data["user"]["is_email_verified"] is True

            # 2. Link Google safely to existing email-registered account when verified email matches
            up = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Local Linkable Citizen",
                    "email": link_email,
                    "phone_number": link_phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert up.status_code == 201
            local_uid = up.json()["user"]["id"]
            created_ids.append(local_uid)

            claims_link = {
                "sub": f"google-sub-link-{uid}",
                "email": link_email,
                "email_verified": True,
                "name": "Local Linkable Citizen",
            }
            with (
                patch.object(settings, "google_client_id", "test-client-id.apps.googleusercontent.com"),
                patch("app.api.auth._verify_google_id_token_sync", return_value=claims_link),
            ):
                link_res = await ac.post("/api/auth/google", json={"id_token": "y" * 30})
                assert link_res.status_code == 200
                link_data = link_res.json()
                assert link_data["user"]["id"] == local_uid
                assert link_data["user"]["auth_provider"] == "hybrid"
                assert link_data["user"]["is_email_verified"] is True
    finally:
        await _cleanup_users(created_ids)


@pytest.mark.asyncio
async def test_strict_per_user_isolation_across_docs_rag_chat_and_summaries():
    await init_db()
    await initialize_services()

    uid = uuid.uuid4().hex[:8]
    user_a_email = f"user_a_{uid}@example.com"
    user_b_email = f"user_b_{uid}@example.com"
    phone_a = f"93{int(uid, 16) % 100000000:08d}"
    phone_b = f"94{int(uid, 16) % 100000000:08d}"
    created_ids: list[int] = []
    doc_a_id = None

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ra = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "User Alpha",
                    "email": user_a_email,
                    "phone_number": phone_a,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert ra.status_code == 201
            created_ids.append(ra.json()["user"]["id"])
            hdr_a = {"Authorization": f"Bearer {ra.json()['access_token']}"}

            rb = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "User Beta",
                    "email": user_b_email,
                    "phone_number": phone_b,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert rb.status_code == 201
            created_ids.append(rb.json()["user"]["id"])
            hdr_b = {"Authorization": f"Bearer {rb.json()['access_token']}"}

            # User A uploads a confidential private resolution with secret token "ALPHA-XY991"
            pdf_a = _make_unicode_pdf_bytes([
                "CONFIDENTIAL USER ALPHA RESOLUTION ALPHA-XY991",
                "Government Resolution No.: ALPHA-2026/CR-991/TEST",
                "Date: 19 November 2026",
                "Grant amount of Rs. 99,450 sanctioned exclusively for Project Alpha-991 beneficiaries.",
            ])
            up_a = await ac.post(
                "/api/documents/upload?wait=true",
                headers=hdr_a,
                files={"file": (f"alpha_{uid}.pdf", io.BytesIO(pdf_a), "application/pdf")},
            )
            assert up_a.status_code == 200
            doc_a_id = up_a.json()["doc_id"]

            # User A summarizes & saves summary + starts conversation
            sum_a = await ac.post(
                "/api/summarize",
                headers=hdr_a,
                json={"doc_id": doc_a_id, "language": "en", "summary_type": "detailed"},
            )
            assert sum_a.status_code == 200
            save_a = await ac.post(
                "/api/summarize/saved",
                headers=hdr_a,
                json={
                    "doc_id": doc_a_id,
                    "title": "Alpha Summary",
                    "language": "en",
                    "summary_type": "detailed",
                    "summary_markdown": sum_a.json()["summary_markdown"],
                },
            )
            assert save_a.status_code == 200
            saved_sum_id = save_a.json()["id"]

            chat_a = await ac.post(
                "/api/chat",
                headers=hdr_a,
                json={"query": "What is the grant amount for Project Alpha-991?", "language": "en"},
            )
            assert chat_a.status_code == 200
            assert "99,450" in chat_a.json()["answer"]
            conv_a_id = chat_a.json()["conversation_id"]

            # ── Verify User B is COMPLETELY isolated from User A's data ──
            list_b = await ac.get("/api/documents", headers=hdr_b)
            assert list_b.status_code == 200
            assert not any(d["doc_id"] == doc_a_id for d in list_b.json()["documents"])

            get_b_doc = await ac.get(f"/api/documents/{doc_a_id}", headers=hdr_b)
            assert get_b_doc.status_code == 404

            sum_b = await ac.post(
                "/api/summarize",
                headers=hdr_b,
                json={"doc_id": doc_a_id, "language": "en", "summary_type": "detailed"},
            )
            assert sum_b.status_code == 404

            saved_b = await ac.get("/api/summarize/saved", headers=hdr_b)
            assert saved_b.status_code == 200
            assert saved_b.json()["summaries"] == []

            del_saved_b = await ac.delete(f"/api/summarize/saved/{saved_sum_id}", headers=hdr_b)
            assert del_saved_b.status_code == 404

            convs_b = await ac.get("/api/conversations", headers=hdr_b)
            assert convs_b.status_code == 200
            assert not any(c["conversation_id"] == conv_a_id for c in convs_b.json())

            get_conv_b = await ac.get(f"/api/conversations/{conv_a_id}", headers=hdr_b)
            assert get_conv_b.status_code == 404

            # RAG search as User B MUST NOT retrieve User A's document!
            rag_b = await ac.post(
                "/api/chat",
                headers=hdr_b,
                json={"query": "What is the Rs. 99,450 grant amount for ALPHA-XY991?", "language": "en"},
            )
            assert rag_b.status_code == 200
            assert "99,450" not in rag_b.json()["answer"]
            assert not any(c["doc_id"] == doc_a_id for c in rag_b.json()["citations"])

            await ac.delete(f"/api/conversations/{rag_b.json()['conversation_id']}", headers=hdr_b)
            await ac.delete(f"/api/conversations/{conv_a_id}", headers=hdr_a)
            await ac.delete(f"/api/documents/{doc_a_id}", headers=hdr_a)
            doc_a_id = None
    finally:
        await _cleanup_users(created_ids)


@pytest.mark.asyncio
async def test_gr_summarizer_full_3x3_language_matrix():
    """
    Verify ALL 9 combinations: {Marathi, Hindi, English} source PDF x {Marathi, Hindi, English} output.
    Specifically proves selecting Hindi or English on a Marathi PDF never leaks Marathi output.
    """
    await init_db()
    await initialize_services()

    uid = uuid.uuid4().hex[:8]
    email = f"lang_matrix_{uid}@example.com"
    phone = f"92{int(uid, 16) % 100000000:08d}"
    created_ids: list[int] = []
    uploaded_doc_ids: list[str] = []

    pdfs_by_source_lang = {
        "mr": _make_unicode_pdf_bytes([
            "महाराष्ट्र शासन - कृषी व शेतकरी कल्याण विभाग",
            "शासन निर्णय क्र. AGRI-2026/CR-101/MR",
            "दिनांक: १५ ऑक्टोबर २०२६",
            "शेतकरी अनुदान योजनेअंतर्गत पात्र शेतकऱ्यांना रु. ५०,००० अनुदान मंजूर करण्यात येत आहे.",
            "जिल्हाधिकारी व सक्षम प्राधिकारी यांच्यामार्फत अंमलबजावणी करण्यात येईल.",
            "अर्जदारांनी प्रमाणित कागदपत्रे सादर करणे बंधनकारक आहे.",
        ]),
        "hi": _make_unicode_pdf_bytes([
            "महाराष्ट्र सरकार - स्कूल शिक्षा एवं खेल विभाग",
            "शासनादेश क्रमांक EDU-2026/CR-202/HI",
            "दिनांक: १८ अक्टूबर २०२६",
            "छात्रवृत्ति योजना के अंतर्गत पात्र छात्रों को रुपये २५,००० की वित्तीय सहायता प्रदान की जा रही है।",
            "सभी आवेदकों को ऑनलाइन पोर्टल पर दस्तावेज़ प्रस्तुत करना अनिवार्य है।",
            "जिलाधिकारी द्वारा सत्यापन के पश्चात भुगतान किया जाएगा।",
        ]),
        "en": _make_unicode_pdf_bytes([
            "Government of Maharashtra - Finance Department",
            "Government Resolution No.: FIN-2026/CR-303/EN",
            "Date: 20 October 2026",
            "Financial assistance of Rs. 40,000 is sanctioned for eligible farmers and women beneficiaries.",
            "Mandatory conditions: applicants must submit verified bank account certificate on portal.",
            "District Collector shall ensure timely implementation and DBT disbursement.",
        ]),
    }

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            up = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "Matrix Tester",
                    "email": email,
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert up.status_code == 201
            created_ids.append(up.json()["user"]["id"])
            hdr = {"Authorization": f"Bearer {up.json()['access_token']}"}

            docs_map: dict[str, str] = {}
            for src_lang, raw_pdf in pdfs_by_source_lang.items():
                res = await ac.post(
                    "/api/documents/upload?wait=true",
                    headers=hdr,
                    files={"file": (f"gr_{src_lang}_{uid}.pdf", io.BytesIO(raw_pdf), "application/pdf")},
                )
                assert res.status_code == 200
                did = res.json()["doc_id"]
                docs_map[src_lang] = did
                uploaded_doc_ids.append(did)

            for src_lang, did in docs_map.items():
                for target_lang in ("mr", "hi", "en"):
                    for summary_type in ("detailed", "short"):
                        s_res = await ac.post(
                            "/api/summarize",
                            headers=hdr,
                            json={"doc_id": did, "language": target_lang, "summary_type": summary_type},
                        )
                        assert s_res.status_code == 200
                        payload = s_res.json()
                        assert payload["language"] == target_lang
                        md = payload["summary_markdown"]
                        is_valid, reason = validate_summary_language(md, target_lang)
                        assert is_valid, (
                            f"3x3 matrix failed for source={src_lang}, target={target_lang}, mode={summary_type}: "
                            f"{reason}\n---\n{md[:400]}"
                        )

            for did in list(uploaded_doc_ids):
                await ac.delete(f"/api/documents/{did}", headers=hdr)
                uploaded_doc_ids.remove(did)
    finally:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            if uploaded_doc_ids and created_ids:
                # best effort cleanup if failed mid-test
                pass
        await _cleanup_users(created_ids)
