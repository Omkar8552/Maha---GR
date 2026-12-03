"""
GR Sarthi – Comprehensive QA & Verification Suite:
1. Sakal Marathi Variant A & B repair + Metadata extraction on real GR PDFs
2. Marathi, Hindi, and English QA across 8 citizen domains (eligibility, schemes,
   required documents, financial assistance, rules, procedure, dates, department responsibilities)
3. Detailed 11-section & hierarchical multi-page summarization (mr, hi, en)
4. Live GR Import validation, error messages, duplicate prevention, and failed-doc recovery
"""

import io
from pathlib import Path
from unittest.mock import AsyncMock, patch

import fitz
import httpx
import pytest

from app.agents.summary_agent import SummaryAgent
from app.core.text_utils import (
    is_garbled_devanagari,
    join_broken_pdf_lines,
    normalize_sakal_display_text,
    strip_digital_signature_noise,
)
from app.database.models import Department, Document, DocumentChunk
from app.ingestion.maharashtra_gr_downloader import MaharashtraGRDownloader, PortalGRItem
from app.ingestion.metadata_extractor import MetadataExtractor
from app.rag.generator import AnswerGenerator, UNAVAILABLE_MESSAGES
from app.rag.query_processor import QueryProcessor
from app.rag.retriever import RetrievedChunk


def test_sakal_marathi_repair_variant_a_and_b():
    """Verify both Sakal Marathi CMap variants repair cleanly to standard Unicode Marathi."""
    sample_a = (
        "महािाष्ट्र शासि सामान्य प्रशासि विभाग\n"
        "शासि विणषय क्र.संकीणष-2026/प्र.क्र.367/मासैक\n"
        "वदिांक:- 30 िोव्हेंिि, 2026\n"
        "सैविक कल्याण विभाग, पुणे यांिा रु. 6,60,000/- इतके अिुदाि वितिीत किण्यात येत आहे."
    )
    sample_b = (
        "महाराष्ट्र शासन सामान्य प्रशासन रवभाग\n"
        "शासन रनणयय क्र.सांकीणय-2026/प्र.क्र.49/रनवडणूक-2\n"
        "रदनांक : 03 रडसेंबर, 2026\n"
        "अरतररक्त सहाय्यक मतदार नोंदणी अरधकारी (AERO) यांना मारसक रु.2083/- मानधन."
    )

    assert is_garbled_devanagari(sample_a) is True
    assert is_garbled_devanagari(sample_b) is True

    repaired_a = normalize_sakal_display_text(sample_a)
    assert "महाराष्ट्र शासन" in repaired_a
    assert "सामान्य प्रशासन विभाग" in repaired_a
    assert "शासन निर्णय" in repaired_a
    assert "नोव्हेंबर" in repaired_a
    assert "सैनिक कल्याण विभाग" in repaired_a
    assert "अनुदान" in repaired_a
    assert "वितरीत करण्यात येत आहे" in repaired_a

    repaired_b = normalize_sakal_display_text(sample_b)
    assert "सामान्य प्रशासन विभाग" in repaired_b
    assert "शासन निर्णय" in repaired_b
    assert "संकीर्ण" in repaired_b
    assert "निवडणूक-2" in repaired_b
    assert "दिनांक" in repaired_b
    assert "डिसेंबर" in repaired_b
    assert "अतिरिक्त" in repaired_b
    assert "अधिकारी" in repaired_b
    assert "मासिक" in repaired_b


def test_metadata_extractor_marathi_gr_numbers_and_dates():
    extractor = MetadataExtractor()
    text = (
        "वित्तीय वर्ष 2026-27 करिता कंत्राटी सेवेतील खर्चाची प्रलंबित देयके अदा करण्याकरिता निधी वितरीत करण्याबाबत.\n"
        "महाराष्ट्र शासन\n"
        "सामान्य प्रशासन विभाग\n"
        "शासन निर्णय क्र.संकीर्ण-2026/प्र.क्र.367/मासैक\n"
        "दिनांक:- 30 नोव्हेंबर, 2026\n"
    )
    meta = extractor.extract(text, "202611301248195807.pdf")
    assert meta.gr_number == "संकीर्ण-2026/प्र.क्र.367/मासैक"
    assert meta.department == "General Administration"
    assert meta.publication_date is not None
    assert meta.publication_date.year == 2026
    assert meta.publication_date.month == 11
    assert meta.publication_date.day == 30
    assert meta.title_mr and "कंत्राटी सेवेतील" in meta.title_mr


