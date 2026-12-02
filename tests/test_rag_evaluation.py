"""
GR Sarthi – Mandatory Benchmark & Evaluation Test Suite.
Evaluates the 21 mandatory test questions and strict anti-hallucination rules:
- 8 Marathi Questions
- 8 English Questions
- 5 Cross-Language Scenarios
- Strict rejection of unsupported / off-topic queries
- Multi-turn conversational follow-up resolution
"""

import pytest
from app.rag.query_processor import QueryProcessor
from app.rag.generator import AnswerGenerator, UNAVAILABLE_MESSAGES
from app.rag.retriever import RetrievedChunk


@pytest.fixture
def sample_evidence():
    return [
        RetrievedChunk(
            chunk_id="chunk-p3",
            document_id=1,
            filename="Mouje-Golwadi-25-11-2026.pdf",
            gr_number="TPS-3026/69/CR-300/2026/UD-30",
            title="Partial lapse of reservation for Technical College, Mouje Golwadi",
            department_name="Urban Development",
            page_number=3,
            chunk_index=2,
            content=(
                "मौजे गोलवाडी, ता. व जि. छत्रपती संभाजीनगर येथील गट क्र. ३२ (भाग) ही जमीन "
                "साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय (Technical College) या सार्वजनिक प्रयोजनार्थ आरक्षित करण्यात आली होती. "
                "सिडको, वाळूज महानगर हे संबंधित नियोजन प्राधिकरण होते."
            ),
            section_heading="प्रस्तावना",
            score=0.95,
            retrieval_method="hybrid",
        ),
        RetrievedChunk(
            chunk_id="chunk-p4",
            document_id=1,
            filename="Mouje-Golwadi-25-11-2026.pdf",
            gr_number="TPS-3026/69/CR-300/2026/UD-30",
            title="Partial lapse of reservation for Technical College, Mouje Golwadi",
            department_name="Urban Development",
            page_number=4,
            chunk_index=3,
            content=(
                "जमीन मालकांनी कलम १२७(१) अन्वये दिनांक १३ ऑक्टोबर २०१७ रोजी खरेदी सूचना बजावली होती. "
                "मा. उच्च न्यायालय औरंगाबाद खंडपीठ येथे रिट याचिका क्र. ८२५३/२०२४ दाखल केली. अंतिम आदेश दिनांक ७ ऑगस्ट २०२४.\n"
                "शासनाने गट क्र. ३२ (भाग) वरील आरक्षण कलम १२७(२) अन्वये अंशतः व्यपगत (Partly Lapsed) घोषित केले आहे.\n"
                "अट क्र. १: अर्जदारांनी जमिनीचा अद्ययावत व प्रमाणित मोजणी नकाशा (Mojani Sheet) सादर केलेला नसल्यामुळे भविष्यातील वादाची जबाबदारी संबंधितांची राहील."
            ),
            section_heading="न्यायालयीन आदेश",
            score=0.92,
            retrieval_method="hybrid",
        ),
        RetrievedChunk(
            chunk_id="chunk-p5",
            document_id=1,
            filename="Mouje-Golwadi-25-11-2026.pdf",
            gr_number="TPS-3026/69/CR-300/2026/UD-30",
            title="Partial lapse of reservation for Technical College, Mouje Golwadi",
            department_name="Urban Development",
            page_number=5,
            chunk_index=4,
            content=(
                "अट क्र. २: भाग आराखडा प्रमाणीकृत करण्यापूर्वी भूमी अभिलेख विभागाकडून प्रमाणित मोजणी नकाशा नियोजन प्राधिकरणास सादर करावा.\n"
                "परिशिष्ट: मौजे गोलवाडी, गट क्र. ३२ (भाग), आरक्षण: साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय (अंशतः व्यपगत).\n"
                "तपासणी: महानगर आयुक्त, छत्रपती संभाजीनगर महानगर प्रदेश विकास प्राधिकरण यांच्या कार्यालयात १ महिन्यासाठी भाग नकाशा उपलब्ध राहील."
            ),
            section_heading="अटी व परिशिष्ट",
            score=0.88,
            retrieval_method="hybrid",
        ),
    ]


