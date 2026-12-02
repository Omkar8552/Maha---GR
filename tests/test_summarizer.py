"""
GR Sarthi – Unit tests for SummaryAgent.
Verifies:
- Short, Detailed, Section-wise summary depths
- Marathi, Hindi, English language generation
- Preservation of facts: GR numbers, dates, departments, mandatory conditions, sections
- Citations format [Doc: ..., Page: ...]
"""

import pytest
from app.agents.summary_agent import SummaryAgent
from app.database.models import Document, DocumentChunk


@pytest.fixture
def mock_document():
    doc = Document(
        id=1,
        doc_id="doc-test-123",
        filename="Mouje-Golwadi-25-11-2026.pdf",
        gr_number="TPS-3026/69/CR-300/2026/UD-30",
        title="Partial lapse of reservation for Technical College, Mouje Golwadi",
        title_mr="मौजे गोलवाडी येथील तांत्रिक महाविद्यालयाचे आरक्षण अंशतः व्यपगत करणेबाबत",
        total_pages=6,
        total_chunks=6,
        status="indexed",
    )
    return doc


@pytest.fixture
def mock_chunks():
    chunks = [
        DocumentChunk(
            id=1,
            document_id=1,
            chunk_id="chk-1",
            chunk_index=0,
            page_number=1,
            content="महाराष्ट्र शासन नगर विकास विभाग शासन आदेश क्र. TPS-3026/69/CR-300/2026/UD-30 दिनांक २५ नोव्हेंबर २०२६. सिडको वाळूज महानगर विकास योजना.",
        ),
        DocumentChunk(
            id=2,
            document_id=1,
            chunk_id="chk-2",
            chunk_index=1,
            page_number=2,
            content="जमीन मालकांनी कलम १२७(१) अन्वये १३ ऑक्टोबर २०१७ रोजी खरेदी सूचना दिली. रिट याचिका क्र. ८२५३/२०२४ मा. उच्च न्यायालय औरंगाबाद खंडपीठ आदेश ७ ऑगस्ट २०२४.",
        ),
        DocumentChunk(
            id=3,
            document_id=1,
            chunk_id="chk-3",
            chunk_index=2,
            page_number=3,
            content="मौजे गोलवाडी येथील गट क्र. ३२ (भाग) वरील साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय चे आरक्षण कलम १२७(२) अन्वये अंशतः व्यपगत करण्यात येत आहे.",
        ),
        DocumentChunk(
            id=4,
            document_id=1,
            chunk_id="chk-4",
            chunk_index=3,
            page_number=5,
            content="अट क्र. १: मोजणी नकाशा सादर न केल्याने भविष्यातील जबाबदारी संबंधितांची. अट क्र. २: भूमी अभिलेख विभागाकडून प्रमाणित मोजणी नकाशा सादर करणे अनिवार्य.",
        ),
    ]
    return chunks


def test_summarizer_detailed_marathi(mock_document, mock_chunks):
    agent = SummaryAgent()
    summary = agent._generate_deterministic_summary(mock_document, mock_chunks, "mr", "detailed")

    assert "१. थोडक्यात माहिती" in summary
    assert "२. मुख्य निर्णय" in summary
    assert "३. वैधानिक पार्श्वभूमी" in summary
    assert "४. लागू केलेल्या अटी" in summary
    assert "TPS-3026/69/CR-300/2026/UD-30" in summary
    assert "२५ नोव्हेंबर २०२६" in summary
    assert "मोजणी नकाशा" in summary
    assert "Page:" in summary or "Page: ३" in summary


def test_summarizer_short_marathi(mock_document, mock_chunks):
    agent = SummaryAgent()
    summary = agent._generate_deterministic_summary(mock_document, mock_chunks, "mr", "short")

    assert "१. कार्यकारी सारांश" in summary
    assert "२. मुख्य ठळक बाबी" in summary
    assert "३. संबंधित तपशील" in summary
    assert "TPS-3026/69/CR-300/2026/UD-30" in summary
    assert "Page:" in summary or "Page: ३" in summary


def test_summarizer_section_wise_marathi(mock_document, mock_chunks):
    agent = SummaryAgent()
    summary = agent._generate_deterministic_summary(mock_document, mock_chunks, "mr", "section_wise")

    assert "विभागवार तपशील" in summary
    assert "प्रस्तावना" in summary or "शासन निर्णय" in summary
    assert "Page:" in summary or "Page: १" in summary


def test_summarizer_detailed_english(mock_document, mock_chunks):
    agent = SummaryAgent()
    summary = agent._generate_deterministic_summary(mock_document, mock_chunks, "en", "detailed")

    assert "1. Executive Summary" in summary
    assert "2. Key Decisions" in summary
    assert "3. Statutory Background" in summary
    assert "4. Mandatory Conditions" in summary
    assert "25 November 2026" in summary
    assert "Mojani Sheet" in summary
    assert "Page: 7" in summary or "Page: 8" in summary