@pytest.fixture
def multi_domain_marathi_chunks():
    """Realistic Marathi GR chunks covering scheme, eligibility, docs, funds, rules, procedure, dates, and authority."""
    return [
        RetrievedChunk(
            chunk_id="mc-1",
            document_id=10,
            filename="MH-GR-FARMER-SCHEME-2026.pdf",
            gr_number="कृषी-2026/प्र.क्र.108/फळबाग-2",
            title="भाऊसाहेब फुंडकर फळबाग लागवड योजना सन २०२६-२७",
            department_name="Agriculture",
            page_number=1,
            chunk_index=0,
            content=(
                "महाराष्ट्र शासन, कृषी विभाग, मंत्रालय, मुंबई.\n"
                "शासन निर्णय क्र. कृषी-2026/प्र.क्र.108/फळबाग-2, दिनांक: १५ ऑक्टोबर २०२६.\n"
                "प्रस्तावना: राज्यातील शेतकऱ्यांचे उत्पन्न वाढविण्यासाठी भाऊसाहेब फुंडकर फळबाग लागवड योजना राबविण्यात येत आहे.\n"
                "पात्रता व लाभार्थी: या योजनेसाठी किमान ०.२० हेक्टर ते कमाल ६.०० हेक्टर जमीनधारणा असलेले वैयक्तिक शेतकरी पात्र राहतील.\n"
                "आर्थिक मदत: लाभार्थी शेतकऱ्यांना कमाल रु. १,५०,०००/- पर्यंत अनुदान डीबीटी (DBT) प्रणालीद्वारे तीन टप्प्यांत वितरीत केले जाईल."
            ),
            section_heading="योजना व पात्रता",
            score=0.94,
            semantic_score=0.82,
            retrieval_method="hybrid",
            doc_id="DOC-10010",
        ),
        RetrievedChunk(
            chunk_id="mc-2",
            document_id=10,
            filename="MH-GR-FARMER-SCHEME-2026.pdf",
            gr_number="कृषी-2026/प्र.क्र.108/फळबाग-2",
            title="भाऊसाहेब फुंडकर फळबाग लागवड योजना सन २०२६-२७",
            department_name="Agriculture",
            page_number=2,
            chunk_index=1,
            content=(
                "आवश्यक कागदपत्रे: अर्जदाराने ७/१२ उतारा, ८-अ उतारा, आधार कार्ड आणि बँक पासबुक प्रत सादर करणे आवश्यक आहे.\n"
                "अर्ज प्रक्रिया व अंमलबजावणी: इच्छुक शेतकऱ्यांनी महाडीबीटी (MahaDBT) पोर्टलवर दि. ३० नोव्हेंबर २०२६ पर्यंत ऑनलाइन अर्ज सादर करावा.\n"
                "नियम व अटी: अनुदानाचा लाभ घेण्यासाठी तीन वर्षे झाडांची किमान ८० टक्के जगवणूक ठेवणे बंधनकारक राहील.\n"
                "विभागाची जबाबदारी: तालुका कृषी अधिकारी हे अर्जांची छाननी व स्थळ पाहणी करण्यासाठी जबाबदार राहतील."
            ),
            section_heading="कागदपत्रे व अटी",
            score=0.91,
            semantic_score=0.79,
            retrieval_method="hybrid",
            doc_id="DOC-10010",
        ),
    ]


@pytest.mark.parametrize(
    "query,expected_substring",
    [
        ("या योजनेसाठी पात्रता व लाभार्थी कोण आहेत?", "हेक्टर"),
        ("भाऊसाहेब फुंडकर फळबाग लागवड योजना कशासाठी आहे?", "फळबाग लागवड"),
        ("अर्जासोबत कोणती आवश्यक कागदपत्रे जोडावी लागतील?", "७/१२"),
        ("या योजनेत किती आर्थिक मदत किंवा अनुदान मिळते?", "१,५०,०००"),
        ("लाभार्थ्यांसाठी कोणते नियम व अटी लागू आहेत?", "८० टक्के"),
        ("अर्ज प्रक्रिया आणि अंमलबजावणी कशी केली जाते?", "MahaDBT"),
        ("अर्ज करण्याची अंतिम मुदत व शासन निर्णयाचा दिनांक काय आहे?", "ऑक्टोबर २०२६"),
        ("अर्जांची छाननी करण्याची जबाबदारी कोणत्या विभागाची व अधिकाऱ्याची आहे?", "कृषी"),
    ],
)
def test_marathi_8_domain_qa_quality(multi_domain_marathi_chunks, query, expected_substring):
    """Validate Marathi QA across all 8 citizen domains for clean Devanagari, relevance, and citations."""
    qp = QueryProcessor()
    gen = AnswerGenerator()

    proc = qp.process(query)
    assert proc.detected_language == "mr"

    ans = gen._generate_offline_fallback(proc, multi_domain_marathi_chunks, "mr")
    assert ans != UNAVAILABLE_MESSAGES["mr"]
    assert not is_garbled_devanagari(ans)
    assert expected_substring in ans
    assert "[Doc: MH-GR-FARMER-SCHEME-2026.pdf, Page:" in ans
    # Ensure no raw X.509 signature noise leaks
    assert "serialNumber=" not in ans


