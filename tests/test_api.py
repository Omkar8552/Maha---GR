"""
GR Sarthi – API Integration Tests.
Tests health check, document listing, seeded sample GR, and chat retrieval.
"""

import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.database.engine import init_db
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
async def test_document_stats_and_sample_seed():
    # Make sure app startup has run
    await init_db()
    await initialize_services()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get("/api/documents/stats")
        assert res.status_code == 200
        stats = res.json()
        assert "total_documents" in stats
        assert "departments" in stats


@pytest.mark.asyncio
async def test_chat_non_streaming():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        payload = {
            "query": "मौजे गोलवाडी येथील जमीन कोणत्या कारणासाठी आरक्षित होती?",
            "language": "mr",
        }
        res = await ac.post("/api/chat", json=payload)
        assert res.status_code == 200
        data = res.json()
        assert "answer" in data
        assert "conversation_id" in data
        assert len(data["answer"]) > 10
        assert "citations" in data
