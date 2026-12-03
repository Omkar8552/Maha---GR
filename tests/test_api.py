"""
GR Sarthi – API Integration Tests.
Tests health check, strict route protection (401 unauthenticated),
authenticated document stats/listing, and chat retrieval.
"""

import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import delete

from app.main import app
from app.database.engine import async_session_factory, init_db
from app.database.models import User, UserSession
from app.core.dependencies import initialize_services


@pytest.mark.asyncio
async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "components" in data


@pytest.mark.asyncio
async def test_private_routes_require_authentication():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        for method, path in [
            ("GET", "/api/documents/stats"),
            ("GET", "/api/documents"),
            ("GET", "/api/conversations"),
            ("GET", "/api/auth/me"),
            ("POST", "/api/chat"),
            ("POST", "/api/summarize"),
            ("POST", "/api/compare"),
        ]:
            res = await ac.request(method, path, json={})
            assert res.status_code == 401, f"Expected 401 on {method} {path}, got {res.status_code}"


@pytest.mark.asyncio
async def test_authenticated_document_stats_and_chat():
    await init_db()
    await initialize_services()

    unique = uuid.uuid4().hex[:8]
    email = f"api_test_{unique}@example.com"
    phone = f"98{int(unique, 16) % 100000000:08d}"
    user_id = None
    conv_id = None

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            signup_res = await ac.post(
                "/api/auth/signup",
                json={
                    "full_name": "API Test User",
                    "email": email,
                    "phone_number": phone,
                    "country_code": "+91",
                    "password": "StrongPassword@123",
                    "confirm_password": "StrongPassword@123",
                },
            )
            assert signup_res.status_code == 201
            signup_data = signup_res.json()
            user_id = signup_data["user"]["id"]
            headers = {"Authorization": f"Bearer {signup_data['access_token']}"}

            res = await ac.get("/api/documents/stats", headers=headers)
            assert res.status_code == 200
            stats = res.json()
            assert "total_documents" in stats
            assert "departments" in stats

            chat_res = await ac.post(
                "/api/chat",
                headers=headers,
                json={
                    "query": "मौजे गोलवाडी येथील जमीन कोणत्या कारणासाठी आरक्षित होती?",
                    "language": "mr",
                },
            )
            assert chat_res.status_code == 200
            data = chat_res.json()
            conv_id = data["conversation_id"]
            assert "answer" in data
            assert "conversation_id" in data
            assert len(data["answer"]) > 10
            assert "citations" in data

            await ac.delete(f"/api/conversations/{conv_id}", headers=headers)
            conv_id = None
    finally:
        if user_id is not None:
            async with async_session_factory() as s:
                await s.execute(delete(UserSession).where(UserSession.user_id == user_id))
                await s.execute(delete(User).where(User.id == user_id))
                await s.commit()