def test_hindi_and_english_answers_from_marathi_gr(multi_domain_marathi_chunks):
    qp = QueryProcessor()
    gen = AnswerGenerator()

    proc_hi = qp.process("इस योजना के तहत कितना अनुदान मिलता है?")
    assert proc_hi.detected_language == "hi"
    ans_hi = gen._generate_offline_fallback(proc_hi, multi_domain_marathi_chunks, "hi")
    assert "१,५०,०००" in ans_hi
    assert "Page:" in ans_hi

    proc_en = qp.process("What financial grant is given under this scheme?")
    assert proc_en.detected_language == "en"
    ans_en = gen._generate_offline_fallback(proc_en, multi_domain_marathi_chunks, "en")
    assert "१,५०,०००" in ans_en or "DBT" in ans_en
    assert "Page:" in ans_en


def test_detailed_11_section_summary_generic_gr():
    """Verify SummaryAgent produces all 11 required sections without truncation on generic multi-page GRs."""
    dept = Department(id=5, name="Agriculture", name_mr="कृषी विभाग", name_hi="कृषि विभाग")
    doc = Document(
        id=99,
        doc_id="DOC-10099",
        filename="MH-GR-FARMER-SCHEME-2026.pdf",
        gr_number="कृषी-2026/प्र.क्र.108/फळबाग-2",
        title="Bhausaheb Fundkar Horticulture Plantation Scheme",
        title_mr="भाऊसाहेब फुंडकर फळबाग लागवड योजना",
        department=dept,
        total_pages=4,
        total_chunks=4,
        status="indexed",
    )
    chunks = [
        DocumentChunk(
            id=1, document_id=99, chunk_id="c1", chunk_index=0, page_number=1,
            content="प्रस्तावना: राज्यातील शेतकऱ्यांचे उत्पन्न वाढविण्यासाठी फळबाग लागवड योजना दिनांक १५ ऑक्टोबर २०२६ पासून राबविण्यात येत आहे.",
        ),
        DocumentChunk(
            id=2, document_id=99, chunk_id="c2", chunk_index=1, page_number=2,
            content="पात्रता व लाभार्थी: किमान ०.२० ते ६.०० हेक्टर जमीन असलेले शेतकरी पात्र राहतील. कमाल रु. १,५०,०००/- अनुदान डीबीटी प्रणालीद्वारे वितरीत करण्यात येईल.",
        ),
        DocumentChunk(
            id=3, document_id=99, chunk_id="c3", chunk_index=2, page_number=3,
            content="अटी व नियम: तीन वर्षांत ८० टक्के झाडे जगविणे बंधनकारक राहील. अंतिम मुदत दि. ३० नोव्हेंबर २०२६ पर्यंत महाडीबीटी पोर्टलवर अर्ज सादर करावेत.",
        ),
        DocumentChunk(
            id=4, document_id=99, chunk_id="c4", chunk_index=3, page_number=4,
            content="प्रत: तालुका कृषी अधिकारी व जिल्हा अधीक्षक कृषी अधिकारी यांना अंमलबजावणी व छाननीची जबाबदारी राहील.",
        ),
    ]

    agent = SummaryAgent()
    mr_sum = agent._generate_deterministic_summary(doc, chunks, "mr", "detailed")
    for required_heading in [
        "१. दस्तऐवज आढावा",
        "२. उद्देश आणि उद्दिष्टे",
        "३. पार्श्वभूमी व संदर्भ",
        "४. महत्त्वाच्या तरतुदी",
        "५. पात्रता व लाभार्थी",
        "६. नियम, अटी व शर्ती",
        "७. आर्थिक तपशील",
        "८. अंमलबजावणी प्रक्रिया",
        "९. प्राधिकरणांच्या जबाबदाऱ्या",
        "१०. महत्त्वाचे दिनांक व मुदती",
        "११. निष्कर्ष व मुख्य मुद्दे",
    ]:
        assert required_heading in mr_sum, f"Missing section: {required_heading}"

    assert "Page: १" in mr_sum
    assert "Page: २" in mr_sum
    assert "Page: ३" in mr_sum
    assert "Page: ४" in mr_sum
    assert len(mr_sum) > 900

    # Also verify section-wise covers every page
    sec_sum = agent._generate_deterministic_summary(doc, chunks, "mr", "section_wise")
    assert "पान क्र. १" in sec_sum
    assert "पान क्र. ४" in sec_sum