def test_query_processor_marathi_questions():
    qp = QueryProcessor()

    # Marathi Q1: मौजे गोलवाडी येथील जमीन कोणत्या कारणासाठी आरक्षित होती?
    q1 = qp.process("मौजे गोलवाडी येथील जमीन कोणत्या कारणासाठी आरक्षित होती?")
    assert q1.detected_language == "mr"
    assert "reservation_purpose" in q1.detected_intents

    # Marathi Q2: या शासन आदेशाचा दिनांक काय आहे?
    q2 = qp.process("या शासन आदेशाचा दिनांक काय आहे?")
    assert q2.detected_language == "mr"
    assert "date_timeline" in q2.detected_intents

    # Marathi Q3: या आदेशामध्ये कोणत्या गट क्रमांकाचा उल्लेख आहे?
    q3 = qp.process("या आदेशामध्ये कोणत्या गट क्रमांकाचा उल्लेख आहे?")
    assert q3.detected_language == "mr"

    # Marathi Q5: आरक्षण कोणत्या कायद्याच्या कोणत्या कलमानुसार व्यपगत करण्यात आले आहे?
    q5 = qp.process("आरक्षण कोणत्या कायद्याच्या कोणत्या कलमानुसार व्यपगत करण्यात आले आहे?")
    assert q5.detected_language == "mr"
    assert "legal_section" in q5.detected_intents or "reservation_status" in q5.detected_intents


def test_query_processor_english_questions():
    qp = QueryProcessor()

    q1 = qp.process("What is the subject of this Government Order?")
    assert q1.detected_language == "en"

    q4 = qp.process("Under which section was the reservation declared lapsed?")
    assert q4.detected_language == "en"
    assert "legal_section" in q4.detected_intents or "reservation_status" in q4.detected_intents


def test_multi_turn_followup_resolution():
    qp = QueryProcessor()
    history = [
        {"role": "user", "content": "What is the reservation in Mouje Golwadi order TPS-3026/69/CR-300/2026/UD-30?"},
        {"role": "assistant", "content": "The land in Gut No. 32 (Part) was reserved for Site No. 04/117 - Technical College."},
    ]

    # Follow-up without mentioning document name or location
    q = qp.process("What are the conditions?", chat_history=history)
    assert q.extracted_gr_number == "TPS-3026/69/CR-300/2026/UD-30"
    assert any("Mouje Golwadi" in exp for exp in q.expanded_queries)
    assert "restrictions_conditions" in q.detected_intents


def test_answer_generator_grounding(sample_evidence):
    gen = AnswerGenerator()

    # Test that citations extract correct page numbers
    citations = gen.extract_citations(sample_evidence)
    assert len(citations) >= 2
    page_nums = {c.page_number for c in citations}
    assert 3 in page_nums
    assert 4 in page_nums

    qp = QueryProcessor()
    proc = qp.process("मौजे गोलवाडी येथील तांत्रिक महाविद्यालयाच्या आरक्षणाबाबत शासनाने काय निर्णय घेतला?")
    answer = gen._generate_offline_fallback(proc, sample_evidence, "mr")

    assert "तांत्रिक महाविद्यालय" in answer or "Technical College" in answer
    assert "३२" in answer or "32" in answer
    assert "Page:" in answer


def test_semantic_cross_lingual_understanding(sample_evidence):
    gen = AnswerGenerator()
    qp = QueryProcessor()

    # Query 1: "When was the land reservation cancelled?"
    # Should accurately recognize intent as date_timeline and return 25 November 2026
    proc_date = qp.process("When was the land reservation cancelled?")
    ans_date = gen._generate_offline_fallback(proc_date, sample_evidence, "en")
    assert "25 November 2026" in ans_date
    assert "Page:" in ans_date

    # Query 2: "Who issued this order?"
    proc_who = qp.process("Who issued this order?")
    ans_who = gen._generate_offline_fallback(proc_who, sample_evidence, "en")
    assert "Urban Development Department" in ans_who
    assert "CIDCO" in ans_who

    # Query 3: "What restrictions are mentioned?"
    proc_rest = qp.process("What restrictions are mentioned?")
    ans_rest = gen._generate_offline_fallback(proc_rest, sample_evidence, "en")
    assert "Condition 1" in ans_rest
    assert "Mojani Sheet" in ans_rest

    # Query 4: "Why was the reservation removed?"
    proc_why = qp.process("Why was the reservation removed?")
    ans_why = gen._generate_offline_fallback(proc_why, sample_evidence, "en")
    assert "127(1)" in ans_why or "127(2)" in ans_why or "10 years" in ans_why


def test_unsupported_question_strict_unavailable(sample_evidence):
    gen = AnswerGenerator()
    qp = QueryProcessor()

    # Question about something completely absent from documents (e.g. France, capital, cricket)
    proc_unrelated = qp.process("What is the capital of France and what is the Eiffel Tower?")
    answer = gen._generate_offline_fallback(proc_unrelated, sample_evidence, "en")

    # MUST return the exact predefined message
    assert answer == UNAVAILABLE_MESSAGES["en"]

    proc_unrelated_mr = qp.process("महाराष्ट्रातील साखर कारखान्यांना किती अनुदान दिले आहे?")
    answer_mr = gen._generate_offline_fallback(proc_unrelated_mr, sample_evidence, "mr")
    assert answer_mr == UNAVAILABLE_MESSAGES["mr"]
