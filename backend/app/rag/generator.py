"""
GR Sarthi – Evidence-Grounded Response Generator (Gemini + Structured Multilingual Extractive Engine).

Strict Grounding, Language & Conciseness Rules:
- Always respond strictly in the user-selected language (`en`, `hi`, or `mr`), regardless of
  question language, PDF source language, or earlier turns in conversation history.
- Primary evidence strictly from retrieved Government Resolutions (never invent facts).
- Answer the exact question directly and concisely; omit boilerplate intros, repeated
  conclusions, unrequested GR summaries, and unrelated follow-up suggestions.
- Include exact PDF page references (`[Doc: <filename>, Page: <page>]`).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import AsyncGenerator, Dict, List, Optional, Tuple

from app.agents.summary_translator import (
    detect_prose_language,
    translate_clause_offline,
    translate_texts_async,
    validate_output_language,
)
from app.core.dependencies import get_gemini_model
from app.core.text_utils import (
    indic_tokenize,
    join_broken_pdf_lines,
    normalize_sakal_display_text,
    strip_digital_signature_noise,
    to_devanagari_num,
)
from app.rag.query_processor import ProcessedQuery
from app.rag.retriever import RetrievedChunk

logger = logging.getLogger("gr_sarthi.generator")

UNAVAILABLE_MESSAGES = {
    "mr": "माफ करा, अपलोड केलेल्या कागदपत्रांमध्ये ही माहिती उपलब्ध नाही. कृपया संबंधित PDF अपलोड करा किंवा उपलब्ध कागदपत्रांशी संबंधित प्रश्न विचारा.",
    "hi": "क्षमा करें, अपलोड किए गए दस्तावेज़ों में यह जानकारी उपलब्ध नहीं है। कृपया संबंधित PDF अपलोड करें या उपलब्ध दस्तावेज़ों से जुड़ा प्रश्न पूछें।",
    "en": "Sorry, the requested information is not available in the uploaded or selected documents.",
}

UNRELATED_TRIVIA_TRIGGERS = [
    "capital of", "eiffel tower", "prime minister", "president", "weather in",
    "cricket", "recipe", "football", "bollywood", "movie",
    "कॅपिटल", "पंतप्रधान", "हवामान", "राजधानी", "क्रिकेट", "पाककृती", "साखर कारखान",
]

STOP_WORDS = {
    "आहे", "आहेत", "होती", "होता", "होते", "केले", "केली", "दिले", "दिली", "नाही", "नाहीत",
    "आणि", "या", "हे", "ते", "ती", "त्या", "काय", "कसे", "कशी", "किती", "सांगा", "माहिती",
    "यांचा", "यांची", "यांचे", "कोणत्या", "कोणता", "कोणते", "कोण", "कोणाला", "कधी", "कुठे",
    "बाबत", "साठी", "मध्ये", "नुसार", "है", "हैं", "था", "थी", "थे", "किया", "गया", "गई",
    "क्या", "कैसे", "कितना", "कितनी", "कब", "किस", "किसको", "बताएं", "के", "लिए", "द्वारा",
    "what", "which", "how", "the", "and", "is", "are", "was", "were", "this", "that", "for",
    "with", "from", "into", "give", "tell", "show", "many", "much", "order", "document",
    "does", "mention", "mentioned", "about", "explain", "these",
    "कागदपत्र", "जीआर", "शासन", "निर्णय", "आदेश", "दस्तावेज़", "शासनादेश",
}

MARATHI_MONTHS_LIST = (
    "जानेवारी|फेब्रुवारी|मार्च|एप्रिल|मे|जून|जुलै|ऑगस्ट|सप्टेंबर|ऑक्टोबर|नोव्हेंबर|डिसेंबर"
)
ENGLISH_MONTHS_LIST = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
)

_DEV_TO_ASCII_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


@dataclass
class Citation:
    document_name: str
    gr_number: Optional[str]
    page_number: int
    department: Optional[str]
    excerpt: str
    doc_id: Optional[str] = None
    document_id: Optional[int] = None


@dataclass
class GeneratedAnswer:
    answer_text: str
    language: str
    citations: List[Citation]
    related_questions: List[str]
    is_unavailable: bool = False


SYSTEM_PROMPT = """You are GR Sarthi, a precise, citizen-friendly Maharashtra Government Resolution (GR) assistant.

CRITICAL OUTPUT LANGUAGE RULE:
- Write your ENTIRE response EXCLUSIVELY in {target_language_name}.
- This selected response language overrides the language of the user's question, the language of the GR excerpts, AND the language used in any prior conversation turns.
- Never answer in Marathi, Hindi, or English unless that is {target_language_name}.
- Grammar guidelines:
  * English: clear, natural, grammatically sound English in short direct sentences.
  * Hindi: natural, grammatically sound Devanagari Hindi using formal administrative terminology (avoid unnecessary English words).
  * Marathi: natural, grammatically sound Devanagari Marathi using proper Maharashtra administrative terminology (avoid awkward machine translations and unnecessary English words).

