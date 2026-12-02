"""
GR Sarthi – Query Processor for Multilingual Retrieval & Multi-Turn Context Resolution.

Handles:
- Language detection (Marathi, Hindi, English, Mixed)
- Devanagari & legacy font query normalization
- Entity extraction (Document IDs, GR numbers, departments, Gut numbers, sections)
- Multi-turn conversation context resolution (anaphora resolution)
- Intent classification across general Government Resolution domains
- Cross-lingual query expansion
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional

logger = logging.getLogger("gr_sarthi.query_processor")


@dataclass
class ProcessedQuery:
    original_query: str
    normalized_query: str
    detected_language: str  # 'mr', 'hi', 'en'
    extracted_doc_id: Optional[str] = None
    extracted_gr_number: Optional[str] = None
    extracted_gut_number: Optional[str] = None
    extracted_department: Optional[str] = None
    extracted_section: Optional[str] = None
    detected_intents: List[str] = field(default_factory=list)
    is_summary_query: bool = False
    expanded_queries: List[str] = field(default_factory=list)


class QueryProcessor:
    """Normalize and enrich queries across Marathi, Hindi, and English with conversational awareness."""

    DEPT_KEYWORDS = {
        "Urban Development": ["नगर विकास", "urban development", "शहरी विकास", "ud-30", "ud"],
        "General Administration": ["सामान्य प्रशासन", "general administration", "सामान्य प्रशासि", "मासैक"],
        "Revenue": ["महसूल", "revenue", "राजस्व"],
        "Education": ["शिक्षण", "education", "शिक्षा", "तांत्रिक शिक्षण"],
        "Home": ["गृह", "home"],
        "Finance": ["वित्त", "finance", "अर्थसंकल्प"],
    }

    INTENT_PATTERNS = {
        "summary": [
            r"\b(?:summarize|summary|overview|brief|takeaways|explain this gr|about this document)\b",
            r"(?:सारांश|समजावून सांगा|थोडक्यात सांगा|माहिती द्या|गोषवारा|विवरण|हा जीआर काय)",
        ],
        "date_timeline": [
            r"\b(?:when|date|timeline|published|issued date|order date|dated)\b",
            r"(?:दिनांक|तारीख|कधी|केव्हा|वेळ|वर्ष|जारी केला|कधीचा आहे)",
        ],
        "issuing_authority": [
            r"\b(?:who issued|who released|who signed|issuing authority|which department|department|ministry|signed by|authority)\b",
            r"(?:कोणी जारी केला|कोणता विभाग|विभाग|प्राधिकरण|सक्षम प्राधिकारी|निर्गमित करणारा|कार्यालय|स्वाक्षरी|सही कोणाची)",
        ],
        "amount_budget": [
            r"\b(?:amount|fund|funds|sanctioned|budget|grant|rupees|rs|allocation|cost|expenditure|financial)\b",
            r"(?:निधी|अनुदान|रक्कम|रुपये|रु\.|तरतूद|खर्च|अर्थसंकल्प|वितरीत|किती निधी|किती रक्कम)",
        ],
        "beneficiary_applicability": [
            r"\b(?:who|whom|applicable|applies to|eligibility|eligible|beneficiary|beneficiaries|for whom)\b",
            r"(?:कोणाला लागू|कोणासाठी|पात्रता|निकष|लाभार्थी|कोणास|कोणाला)",
        ],
        "restrictions_conditions": [
            r"\b(?:restriction|restrictions|condition|conditions|mandatory|requirement|requirements|rules|directions|instructions|mojani)\b",
            r"(?:अट|अटी|शर्त|शर्ती|नियम|बंधन|मोजणी नकाशा|नियम व अटी|सूचना|दक्षता|काटेकोरपणे)",
        ],
        "reason_lapse": [
            r"\b(?:why|reason|reasons|grounds|how come)\b",
            r"(?:का रद्द|का व्यपगत|कशामुळे|१० वर्षे|खरेदी सूचना|रद्द करण्याचे कारण|व्यपगत होण्याचे कारण|रद्द का|व्यपगत का)",
        ],
        "reservation_status": [
            r"\b(?:lapsed|partly lapsed|cancelled|removed|status)\b",
            r"(?:व्यपगत|अंशतः व्यपगत|पूर्ण रद्द|रद्द झाले काय)",
        ],
        "reservation_purpose": [
            r"\b(?:purpose|why reserved|original reservation|college|technical college|subject)\b",
            r"(?:प्रयोजन|कशासाठी आरक्षित|कारणासाठी आरक्षित|आरक्षित होती|आरक्षित करण्यात|आरक्षित|तांत्रिक महाविद्यालय|साईट क्र|आरक्षणाचा उद्देश|विषय)",
        ],
        "court_order": [
            r"\b(?:court|high court|writ petition|judgment)\b",
            r"(?:न्यायालय|उच्च न्यायालय|औरंगाबाद खंडपीठ|रिट याचिका|८२५३)",
        ],
        "legal_section": [
            r"\b(?:section|act|statute|law|article)\b",
            r"(?:कलम|कायदा|अधिनियम|तरतूद|१२७)",
        ],
        "gut_land": [
            r"\b(?:gut|survey|gat|site no)\b",
            r"(?:गट|सर्व्हे|साईट क्र)",
        ],
    }

    def process(
        self, query: str, chat_history: Optional[List[dict]] = None
    ) -> ProcessedQuery:
        cleaned = self._clean_text(query)
        lang = self.detect_language(cleaned)

        context_entities = self._extract_history_context(chat_history) if chat_history else {}

        doc_id = self._extract_doc_id(cleaned) or context_entities.get("doc_id")
        gr_num = self._extract_gr_number(cleaned) or context_entities.get("gr_number")
        gut_num = self._extract_gut_number(cleaned) or context_entities.get("gut_number")
        dept = self._extract_department(cleaned) or context_entities.get("department")
        section = self._extract_section(cleaned)

        intents = self._classify_intents(cleaned)
        is_summary = "summary" in intents

        expansions = self._generate_expansions(cleaned, lang, context_entities, intents)

        return ProcessedQuery(
            original_query=query,
            normalized_query=cleaned,
            detected_language=lang,
            extracted_doc_id=doc_id,
            extracted_gr_number=gr_num,
            extracted_gut_number=gut_num,
            extracted_department=dept,
            extracted_section=section,
            detected_intents=intents,
            is_summary_query=is_summary,
            expanded_queries=expansions,
        )

    def detect_language(self, text: str) -> str:
        """Accurately identify Marathi, Hindi, or English."""
        if not text:
            return "mr"

        devanagari_chars = sum(1 for c in text if "\u0900" <= c <= "\u097F")
        latin_chars = sum(1 for c in text if "a" <= c.lower() <= "z")

        if devanagari_chars > latin_chars:
            marathi_markers = [
                "आहे", "होती", "केले", "यांचा", "कोणत्या", "शासन", "निर्णय", "दिनांक",
                "व्यपगत", "अटी", "जमीन", "गट", "करावे", "लागेल", "सांगा", "माहिती",
                "कोणाला", "होईल", "किती", "निधी", "विभाग",
            ]
            hindi_markers = [
                "है", "था", "थी", "किए", "उनका", "किस", "फैसला", "शर्तें", "रद्द",
                "होगी", "बताएं", "जानकारी", "दस्तावेज़", "कितना", "कब",
            ]

            mr_score = sum(1 for w in marathi_markers if w in text)
            hi_score = sum(1 for w in hindi_markers if w in text)

            if hi_score > mr_score:
                return "hi"
            return "mr"

        return "en"

    def _clean_text(self, text: str) -> str:
        text = re.sub(r"[\s\t\n]+", " ", text).strip()
        return text

    def _classify_intents(self, text: str) -> List[str]:
        intents = []
        lower = text.lower()
        for intent_name, patterns in self.INTENT_PATTERNS.items():
            for pat in patterns:
                if re.search(pat, lower, re.IGNORECASE):
                    intents.append(intent_name)
                    break
        return intents

    def _extract_doc_id(self, text: str) -> Optional[str]:
        m = re.search(r"\b(DOC-\d+)\b", text, re.IGNORECASE)
        if m:
            return m.group(1).upper()
        return None

    def _extract_gr_number(self, text: str) -> Optional[str]:
        match = re.search(
            r"(TPS[\-/]\d+[\-/]\d+[\-/]CR[\-/]\d+[\-/]\d+[\-/][A-Z0-9\-]+)",
            text,
            re.IGNORECASE,
        )
        if match:
            return match.group(1).strip()
        match2 = re.search(r"(CR[-/]\d+[-/]\d+)", text, re.IGNORECASE)
        if match2:
            return match2.group(1).strip()
        match3 = re.search(r"\b(20\d{14,16})\b", text)
        if match3:
            return match3.group(1).strip()
        return None

    def _extract_gut_number(self, text: str) -> Optional[str]:
        match = re.search(
            r"(?:गट\s*(?:क्र|क्रमांक|नं)?\.?\s*|Gut\s*(?:No)?\.?\s*)(\d+)",
            text,
            re.IGNORECASE,
        )
        if match:
            return f"Gut No. {match.group(1)}"
        return None

    def _extract_department(self, text: str) -> Optional[str]:
        lower = text.lower()
        for dept_name, keywords in self.DEPT_KEYWORDS.items():
            for kw in keywords:
                if kw in lower:
                    return dept_name
        return None

    def _extract_section(self, text: str) -> Optional[str]:
        match = re.search(r"(?:कलम|Section)\s*(\d+(?:\(\d+\))?)", text, re.IGNORECASE)
        if match:
            return f"Section {match.group(1)}"
        return None

    def _extract_history_context(self, chat_history: List[dict]) -> dict:
        """Extract key entities from previous conversation turns for follow-up resolution."""
        context = {}
        for msg in reversed(chat_history[-4:]):
            content = msg.get("content", "")
            if not context.get("doc_id"):
                d_id = self._extract_doc_id(content)
                if d_id:
                    context["doc_id"] = d_id
            if not context.get("gr_number"):
                gr = self._extract_gr_number(content)
                if gr:
                    context["gr_number"] = gr
            if not context.get("gut_number"):
                gut = self._extract_gut_number(content)
                if gut:
                    context["gut_number"] = gut
            if not context.get("department"):
                dept = self._extract_department(content)
                if dept:
                    context["department"] = dept
            if not context.get("topic"):
                if "गोलवाडी" in content or "golwadi" in content.lower():
                    context["topic"] = "Mouje Golwadi Technical College"
                elif "सैनिक" in content or "सैविक" in content or "sainik" in content.lower():
                    context["topic"] = "सैनिक कल्याण विभाग पुणे निधी वितरण"

        return context

    def _generate_expansions(
        self,
        text: str,
        lang: str,
        context_entities: Optional[dict] = None,
        intents: Optional[List[str]] = None,
    ) -> List[str]:
        """Generate translated/cross-lingual keywords and context-enriched query."""
        expansions = [text]

        is_short_followup = len(text.split()) <= 7 or any(
            w in text.lower()
            for w in [
                "conditions", "अटी", "शर्तें", "date", "दिनांक", "who", "कोण",
                "explain", "स्पष्ट", "second", "दुसरी", "this order", "this gr",
            ]
        )

        if context_entities and is_short_followup:
            enrichment_terms = []
            for key in ("topic", "gr_number", "gut_number", "doc_id"):
                if context_entities.get(key):
                    enrichment_terms.append(context_entities[key])
            if enrichment_terms:
                expansions.append(f"{text} {' '.join(enrichment_terms)}")

        # General + domain cross-lingual concept expansions
        term_map = {
            "तांत्रिक महाविद्यालय": "Technical College Site No 04/117",
            "technical college": "तांत्रिक महाविद्यालय साईट क्र ०४/११७",
            "व्यपगत": "lapse lapsed Section 127(2)",
            "lapsed": "व्यपगत अंशतः व्यपगत कलम १२७(२)",
            "lapse": "व्यपगत कलम १२७",
            "cancelled": "व्यपगत रद्द कलम १२७(२) lapse lapsed",
            "cancel": "रद्द व्यपगत",
            "अटी": "conditions mandatory नियम सूचना",
            "conditions": "अटी नियम शर्ती eligibility requirements",
            "restrictions": "अटी शर्ती नियम निर्बंध",
            "मोजणी नकाशा": "Mojani Sheet measurement map Land Records",
            "mojani sheet": "मोजणी नकाशा भूमी अभिलेख विभाग",
            "गोलवाडी": "Golwadi Chhatrapati Sambhajinagar",
            "golwadi": "गोलवाडी छत्रपती संभाजीनगर",
            "गट क्र. ३२": "Gut No. 32",
            "gut no. 32": "गट क्र. ३२",
            "who issued": "शासन निर्णय विभाग मंत्रालय अवर सचिव स्वाक्षरी department",
            "department": "विभाग मंत्रालय शासन निर्णय",
            "authority": "प्राधिकरण नियोजन प्राधिकरण विभाग शासन",
            "when": "दिनांक तारीख Date",
            "date": "दिनांक तारीख Date",
            "amount": "रुपये निधी अनुदान तरतूद रु.",
            "sanctioned": "मंजूर वितरीत अनुदान निधी",
            "fund": "निधी अनुदान वितरीत अर्थसंकल्प",
            "grants": "अनुदान निधी वितरण",
            "sainik": "सैनिक कल्याण विभाग पुणे",
            "kalyan": "कल्याण विभाग",
            "vibhag": "विभाग शासन",
            "shasan": "शासन महाराष्ट्र",
            "लागू": "वितरीत संबंधित विभाग अटी पात्रता",
            "eligibility": "पात्रता अटी निकष नियम लागू",
            "why": "कारण १० वर्षे भूसंपादन न झाल्याने खरेदी सूचना प्रस्तावना",
            "reason": "कारण प्रस्तावना कलम १२७(२)",
        }

        t_lower = text.lower()
        added_terms = []
        for term, translated in term_map.items():
            if term in t_lower:
                added_terms.append(translated)

        if added_terms:
            expansions.append(text + " " + " ".join(added_terms[:4]))

        return list(dict.fromkeys(expansions))[:4]
