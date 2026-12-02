"""
GR Sarthi – Ingestion Pipeline Unit Tests.
"""

import pytest
from app.ingestion.chunker import DocumentChunker
from app.ingestion.metadata_extractor import MetadataExtractor
from app.ingestion.pdf_processor import PageContent


def test_chunker_basic():
    chunker = DocumentChunker(chunk_size=200, chunk_overlap=40)
    pages = [
        PageContent(
            page_number=1,
            text=(
                "महाराष्ट्र शासन\nनगर विकास विभाग, मंत्रालय, मुंबई.\n"
                "शासन आदेश क्रमांक: TPS-3026/69/CR-300/2026/UD-30\n"
                "दिनांक: २५ नोव्हेंबर २०२६\n\n"
                "विषय: मौजे गोलवाडी येथील तांत्रिक महाविद्यालय आरक्षण अंशतः व्यपगत करणेबाबत.\n"
                "महाराष्ट्र प्रादेशिक व नगर रचना अधिनियम, १९६६ चे कलम १२७(२)."
            ),
        ),
        PageContent(
            page_number=2,
            text="",
            is_blank=True,
        ),
    ]

    chunks = chunker.chunk_pages(pages)
    assert len(chunks) >= 1
    assert chunks[0].page_number == 1
    assert "TPS-3026" in chunks[0].content


def test_metadata_extractor():
    extractor = MetadataExtractor()
    sample_text = (
        "महाराष्ट्र शासन\n"
        "नगर विकास विभाग, मंत्रालय, मुंबई.\n"
        "शासन आदेश क्रमांक: TPS-3026/69/CR-300/2026/UD-30\n"
        "दिनांक: २५ नोव्हेंबर २०२६\n"
        "विषय: मौजे गोलवाडी येथील जमीन आरक्षण"
    )

    meta = extractor.extract(sample_text, "Mouje-Golwadi-25-11-2026.pdf")
    assert meta.gr_number == "TPS-3026/69/CR-300/2026/UD-30"
    assert meta.department == "Urban Development"
    assert meta.department_mr == "नगर विकास विभाग"
    assert meta.publication_date is not None
    assert meta.publication_date.day == 25
    assert meta.publication_date.month == 11
    assert meta.publication_date.year == 2026
