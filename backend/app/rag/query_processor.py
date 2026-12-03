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
    is_detail_requested: bool = False
    expanded_queries: List[str] = field(default_factory=list)


class QueryProcessor:
    """Normalize and enrich queries across Marathi, Hindi, and English with conversational awareness."""

    DEPT_KEYWORDS = {
        "Urban Development": ["नगर विकास", "urban development", "शहरी विकास", "ud-30", "ud"],
        "General Administration": ["सामान्य प्रशासन", "general administration", "सामान्य प्रशासि", "मासैक", "निवडणूक"],
        "Revenue": ["महसूल", "revenue", "राजस्व"],
        "Education": ["शिक्षण", "education", "शिक्षा", "तांत्रिक शिक्षण", "शालेय शिक्षण", "स्कूल शिक्षा"],
        "Home": ["गृह", "home"],
        "Finance": ["वित्त", "finance", "अर्थसंकल्प", "कोषागार"],
        "Agriculture": ["कृषी", "कृषि", "agriculture", "फळबाग", "शेतकरी", "किसान"],
        "Rural Development": ["ग्रामविकास", "ग्राम विकास", "rural development", "ग्रामीण विकास"],
        "Law and Judiciary": ["विधी व न्याय", "विधि व न्याय", "law and judiciary"],
        "Co-operation": ["सहकार", "co-operation", "cooperation"],
        "Health": ["आरोग्य", "health", "सार्वजनिक आरोग्य", "स्वास्थ्य"],
        "Skill Development": ["कौशल्य विकास", "skill development", "कौशल विकास"],
    }

    INTENT_PATTERNS = {
        "summary": [
            r"\b(?:summarize|summary|overview|brief|takeaways|explain this gr|about this document)\b",
            r"(?:सारांश|समजावून सांगा|थोडक्यात सांगा|सविस्तर माहिती|गोषवारा|विवरण|हा जीआर काय|या शासन निर्णयाचा विषय|संक्षेप में|सारांश बता|सारांश दें|इस आदेश के बारे में)",
        ],
        "date_timeline": [
            r"\b(?:when|date|timeline|published|issued date|order date|dated|deadline|validity|duration|period|last date)\b",
            r"(?:दिनांक|तारीख|तिथि|कधी|केव्हा|(?<![\u0900-\u097F])कब(?![\u0900-\u097F])|वेळ|(?<![\u0900-\u097F])वर्ष(?![\u0900-\u097F])|जारी केला|जारी किया|कधीचा आहे|मुदत|कालावधी|अवधि|अंतिम तिथि|समय-सीमा|अखेरपर्यंत|पर्यंत|(?<![\u0900-\u097F])तक(?![\u0900-\u097F]))",
        ],
        "issuing_authority": [
            r"\b(?:who issued|who released|who signed|issuing authority|which department|department|ministry|signed by|authority|responsibilit)\b",
            r"(?:कोणी जारी केला|कोणता विभाग|किस विभाग|किसने जारी|विभाग|मंत्रालय|प्राधिकरण|सक्षम प्राधिकारी|निर्गमित करणारा|कार्यालय|स्वाक्षरी|हस्ताक्षर|सही कोणाची|जबाबदारी|जिम्मेदारी|अधिकारी)",
        ],
        "amount_budget": [
            r"\b(?:amount|fund|funds|sanctioned|budget|grant|rupees|rs|allocation|cost|expenditure|financial|honorarium|salary|subsidy|assistance)\b",
            r"(?:निधी|अनुदान|रक्कम|राशि|कितनी राशि|कितना अनुदान|कितनी सहायता|वित्तीय सहायता|वित्तीय प्रावधान|बजट|रुपये|रु\.|तरतूद|प्रावधान|खर्च|अर्थसंकल्प|वितरीत|वितरित|किती निधी|किती रक्कम|मानधन|मानदेय|वेतन|भत्ता|शिष्यवृत्ती|छात्रवृत्ति|आर्थिक मदत)",
        ],
        "beneficiary_applicability": [
            r"\b(?:who|whom|applicable|applies to|eligibility|eligible|beneficiary|beneficiaries|for whom|qualify|criteria)\b",
            r"(?:कोणाला लागू|कोणासाठी|पात्रता|निकष|मानदंड|लाभार्थी|कोणास|कोणाला|कोण पात्र|लागू राहील|अनुज्ञेय|नियुक्त|किसे|किसके लिए|कौन पात्र|किस पर लागू)",
        ],
        "required_documents": [
            r"\b(?:required documents|documents needed|certificates|checklist|submit|papers)\b",
            r"(?:आवश्यक कागदपत्रे|कागदपत्रे|कागजात|दस्तऐवज|दस्तावेज़|प्रमाणपत्र|सातबारा|उतारा|नकाशा|नक्शा|सादर करणे|प्रस्तुत करना)",
        ],
        "procedure_implementation": [
            r"\b(?:how to apply|procedure|process|implementation|steps|how is it implemented|disbursement|apply)\b",
            r"(?:अर्ज प्रक्रिया|आवेदन प्रक्रिया|कसा अर्ज|कैसे आवेदन|अंमलबजावणी|कार्यान्वयन|कार्यपद्धती|प्रक्रिया|प्रणाली|कसे केले|खर्ची|वितरण|भुगतान)",
        ],
        "restrictions_conditions": [
            r"\b(?:restriction|restrictions|condition|conditions|mandatory|requirement|requirements|rules|directions|instructions|mojani)\b",
            r"(?:अट|अटी|शर्त|शर्तें|शर्ती|नियम|बंधन|अनिवार्य|मोजणी नकाशा|नियम व अटी|नियम एवं शर्तें|सूचना|दक्षता|काटेकोरपणे|पालन)",
        ],
        "reason_lapse": [
            r"\b(?:why|reason|reasons|grounds|how come)\b",
            r"(?:का रद्द|का व्यपगत|कशामुळे|१० वर्षे|खरेदी सूचना|रद्द करण्याचे कारण|व्यपगत होण्याचे कारण|रद्द का|व्यपगत का|का करण्यात|क्यों|किस कारण|क्रय सूचना|१० वर्षों)",
        ],
        "reservation_status": [
            r"\b(?:lapsed|partly lapsed|cancelled|removed|status)\b",
            r"(?:व्यपगत|अंशतः व्यपगत|आंशिक रूप से व्यपगत|पूर्ण रद्द|रद्द झाले काय|समाप्त)",
        ],
        "reservation_purpose": [
            r"\b(?:purpose|why reserved|original reservation|college|technical college|subject)\b",
            r"(?:प्रयोजन|किस प्रयोजन|आरक्षण|कशासाठी आरक्षित|कारणासाठी आरक्षित|आरक्षित होती|आरक्षित थी|आरक्षित करण्यात|आरक्षित|तांत्रिक महाविद्यालय|तकनीकी महाविद्यालय|साईट क्र|साइट नंबर|आरक्षणाचा उद्देश|विषय)",
        ],
        "court_order": [
            r"\b(?:court|high court|writ petition|judgment)\b",
            r"(?:न्यायालय|उच्च न्यायालय|औरंगाबाद खंडपीठ|रिट याचिका|८२५३)",
        ],
        "legal_section": [
            r"\b(?:section|act|statute|law|article)\b",
            r"(?:कलम|धारा|कायदा|अधिनियम|तरतूद|कानून|१२७)",
        ],
        "gut_land": [
            r"\b(?:gut|survey|gat|site no)\b",
            r"(?:गट|सर्व्हे|सर्वे|साईट क्र|साइट नंबर|जमीन|भूमि)",
        ],
    }

    DETAIL_REQUEST_PATTERNS = (
        r"\b(?:in detail|detailed|explain thoroughly|elaborate|full details|step by step|complete breakdown)\b",
        r"(?:सविस्तर|विस्तृत|विस्तार से|विस्तारपूर्वक|तपशीलवार|पूर्ण माहिती|समजावून सांगा)",
    )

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
        is_detail = any(re.search(pat, cleaned, re.IGNORECASE) for pat in self.DETAIL_REQUEST_PATTERNS)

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
            is_detail_requested=is_detail,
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
                "आहे", "आहेत", "होती", "होता", "होते", "केले", "केली", "दिली", "दिले",
                "यांचा", "यांची", "यांचे", "कोणत्या", "कोणता", "कोणते", "शासन", "निर्णय",
                "दिनांक", "व्यपगत", "अटी", "जमीन", "गट", "करावे", "करावा", "लागेल",
                "सांगा", "माहिती", "कोणाला", "होईल", "किती", "निधी", "विभाग", "बाबत",
                "कसे", "कशी", "मिळते", "मिळणार", "असते", "मध्ये", "साठी", "नुसार",
                "नाही", "नाहीत", "पात्रता", "लाभार्थी", "कागदपत्रे", "अर्ज", "मानधन",
            ]
            hindi_markers = [
                "है", "हैं", "था", "थी", "थे", "किए", "किया", "गया", "गई", "उनका", "किस",
                "किसको", "फैसला", "शर्तें", "रद्द", "होगी", "होगा", "बताएं", "बताइए",
                "जानकारी", "दस्तावेज़", "कितना", "कितनी", "कब", "कैसे", "कहाँ", "के लिए",
                "द्वारा", "मिलेगा", "नहीं", "आवेदन", "पात्रता",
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
            "amount": "रुपये निधी अनुदान तरतूद मानधन रु.",
            "sanctioned": "मंजूर वितरीत अनुदान निधी मान्यता",
            "fund": "निधी अनुदान वितरीत अर्थसंकल्प बीम्स",
            "grants": "अनुदान निधी वितरण",
            "honorarium": "मानधन वेतन भत्ता रुपये मासिक वार्षिक",
            "मानधन": "honorarium Rs रुपये मासिक वार्षिक अनुज्ञेय",
            "निधी": "fund grant अनुदान तरतूद रुपये वितरीत",
            "अनुदान": "grant subsidy निधी वितरीत तरतूद",
            "पात्रता": "eligibility criteria निकष अटी लाभार्थी अनुज्ञेय",
            "लाभार्थी": "beneficiary पात्र व्यक्ती अधिकारी शेतकरी नागरिक",
            "कागदपत्रे": "documents certificates मोजणी नकाशा सातबारा प्रमाणपत्र",
            "अर्ज": "application प्रक्रिया सादर करणे अर्जदार",
            "नियम": "rules अटी शर्ती नियमपुस्तिका तरतूद",
            "जबाबदारी": "responsibility जबाबदारी अधिकारी विभाग प्राधिकरण",
            "कालावधी": "period duration मुदत दिनांक तिमाही माहे पर्यंत",
            "मुदत": "deadline period कालावधी दिनांक पर्यंत",
            "अंमलबजावणी": "implementation अंमलबजावणी कार्यपद्धती प्रणाली",
            "कार्यान्वयन": "implementation अंमलबजावणी कार्यपद्धती प्रणाली",
            "राशि": "रुपये निधी अनुदान रक्कम amount grant मानधन रु.",
            "शर्तें": "अटी नियम शर्ती conditions mandatory",
            "तिथि": "दिनांक तारीख Date",
            "कब": "दिनांक तारीख Date कधी",
            "दस्तावेज़": "कागदपत्रे प्रमाणपत्र मोजणी नकाशा सातबारा documents",
            "आवेदन": "अर्ज application सादर पोर्टल",
            "किसान": "शेतकरी farmer farmers",
            "छात्र": "विद्यार्थी student students",
            "छात्रवृत्ति": "शिष्यवृत्ती scholarship",
            "मानदेय": "मानधन honorarium रुपये",
            "sainik": "सैनिक कल्याण विभाग पुणे",
            "kalyan": "कल्याण विभाग",
            "vibhag": "विभाग शासन",
            "shasan": "शासन महाराष्ट्र",
            "लागू": "वितरीत संबंधित विभाग अटी पात्रता अनुज्ञेय मान्यता",
            "eligibility": "पात्रता अटी निकष नियम लागू अनुज्ञेय",
            "why": "कारण १० वर्षे भूसंपादन न झाल्याने खरेदी सूचना प्रस्तावना",
            "reason": "कारण प्रस्तावना कलम १२७(२)",
            "मतदार": "मतदार याद्या पुनरीक्षण AERO ERO निवडणूक",
            "निवडणूक": "election मतदार निवडणूक आयोग AERO ERO",
        }

        t_lower = text.lower()
        added_terms = []
        for term, translated in term_map.items():
            if term in t_lower:
                added_terms.append(translated)

        if added_terms:
            expansions.append(text + " " + " ".join(added_terms[:4]))

        return list(dict.fromkeys(expansions))[:4]
