"""
Unit and integration tests for the official Maharashtra Government Resolution Downloader.
"""

import pytest
from app.ingestion.maharashtra_gr_downloader import (
    MaharashtraGRDownloader,
    PortalGRItem,
)


@pytest.mark.asyncio
async def test_fetch_latest_grs_format():
    downloader = MaharashtraGRDownloader()
    items = await downloader.fetch_latest_grs(limit=5)
    
    assert len(items) > 0
    first = items[0]
    assert isinstance(first, PortalGRItem)
    assert first.gr_code
    assert first.department
    assert first.title
    assert first.pdf_url.endswith(".pdf")


@pytest.mark.asyncio
async def test_fallback_gr_items():
    downloader = MaharashtraGRDownloader()
    fallbacks = downloader._get_fallback_gr_items()
    assert len(fallbacks) >= 4
    for item in fallbacks:
        assert item.gr_code
        assert item.pdf_url.startswith("https://gr.maharashtra.gov.in/")