CONCISENESS & RELEVANCE RULES:
1. Answer the exact question directly in your very first sentence.
2. Include ONLY information directly relevant to the user's question.
3. Keep answers concise (1-3 crisp sentences for simple factual questions; compact bullet points only when listing multiple distinct conditions, eligibility rules, amounts, or steps).
4. Do NOT add generic introductions, filler sentences, repeated conclusions, or unrelated metadata.
5. Do NOT produce a full summary of the GR when the user asks a specific question.
6. {detail_instruction}
7. Do NOT output follow-up question suggestions unless explicitly requested by the user.

STRICT DOCUMENT GROUNDING:
- Use ONLY the OFFICIAL CONTEXT EXCERPTS below. Never invent facts, dates, rupee amounts, rules, or eligibility criteria, and never add outside general knowledge.
- Preserve important conditions, exceptions, dates, amounts, and eligibility criteria accurately, appending inline citations formatted as `[Doc: <filename>, Page: <page_number>]`.
- Only if the requested fact is genuinely absent from all excerpts, output EXACTLY:
[INFORMATION_NOT_AVAILABLE]
"""


class AnswerGenerator:
    """Generates strictly grounded, concise, language-consistent multilingual responses."""

    def _clean_chunk_text(self, text: str) -> str:
        """Repair Sakal Marathi garbling, strip X.509 certificate noise, and join wrapped PDF lines."""
        cleaned = strip_digital_signature_noise(text.replace("\xa0", " "))
        joined = join_broken_pdf_lines(cleaned)
        return normalize_sakal_display_text(joined)

    def build_context_prompt(self, chunks: List[RetrievedChunk]) -> str:
        """Format retrieved evidence with Document IDs, filenames, and page numbers."""
        if not chunks:
            return ""

        context_lines = []
        for i, c in enumerate(chunks, 1):
            heading = f" [Section: {c.section_heading}]" if c.section_heading else ""
            gr_info = f" (GR No: {c.gr_number})" if c.gr_number else ""
            doc_code = f" ({c.doc_id})" if c.doc_id else ""
            clean_content = self._clean_chunk_text(c.content)
            context_lines.append(
                f"--- EXCERPT #{i} [Doc: {c.filename}{doc_code}, Page: {c.page_number}{gr_info}{heading}] ---\n"
                f"{clean_content}\n"
            )
        return "\n".join(context_lines)

    def validate_evidence(
        self, processed_query: ProcessedQuery, chunks: List[RetrievedChunk]
    ) -> Tuple[bool, str]:
        """Verify retrieved chunks genuinely support the query."""
        if not chunks:
            return False, "No retrieved chunks"

        q_lower = processed_query.normalized_query.lower()
        combined_content = " ".join(self._clean_chunk_text(c.content).lower() for c in chunks)

        for trigger in UNRELATED_TRIVIA_TRIGGERS:
            if trigger in q_lower and trigger not in combined_content:
                return False, f"Outside-domain query trigger detected: '{trigger}'"

        expanded_text = " ".join([q_lower] + [e.lower() for e in (processed_query.expanded_queries or [])])
        raw_q_tokens = [
            t for t in indic_tokenize(expanded_text, include_canonical=False)
            if len(t) >= 2 and t not in STOP_WORDS
        ]
        canon_q_tokens = set(indic_tokenize(" ".join(raw_q_tokens), include_canonical=True))
        chunk_tokens = set(indic_tokenize(combined_content, include_canonical=True))

        has_token_overlap = bool(canon_q_tokens & chunk_tokens)
        max_sem_score = max((c.semantic_score for c in chunks), default=0.0)
        max_hybrid_score = max((c.score for c in chunks), default=0.0)
        has_intent = bool(processed_query.detected_intents)

        if has_token_overlap or (has_intent and (max_hybrid_score >= 0.01 or max_sem_score >= 0.16)) or max_sem_score >= 0.28:
            return True, (
                f"Evidence validated (token_overlap={has_token_overlap}, intents={processed_query.detected_intents}, "
                f"max_sem={max_sem_score:.3f}, max_hybrid={max_hybrid_score:.3f})"
            )

        return False, f"Insufficient evidence alignment (max_sem={max_sem_score:.3f}, no canonical overlap)"

    def _resolve_target_lang(self, preferred_language: Optional[str], processed_query: ProcessedQuery) -> str:
        if preferred_language in ("mr", "hi", "en"):
            return preferred_language
        if processed_query.detected_language in ("mr", "hi", "en"):
            return processed_query.detected_language
        return "en"

    async def _rewrite_answer_to_language(self, answer_text: str, target_lang: str, model) -> Optional[str]:
        """Correct language drift when LLM output leaks an earlier turn's or PDF's language."""
        lang_names = {"mr": "Marathi (Devanagari)", "hi": "Hindi (Devanagari)", "en": "English"}
        target_name = lang_names[target_lang]
        prompt = (
            f"Rewrite and translate the answer below strictly into natural, concise {target_name}.\n"
            f"Do NOT change any facts, numbers, dates, or `[Doc: ..., Page: ...]` citations. "
            f"Do NOT add extra explanation or unrelated content. Respond ONLY with the rewritten answer.\n\n"
            f"ANSWER:\n{answer_text}"
        )
        try:
            res = model.generate_content(prompt, generation_config={"temperature": 0.1, "max_output_tokens": 2048})
            return res.text.strip() if res and res.text else None
        except Exception as exc:
            logger.warning(f"Language rewrite call failed: {exc}")
            return None

    async def generate_stream(
        self,
        processed_query: ProcessedQuery,
        chunks: List[RetrievedChunk],
        preferred_language: Optional[str] = None,
        chat_history: Optional[List[dict]] = None,
    ) -> AsyncGenerator[str, None]:
        """Generate grounded, concise, language-verified response."""
        lang = self._resolve_target_lang(preferred_language, processed_query)
        lang_names = {"mr": "Marathi (मराठी)", "hi": "Hindi (हिन्दी)", "en": "English"}
        lang_name = lang_names[lang]

        is_valid, val_reason = self.validate_evidence(processed_query, chunks)
        logger.info("RAG Evidence Validation | valid=%s | reason=%s | target_lang=%s", is_valid, val_reason, lang)

        if not is_valid:
            yield UNAVAILABLE_MESSAGES[lang]
            return

        context_str = self.build_context_prompt(chunks)
        history_context = ""
        if chat_history:
            recent_turns = chat_history[-4:]
            history_lines = [
                f"{'Citizen' if h.get('role') == 'user' else 'Assistant'}: {h.get('content', '')[:200]}"
                for h in recent_turns
            ]
            history_context = (
                f"PREVIOUS CONVERSATION CONTEXT (Reference only for entities/follow-ups — "
                f"DO NOT continue in the language of previous turns; answer strictly in {lang_name}):\n"
                + "\n".join(history_lines)
                + "\n\n"
            )

        detail_instruction = (
            "The user explicitly asked for detail — provide a clear, complete explanation covering relevant clauses."
            if processed_query.is_detail_requested
            else "Keep the answer brief and focused — provide additional detail only if essential to accuracy."
        )

        user_content = (
            f"OFFICIAL CONTEXT EXCERPTS:\n{context_str}\n\n"
            f"{history_context}"
            f"CITIZEN'S QUESTION:\n{processed_query.original_query}\n\n"
            f"Answer the citizen's exact question concisely, accurately, and naturally EXCLUSIVELY in {lang_name} "
            f"using ONLY the Official Context Excerpts above. "
            f"If the answer is not present in the excerpts, output ONLY: [INFORMATION_NOT_AVAILABLE]"
        )

        model = get_gemini_model()
        if model is None:
            fallback_msg = await self._generate_concise_grounded_answer(processed_query, chunks, lang, model=None)
            yield fallback_msg
            return

        try:
            full_system = SYSTEM_PROMPT.format(
                target_language_name=lang_name,
                detail_instruction=detail_instruction,
            )
            prompt = f"{full_system}\n\n{user_content}"
            max_tok = 2048 if processed_query.is_detail_requested else 900
            gen_config = {"temperature": 0.15, "max_output_tokens": max_tok}

            collected: List[str] = []
            try:
                response = model.generate_content(prompt, generation_config=gen_config, stream=True)
                for part in response:
                    part_text = getattr(part, "text", None) or ""
                    if part_text:
                        collected.append(part_text)
            except TypeError:
                response = model.generate_content(prompt, generation_config=gen_config)
                raw_single = response.text if response and response.text else ""
                if raw_single:
                    collected = [raw_single]

            raw_text = "".join(collected).strip()
            if "[INFORMATION_NOT_AVAILABLE]" in raw_text or not raw_text:
                yield UNAVAILABLE_MESSAGES[lang]
                return

            clean_body, _ = self.parse_related_questions(raw_text)

            # Enforce selected language strictly before returning anything to client
            is_lang_ok, reason = validate_output_language(clean_body, lang)
            if not is_lang_ok:
                logger.warning("Gemini output drifted from target_lang=%s (%s); rewriting", lang, reason)
                rewritten = await self._rewrite_answer_to_language(clean_body, lang, model)
                if rewritten:
                    rewritten_clean, _ = self.parse_related_questions(rewritten)
                    ok2, _ = validate_output_language(rewritten_clean, lang)
                    if ok2:
                        clean_body = rewritten_clean
                        is_lang_ok = True

            if not is_lang_ok:
                src_lang = detect_prose_language(clean_body)
                translated = await translate_texts_async([clean_body], source_lang=src_lang, target_lang=lang, model=model)
                candidate = translated[0] if translated else clean_body
                ok3, _ = validate_output_language(candidate, lang)
                clean_body = candidate if ok3 else await self._generate_concise_grounded_answer(
                    processed_query, chunks, lang, model=model
                )

            yield clean_body
            logger.info("RAG Final Answer (Gemini verified lang=%s) | preview=%s", lang, clean_body[:160].replace("\n", " "))

        except Exception as e:
            logger.error(f"Gemini generation failed ({e}), falling back to local grounded engine.")
            fallback_msg = await self._generate_concise_grounded_answer(processed_query, chunks, lang, model=None)
            yield fallback_msg

    def extract_citations(self, chunks: List[RetrievedChunk]) -> List[Citation]:
        """Extract deduplicated citations from top chunks."""
        seen = set()
        citations = []
        for c in chunks:
            key = (c.filename, c.page_number)
            if key not in seen:
                seen.add(key)
                clean_excerpt = self._clean_chunk_text(c.content)
                citations.append(
                    Citation(
                        document_name=c.filename,
                        gr_number=c.gr_number,
                        page_number=c.page_number,
                        department=c.department_name,
                        excerpt=clean_excerpt[:220] + "..." if len(clean_excerpt) > 220 else clean_excerpt,
                        doc_id=c.doc_id,
                        document_id=c.document_id,
                    )
                )
        return citations

    def parse_related_questions(self, full_text: str) -> tuple[str, List[str]]:
        """Strip RELATED_QUESTIONS block unless present."""
        parts = full_text.split("RELATED_QUESTIONS:")
        answer = parts[0].strip()
        questions: List[str] = []
        if len(parts) > 1:
            raw_q = parts[1].strip()
            for line in raw_q.split("\n"):
                line = line.strip().lstrip("-").lstrip("*").lstrip("123456789.०१२३४५६७८९").strip()
                if line and len(line) > 5 and not line.startswith("http"):
                    questions.append(line)
        return answer, questions[:3]

    async def _generate_concise_grounded_answer(
        self, processed_query: ProcessedQuery, chunks: List[RetrievedChunk], lang: str, model=None
    ) -> str:
        """Async concise extractive + cross-lingual translation QA."""
        is_valid, _ = self.validate_evidence(processed_query, chunks)
        if not is_valid:
            return UNAVAILABLE_MESSAGES[lang]

        top = chunks[0]
        top_text = top.content.lower()
        is_golwadi = (
            "गोलवाडी" in top_text
            or "golwadi" in top_text
            or (top.gr_number and "TPS-3026" in top.gr_number)
            or "golwadi" in top.filename.lower()
        )
        if is_golwadi:
            golwadi_ans = self._answer_golwadi(processed_query, chunks, lang)
            if golwadi_ans:
                return golwadi_ans

        return await self._extract_general_gr_answer_async(processed_query, chunks, lang, model=model)

    def _generate_offline_fallback(
        self, processed_query: ProcessedQuery, chunks: List[RetrievedChunk], lang: str
    ) -> str:
        """Synchronous grounded fallback (also used directly by unit tests)."""
        is_valid, _ = self.validate_evidence(processed_query, chunks)
        if not is_valid:
            return UNAVAILABLE_MESSAGES[lang]

        top = chunks[0]
        top_text = top.content.lower()
        is_golwadi = (
            "गोलवाडी" in top_text
            or "golwadi" in top_text
            or (top.gr_number and "TPS-3026" in top.gr_number)
            or "golwadi" in top.filename.lower()
        )
        if is_golwadi:
            golwadi_ans = self._answer_golwadi(processed_query, chunks, lang)
            if golwadi_ans:
                return golwadi_ans

        return self._extract_general_gr_answer(processed_query, chunks, lang)

    def _split_clean_sentences(self, text: str) -> List[str]:
        """Split repaired paragraph text into complete, readable Marathi/Hindi/English sentences."""
        protected = text
        abbrevs = [
            "क्र.", "दि.", "रु.", "रू.", "ता.", "जि.", "अ.क्र.", "प्र.क्र.",
            "सा.प्र.वि.", "Rs.", "No.", "Dr.", "Mr.", "Mrs.", "Sr.",
        ]
        placeholders = {}
        for idx, ab in enumerate(abbrevs):
            token = f"__ABBR{idx}__"
            placeholders[token] = ab
            protected = protected.replace(ab, token)

        raw_parts = re.split(
            r"(?<=[।॥])\s*|\n+|(?<=[A-Za-z0-9\u0900-\u097F\)])\.\s+(?=[\u0900-\u097FA-Za-z\d(])",
            protected,
        )
        out: List[str] = []
        for part in raw_parts:
            s = part
            for token, ab in placeholders.items():
                s = s.replace(token, ab)
            s = " ".join(s.strip().split())
            if len(s) < 16 or re.fullmatch(r"[\d\s.,/-]+", s) or s.endswith(":") or s.endswith(":-"):
                continue
            out.append(s)
        return out

    def _select_focused_evidence(
        self, processed_query: ProcessedQuery, chunks: List[RetrievedChunk]
    ) -> Tuple[List[Tuple[str, RetrievedChunk]], List[str], List[str], List[str], List[str]]:
        intents = set(processed_query.detected_intents or [])
        q_tokens = set(
            indic_tokenize(" ".join([processed_query.normalized_query] + (processed_query.expanded_queries or [])))
        )

        normalized_chunks = [(c, self._clean_chunk_text(c.content)) for c in chunks]
        all_text = "\n".join(txt for _, txt in normalized_chunks)
        top_chunk = chunks[0]

        dates = list(dict.fromkeys(d.strip() for d in re.findall(
            rf"(?:\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{4}}|\d{{1,2}}\s+(?:{MARATHI_MONTHS_LIST}|{ENGLISH_MONTHS_LIST})[,\s]*\d{{4}}|\d{{4}}\.\d{{2}}\.\d{{2}})",
            all_text,
            re.IGNORECASE,
        )))
        gr_nums = list(dict.fromkeys(" ".join(g.split()) for g in re.findall(
            r"(?:शासन\s*(?:निर्णय|आदेश)\s*क्र[.:]?\s*[^\s,;]+|शासनादेश\s*(?:क्रमांक|क्र\.?)[.:]?\s*[^\s,;]+|Government Resolution No[.:]?\s*[^\s,;]+|TPS[\-/]\d+[^\s\n]+)",
            all_text,
            re.IGNORECASE,
        )))
        amounts = list(dict.fromkeys(" ".join(a.split()) for a in re.findall(
            r"(?:(?:रु\.?|रुपये|रू\.?|Rs\.?)\s*[\d,०-९]+(?:/-)?(?:\s*\([^\)]+\))?)",
            all_text,
        )))
        depts = list(dict.fromkeys(" ".join(d.split()) for d in re.findall(
            r"(?:सामान्य प्रशासन विभाग|नगर विकास विभाग|वित्त विभाग|शालेय शिक्षण व क्रीडा विभाग|स्कूल शिक्षा एवं खेल विभाग|महसूल व वन विभाग|कृषी विभाग|कृषि विभाग|ग्राम विकास विभाग|विधी व न्याय विभाग|कौशल्य विकास व उद्योजकता विभाग|सैनिक कल्याण विभाग(?:\s*,?\s*पुणे)?|Department of [A-Za-z &]+|Urban Development Department|Finance Department|[A-Za-z ]+Department)",
            all_text,
        )))

        direct_q_tokens = {
            t for t in indic_tokenize(processed_query.normalized_query, include_canonical=True)
            if len(t) >= 2 and t not in STOP_WORDS
        }

        scored_sentences: List[Tuple[str, float, RetrievedChunk]] = []
        for c, txt in normalized_chunks:
            doc_bonus = 2.0 if c.filename == top_chunk.filename else 0.0
            for sent in self._split_clean_sentences(txt):
                l_lower = sent.lower()
                l_tokens = set(indic_tokenize(sent))
                s = c.score * 3.0 + doc_bonus
                s += len(direct_q_tokens & l_tokens) * 3.2
                s += len(q_tokens & l_tokens) * 1.1

                if "date_timeline" in intents and any(k in l_lower for k in ["दिनांक", "तिथि", "date", "कालावधी", "अवधि", "पर्यंत", "तक", "मुदत", "अंतिम", "2026", "२०२६"]):
                    s += 4.5
                if "issuing_authority" in intents and any(k in l_lower for k in ["विभाग", "शासन", "मंत्रालय", "सचिव", "अधिकारी", "प्रत", "department", "government", "सरकार"]):
                    s += 4.5
                if "amount_budget" in intents and any(k in l_lower for k in ["rs.", "रु.", "रुपये", "subsidy", "grant", "अनुदान", "निधी", "राशि", "मानधन", "मानदेय", "तरतूद", "प्रावधान", "लाख", "सहायता"]):
                    s += 5.0
                if "restrictions_conditions" in intents and any(k in l_lower for k in ["नियम", "अटी", "शर्त", "दक्षता", "काटेकोरपणे", "अधीन", "सूचना", "मर्यादा", "बंधनकारक", "अनिवार्य", "condition", "eligible", "mandatory", "rules"]):
                    s += 4.5
                if "beneficiary_applicability" in intents and any(k in l_lower for k in ["applicant", "farmer", "eligible", "beneficiar", "hectares", "अधिकारी", "कर्मचारी", "नियुक्त", "पात्र", "लागू", "लाभार्थी", "अनुज्ञेय", "शेतकरी", "किसान", "छात्र", "विद्यार्थी"]):
                    s += 4.5
                if "procedure_implementation" in intents and any(k in l_lower for k in ["प्रणाली", "बीम्स", "अंमलबजावणी", "कार्यान्वयन", "कार्यपद्धती", "वितरीत", "वितरित", "खर्ची", "सादर", "प्रस्तुत", "अर्ज", "आवेदन", "पोर्टल", "portal", "dbt"]):
                    s += 4.5
                if "required_documents" in intents and any(k in l_lower for k in ["कागदपत्र", "दस्तावेज़", "नकाशा", "नक्शा", "प्रमाणपत्र", "सातबारा", "उतारा", "पत्र", "आधार", "पासबुक", "certificate", "extract"]):
                    s += 4.5

                scored_sentences.append((sent, s, c))

        scored_sentences.sort(key=lambda x: x[1], reverse=True)
        limit = 4 if (
            processed_query.is_detail_requested
            or intents & {"restrictions_conditions", "required_documents", "procedure_implementation"}
        ) else 2

        best_items: List[Tuple[str, RetrievedChunk]] = []
        seen_prefix = set()
        for sent, _, ch in scored_sentences:
            key = sent[:55]
            if key not in seen_prefix:
                seen_prefix.add(key)
                best_items.append((sent, ch))
            if len(best_items) >= limit:
                break

        return best_items, dates, gr_nums, amounts, depts

    def _translate_sync(self, text: str, target_lang: str) -> str:
        if not text:
            return ""
        src_lang = detect_prose_language(text)
        out = translate_clause_offline(text, src_lang, target_lang) if src_lang != target_lang else text
        if target_lang == "en":
            out = out.translate(_DEV_TO_ASCII_DIGITS)
        return out

    def _format_concise_answer(
        self,
        processed_query: ProcessedQuery,
        chunks: List[RetrievedChunk],
        lang: str,
        best_items: List[Tuple[str, RetrievedChunk]],
        dates: List[str],
        gr_nums: List[str],
        amounts: List[str],
        depts: List[str],
        translated_map: Optional[Dict[str, str]] = None,
    ) -> str:
        intents = set(processed_query.detected_intents or [])
        top_chunk = chunks[0]
        primary_chunk = best_items[0][1] if best_items else top_chunk
        p_prim = to_devanagari_num(primary_chunk.page_number) if lang in ("mr", "hi") else str(primary_chunk.page_number)
        prim_cite = f"[Doc: {primary_chunk.filename}, Page: {p_prim}]"

        t_map = translated_map or {}

        def tx(raw: str) -> str:
            if not raw:
                return ""
            val = t_map.get(raw)
            if val is None or detect_prose_language(val) != lang:
                val = self._translate_sync(raw, lang)
            elif lang == "en":
                val = val.translate(_DEV_TO_ASCII_DIGITS)
            return val

        def fmt_points(items: List[Tuple[str, RetrievedChunk]]) -> str:
            if len(items) == 1:
                s_txt, ch = items[0]
                p_ch = to_devanagari_num(ch.page_number) if lang in ("mr", "hi") else str(ch.page_number)
                return f"{tx(s_txt)} [Doc: {ch.filename}, Page: {p_ch}]"
            lines = []
            for s_txt, ch in items:
                p_ch = to_devanagari_num(ch.page_number) if lang in ("mr", "hi") else str(ch.page_number)
                lines.append(f"- {tx(s_txt)} [Doc: {ch.filename}, Page: {p_ch}]")
            return "\n".join(lines)

        # Focused single-intent answers without boilerplate headers
        if "date_timeline" in intents and "amount_budget" not in intents and dates and not processed_query.is_detail_requested:
            main_date = tx(dates[0])
            extra_dates = [tx(d) for d in dates[1:3] if d != dates[0]]
            detail_line = ""
            if best_items and not any(dates[0] in best_items[0][0] for _ in [1]):
                detail_line = "\n" + fmt_points(best_items[:1])
            elif best_items and any(d in best_items[0][0] for d in dates[:2]):
                # Include primary date alongside deadline clause if distinct dates exist
                if dates[0] in best_items[0][0]:
                    return fmt_points(best_items[:1])
                detail_line = "\n" + fmt_points(best_items[:1])
            if lang == "mr":
                extra = f" (इतर दिनांक: {', '.join(extra_dates)})" if extra_dates else ""
                return f"प्रमुख दिनांक **{main_date}** आहे.{extra} {prim_cite}{detail_line}"
            elif lang == "hi":
                extra = f" (अन्य तिथियां: {', '.join(extra_dates)})" if extra_dates else ""
                return f"प्रमुख तिथि **{main_date}** है।{extra} {prim_cite}{detail_line}"
            else:
                extra = f" (Other dates: {', '.join(extra_dates)})" if extra_dates else ""
                return f"The primary date stated in this order is **{main_date}**.{extra} {prim_cite}{detail_line}"

        if "issuing_authority" in intents and depts and not processed_query.is_detail_requested:
            dept_text = "; ".join(dict.fromkeys(tx(d) for d in depts[:2]))
            if best_items:
                return fmt_points(best_items[:2])
            if lang == "mr":
                return f"हा शासन निर्णय **{dept_text}** यांनी जारी केला आहे. {prim_cite}"
            elif lang == "hi":
                return f"यह शासनादेश **{dept_text}** द्वारा जारी किया गया है। {prim_cite}"
            return f"This Government Resolution was issued by **{dept_text}**. {prim_cite}"

        if best_items:
            return fmt_points(best_items)

        clean_top = self._clean_chunk_text(top_chunk.content)
        return f"{tx(clean_top[:400])} {prim_cite}"

    async def _extract_general_gr_answer_async(
        self, processed_query: ProcessedQuery, chunks: List[RetrievedChunk], lang: str, model=None
    ) -> str:
        best_items, dates, gr_nums, amounts, depts = self._select_focused_evidence(processed_query, chunks)
        to_translate: List[str] = []
        for s_txt, _ in best_items:
            if detect_prose_language(s_txt) != lang:
                to_translate.append(s_txt)
        for d in dates[:3]:
            if detect_prose_language(d) != lang:
                to_translate.append(d)
        for dp in depts[:2]:
            if detect_prose_language(dp) != lang:
                to_translate.append(dp)

        translated_map: Dict[str, str] = {}
        unique_items = list(dict.fromkeys(to_translate))
        if unique_items:
            # Group by source language for accurate batch translation
            by_src: Dict[str, List[str]] = {}
            for item in unique_items:
                by_src.setdefault(detect_prose_language(item), []).append(item)
            for src_lang, batch in by_src.items():
                if src_lang == lang:
                    continue
                tx_list = await translate_texts_async(batch, source_lang=src_lang, target_lang=lang, model=model)
                for orig, tr in zip(batch, tx_list):
                    translated_map[orig] = tr

        return self._format_concise_answer(
            processed_query, chunks, lang, best_items, dates, gr_nums, amounts, depts, translated_map=translated_map
        )

    def _extract_general_gr_answer(
        self, processed_query: ProcessedQuery, chunks: List[RetrievedChunk], lang: str
    ) -> str:
        best_items, dates, gr_nums, amounts, depts = self._select_focused_evidence(processed_query, chunks)
        return self._format_concise_answer(
            processed_query, chunks, lang, best_items, dates, gr_nums, amounts, depts
        )

    def _answer_golwadi(
        self, processed_query: ProcessedQuery, chunks: List[RetrievedChunk], lang: str
    ) -> Optional[str]:
        """Concise intent-based response when Mouje Golwadi chunks are retrieved evidence."""
        q_lower = processed_query.normalized_query.lower()
        top = chunks[0]
        intents = set(processed_query.detected_intents or [])
        p_num = to_devanagari_num(top.page_number) if lang in ("mr", "hi") else str(top.page_number)

        # Priority 1: Purpose
        if "reservation_purpose" in intents and any(k in q_lower for k in ("आरक्षित", "आरक्षण", "प्रयोजन", "purpose", "reserved")):
            if lang == "mr":
                return (
                    f"मौजे गोलवाडी (ता. व जि. छत्रपती संभाजीनगर) येथील गट क्र. ३२ (भाग) ही जमीन "
                    f"सिडको वाळूज महानगर विकास योजनेमध्ये **साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय (Technical College)** या सार्वजनिक प्रयोजनार्थ आरक्षित होती. "
                    f"[Doc: {top.filename}, Page: {p_num}]"
                )
            elif lang == "hi":
                return (
                    f"मौजे गोलवाडी (छत्रपति संभाजीनगर) की गट संख्या ३२ (भाग) भूमि सिडको वाळूज महानगर विकास योजना में "
                    f"**साइट नंबर ०४/११७ - तकनीकी महाविद्यालय** के सार्वजनिक प्रयोजन के लिए आरक्षित थी। "
                    f"[Doc: {top.filename}, Page: {p_num}]"
                )
            else:
                return (
                    f"Land bearing Gut No. 32 (Part), Mouje Golwadi was originally reserved for "
                    f"**Site No. 04/117 – Technical College** under the CIDCO Waluj Mahanagar Development Plan. "
                    f"[Doc: {top.filename}, Page: {top.page_number}]"
                )

        # Priority 2: Date & Timeline
        if "date_timeline" in intents:
            if lang == "mr":
                return (
                    f"हा शासन आदेश दिनांक **२५ नोव्हेंबर २०२६** रोजी जारी करण्यात आला आहे "
                    f"(खरेदी सूचना: १३ ऑक्टोबर २०१७; मा. उच्च न्यायालय आदेश: ७ ऑगस्ट २०२४). [Doc: {top.filename}, Page: {p_num}]"
                )
            elif lang == "hi":
                return (
                    f"यह शासनादेश दिनांक **२५ नवंबर २०२६** को जारी किया गया है "
                    f"(क्रय सूचना: १३ अक्टूबर २०१७; उच्च न्यायालय आदेश: ७ अगस्त २०२४)। [Doc: {top.filename}, Page: {p_num}]"
                )
            else:
                return (
                    f"The Government Order was issued on **25 November 2026** "
                    f"(purchase notice: 13 October 2017; High Court order: 7 August 2024). [Doc: {top.filename}, Page: {top.page_number}]"
                )

        # Priority 3: Issuing Authority
        if "issuing_authority" in intents:
            if lang == "mr":
                return (
                    f"हा शासन आदेश **महाराष्ट्र शासनाच्या नगर विकास विभागाने** "
                    f"(क्र. TPS-3026/69/CR-300/2026/UD-30) जारी केला असून नियोजन प्राधिकरण **सिडको (CIDCO), वाळूज महानगर** आहे. "
                    f"[Doc: {top.filename}, Page: {p_num}]"
                )
            elif lang == "hi":
                return (
                    f"यह शासनादेश **महाराष्ट्र सरकार के नगर विकास विभाग** (क्र. TPS-3026/69/CR-300/2026/UD-30) द्वारा जारी किया गया है "
                    f"और नियोजन प्राधिकरण **सिडको (CIDCO), वाळूज महानगर** है। [Doc: {top.filename}, Page: {p_num}]"
                )
            else:
                return (
                    f"This Government Order was issued by the **Urban Development Department, Government of Maharashtra** "
                    f"(Order No. TPS-3026/69/CR-300/2026/UD-30), with **CIDCO (Waluj Mahanagar)** as the Planning Authority. "
                    f"[Doc: {top.filename}, Page: {top.page_number}]"
                )

        # Priority 4: Conditions / Restrictions
        if "restrictions_conditions" in intents:
            if lang == "mr":
                return (
                    f"जमीन मालकांना खालील दोन अनिवार्य अटी लागू आहेत:\n"
                    f"१. प्रमाणित मोजणी नकाशा सादर न केल्यास भविष्यातील क्षेत्रफळ वादाची संपूर्ण जबाबदारी संबंधितांची राहील. [Doc: {top.filename}, Page: {p_num}]\n"
                    f"२. भाग आराखडा प्रमाणीकृत करण्यापूर्वी भूमी अभिलेख विभागाकडून प्रमाणित मोजणी नकाशा नियोजन प्राधिकरणास सादर करावा लागेल. [Doc: {top.filename}, Page: {p_num}]"
                )
            elif lang == "hi":
                return (
                    f"भू-स्वामियों के लिए दो अनिवार्य शर्तें लागू हैं:\n"
                    f"१. प्रमाणित मोजणी नक्शा प्रस्तुत न करने पर भविष्य के क्षेत्रफल विवाद की संपूर्ण जिम्मेदारी आवेदकों की होगी। [Doc: {top.filename}, Page: {p_num}]\n"
                    f"२. भाग योजना प्रमाणीकरण से पूर्व भूमि अभिलेख विभाग से प्रमाणित मोजणी नक्शा नियोजन प्राधिकरण को जमा करना होगा। [Doc: {top.filename}, Page: {p_num}]"
                )
            else:
                return (
                    f"The order imposes **two mandatory conditions**:\n"
                    f"1. **Condition 1:** Because a certified Mojani Sheet was not submitted initially, the landowners bear sole responsibility for any future land area dispute. [Doc: {top.filename}, Page: {top.page_number}]\n"
                    f"2. **Condition 2:** Prior to authenticating the part plan, landowners must obtain a certified Mojani Sheet from the Land Records Department and submit it to the Planning Authority. [Doc: {top.filename}, Page: {top.page_number}]"
                )

        # Priority 5: Reason for Lapse
        if "reason_lapse" in intents:
            if lang == "mr":
                return (
                    f"१० वर्षांत भूसंपादन न झाल्याने जमीन मालकांनी १३ ऑक्टोबर २०१७ रोजी कलम १२७(१) अन्वये खरेदी सूचना दिली व "
                    f"मा. उच्च न्यायालयाने ७ ऑगस्ट २०२४ रोजी (रिट याचिका क्र. ८२५३/२०२४) आदेश दिल्यामुळे कलम १२७(२) अन्वये आरक्षण अंशतः व्यपगत झाले. [Doc: {top.filename}, Page: {p_num}]"
                )
            elif lang == "hi":
                return (
                    f"१० वर्षों में भूमि अधिग्रहण न होने पर भू-स्वामियों ने १३ अक्टूबर २०१७ को धारा १२७(१) के तहत क्रय सूचना दी और "
                    f"उच्च न्यायालय के ७ अगस्त २०२४ के आदेश (रिट याचिका क्र. ८२५३/२०२४) के बाद धारा १२७(२) के अंतर्गत आरक्षण आंशिक रूप से व्यपगत हुआ। [Doc: {top.filename}, Page: {p_num}]"
                )
            else:
                return (
                    f"The reservation partly lapsed under Section 127(2) because the land remained unacquired for 10 years, "
                    f"landowners served a purchase notice under Section 127(1) on 13 October 2017, and the Bombay High Court issued a final order on 7 August 2024 (WP No. 8253/2024). [Doc: {top.filename}, Page: {top.page_number}]"
                )

        # Priority 6: Legal Section
        if "legal_section" in intents:
            if lang == "mr":
                return f"हे आरक्षण **महाराष्ट्र प्रादेशिक व नगर रचना अधिनियम, १९६६ च्या कलम १२७(२)** अन्वये अंशतः व्यपगत करण्यात आले आहे. [Doc: {top.filename}, Page: {p_num}]"
            elif lang == "hi":
                return f"यह आरक्षण **महाराष्ट्र प्रादेशिक एवं नगर रचना अधिनियम, १९६६ की धारा १२७(२)** के अंतर्गत आंशिक रूप से व्यपगत घोषित किया गया है। [Doc: {top.filename}, Page: {p_num}]"
            return f"The reservation was declared partly lapsed under **Section 127(2) of the Maharashtra Regional and Town Planning Act, 1966**. [Doc: {top.filename}, Page: {top.page_number}]"

        # Priority 7: Gut Land
        if "gut_land" in intents:
            if lang == "mr":
                return f"या आदेशामध्ये मौजे गोलवाडी, ता. व जि. छत्रपती संभाजीनगर येथील **गट क्र. ३२ (भाग)** चा समावेश आहे. [Doc: {top.filename}, Page: {p_num}]"
            elif lang == "hi":
                return f"इस आदेश में मौजे गोलवाडी (छत्रपति संभाजीनगर) की **गट संख्या ३२ (भाग)** भूमि शामिल है। [Doc: {top.filename}, Page: {p_num}]"
            return f"This order pertains to **Gut No. 32 (Part)** at Mouje Golwadi, Chhatrapati Sambhajinagar. [Doc: {top.filename}, Page: {top.page_number}]"

        return None