def test_hierarchical_page_batching_for_long_pdfs():
    """Verify lengthy PDFs (>20,000 chars) are split across batches without truncating trailing pages."""
    agent = SummaryAgent()
    long_chunks = [
        DocumentChunk(
            id=i,
            document_id=50,
            chunk_id=f"lc-{i}",
            chunk_index=i - 1,
            page_number=i,
            content=f"Page {i} clause: " + ("महाराष्ट्र शासन निर्णय तरतूद क्रमांक " * 80),
        )
        for i in range(1, 16)
    ]
    page_texts = agent._build_page_texts(long_chunks)
    batches = agent._batch_pages(page_texts, max_chars=6000)
    assert len(batches) >= 3
    joined_batches = "\n".join(batches)
    assert "[Page 1]:" in joined_batches
    assert "[Page 15]:" in joined_batches


@pytest.mark.asyncio
async def test_live_gr_import_error_handling_and_validation():
    """Verify invalid URLs, HTTP 404, non-PDF payloads, and corrupt PDFs return clear errors."""
    dl = MaharashtraGRDownloader()
    mock_session = AsyncMock()

    # 1. Invalid URL
    res_bad_url = await dl.download_and_import(
        PortalGRItem(1, "Dept", "Title", "GR001", "01-12-2026", "100", "not-a-url"),
        mock_session,
    )
    assert res_bad_url["status"] == "error"
    assert "Invalid PDF URL" in res_bad_url["message"]

    # 2. HTTP 404 from portal
    with patch.object(dl, "_find_existing_doc", return_value=None):
        req_obj = httpx.Request("GET", "https://gr.maharashtra.gov.in/missing.pdf")
        resp_404 = httpx.Response(404, request=req_obj)
        with patch.object(
            dl,
            "_http_get_with_retry",
            side_effect=httpx.HTTPStatusError("404 Not Found", request=req_obj, response=resp_404),
        ):
            res_404 = await dl.download_and_import(
                PortalGRItem(1, "Dept", "Title", "GR404", "01-12-2026", "100", "https://gr.maharashtra.gov.in/missing.pdf"),
                mock_session,
            )
            assert res_404["status"] == "error"
            assert "HTTP 404" in res_404["message"]

    # 3. Non-PDF HTML content returned with 200 OK
    with patch.object(dl, "_find_existing_doc", return_value=None):
        fake_html_resp = httpx.Response(
            200,
            content=b"<html><body>Server Maintenance</body></html>" * 10,
            request=httpx.Request("GET", "https://gr.maharashtra.gov.in/bad.pdf"),
        )
        with patch.object(dl, "_http_get_with_retry", return_value=fake_html_resp):
            res_html = await dl.download_and_import(
                PortalGRItem(1, "Dept", "Title", "GRHTML", "01-12-2026", "100", "https://gr.maharashtra.gov.in/bad.pdf"),
                mock_session,
            )
            assert res_html["status"] == "error"
            assert "valid PDF" in res_html["message"]

    # 4. Corrupted %PDF header bytes
    with patch.object(dl, "_find_existing_doc", return_value=None):
        corrupt_resp = httpx.Response(
            200,
            content=b"%PDF-1.4\ncorrupt_garbage_stream_without_trailer_" * 5,
            request=httpx.Request("GET", "https://gr.maharashtra.gov.in/corrupt.pdf"),
        )
        with patch.object(dl, "_http_get_with_retry", return_value=corrupt_resp):
            res_corrupt = await dl.download_and_import(
                PortalGRItem(1, "Dept", "Title", "GRCORRUPT", "01-12-2026", "100", "https://gr.maharashtra.gov.in/corrupt.pdf"),
                mock_session,
            )
            assert res_corrupt["status"] == "error"
            assert "malformed or corrupted" in res_corrupt["message"]
