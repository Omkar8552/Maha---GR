"""
GR Sarthi – Government Resolution metadata extraction.

Extracts GR numbers, dates, departments, and key legal references
from document text using regex patterns and Gemini as fallback.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import List, Optional

from app.core.text_utils import normalize_sakal_display_text, to_arabic_num

logger = logging.getLogger("gr_sarthi.metadata")

# ── Known Maharashtra Government Departments ────────────────────────

DEPARTMENTS = {
    "Urban Development": {"mr": "नगर विकास विभाग", "hi": "शहरी विकास विभाग"},
    "Revenue": {"mr": "महसूल विभाग", "hi": "राजस्व विभाग"},
    "Education": {"mr": "शिक्षण विभाग", "hi": "शिक्षा विभाग"},
    "Home": {"mr": "गृह विभाग", "hi": "गृह विभाग"},
    "Finance": {"mr": "वित्त विभाग", "hi": "वित्त विभाग"},
    "Agriculture": {"mr": "कृषी विभाग", "hi": "कृषि विभाग"},
    "Public Works": {"mr": "सार्वजनिक बांधकाम विभाग", "hi": "लोक निर्माण विभाग"},
    "Water Supply": {"mr": "पाणी पुरवठा विभाग", "hi": "जल आपूर्ति विभाग"},
    "Health": {"mr": "सार्वजनिक आरोग्य विभाग", "hi": "स्वास्थ्य विभाग"},
    "Social Justice": {"mr": "सामाजिक न्याय विभाग", "hi": "सामाजिक न्याय विभाग"},
    "Tribal Development": {"mr": "आदिवासी विकास विभाग", "hi": "जनजातीय विकास विभाग"},
    "Industries": {"mr": "उद्योग विभाग", "hi": "उद्योग विभाग"},
    "Women and Child Development": {"mr": "महिला व बाल विकास विभाग", "hi": "महिला एवं बाल विकास विभाग"},
    "Rural Development": {"mr": "ग्रामविकास विभाग", "hi": "ग्रामीण विकास विभाग"},
    "Food and Civil Supplies": {"mr": "अन्न व नागरी पुरवठा विभाग", "hi": "खाद्य एवं नागरिक आपूर्ति विभाग"},
    "General Administration": {"mr": "सामान्य प्रशासन विभाग", "hi": "सामान्य प्रशासन विभाग"},
    "Law and Judiciary": {"mr": "विधि व न्याय विभाग", "hi": "विधि एवं न्याय विभाग"},
    "Planning": {"mr": "नियोजन विभाग", "hi": "योजना विभाग"},
    "Environment": {"mr": "पर्यावरण विभाग", "hi": "पर्यावरण विभाग"},
    "Higher and Technical Education": {"mr": "उच्च व तंत्रशिक्षण विभाग", "hi": "उच्च एवं तकनीकी शिक्षा विभाग"},
    "School Education and Sports": {"mr": "शालेय शिक्षण व क्रीडा विभाग", "hi": "स्कूल शिक्षा और खेल विभाग"},
    "Skill Development and Entrepreneurship": {"mr": "कौशल्य विकास व उद्योजकता विभाग", "hi": "कौशल विकास एवं उद्यमिता विभाग"},
    "Co-operation, Marketing and Textiles": {"mr": "सहकार, पणन व वस्त्रोद्योग विभाग", "hi": "सहकारिता विभाग"},
    "Medical Education and Drugs": {"mr": "वैद्यकीय शिक्षण व औषधी द्रव्ये विभाग", "hi": "चिकित्सा शिक्षा विभाग"},
    "Housing": {"mr": "गृहनिर्माण विभाग", "hi": "आवास विभाग"},
    "Energy": {"mr": "ऊर्जा विभाग", "hi": "ऊर्जा विभाग"},
}

# ── Marathi month names ──────────────────────────────────────────────

MARATHI_MONTHS = {
    "जानेवारी": 1, "फेब्रुवारी": 2, "मार्च": 3, "एप्रिल": 4,
    "मे": 5, "जून": 6, "जुलै": 7, "ऑगस्ट": 8,
    "सप्टेंबर": 9, "ऑक्टोबर": 10, "नोव्हेंबर": 11, "डिसेंबर": 12,
}


@dataclass
class ExtractedMetadata:
    """Metadata extracted from a Government Resolution document."""
    gr_number: Optional[str] = None
    title: Optional[str] = None
    title_mr: Optional[str] = None
    department: Optional[str] = None
    department_mr: Optional[str] = None
    publication_date: Optional[date] = None
    description: Optional[str] = None
    language: str = "mr"


class MetadataExtractor:
    """Extract structured metadata from GR document text."""

    def extract(self, full_text: str, filename: str = "") -> ExtractedMetadata:
        """Extract metadata using regex patterns, with Gemini fallback."""
        clean_text = normalize_sakal_display_text(full_text)
        metadata = ExtractedMetadata()

        # Extract GR number
        metadata.gr_number = self._extract_gr_number(clean_text)

        # Extract date
        metadata.publication_date = self._extract_date(clean_text, filename)

        # Extract department
        dept_en, dept_mr = self._extract_department(clean_text)
        metadata.department = dept_en
        metadata.department_mr = dept_mr

        # Extract title
        metadata.title, metadata.title_mr = self._extract_title(clean_text)

        # Detect language
        metadata.language = self._detect_language(clean_text)

        # Build description
        metadata.description = self._build_description(metadata)

        return metadata

    async def extract_with_gemini(self, full_text: str, filename: str = "") -> ExtractedMetadata:
        """Use Gemini for structured metadata extraction when regex fails."""
        # First try regex
        metadata = self.extract(full_text, filename)

        # If we got the essential fields, return
        if metadata.gr_number and metadata.publication_date and metadata.department:
            return metadata

        # Use Gemini as fallback for missing fields
        try:
            from app.core.dependencies import get_gemini_model
            model = get_gemini_model()
            if not model:
                return metadata

            prompt = f"""Extract the following metadata from this Maharashtra Government Resolution text.
Return ONLY a JSON object with these fields (use null for missing):
{{
  "gr_number": "the government resolution/order number",
  "title": "title or subject in English",
  "title_mr": "title or subject in Marathi",
  "department": "department name in English",
  "department_mr": "department name in Marathi",
  "publication_date": "date in YYYY-MM-DD format",
  "description": "one-line description"
}}

Document text (first 3000 chars):
{full_text[:3000]}
"""
            response = model.generate_content(prompt)
            if response and response.text:
                import json
                # Try to parse JSON from response
                text = response.text.strip()
                # Remove markdown code blocks if present
                if text.startswith("```"):
                    text = re.sub(r"```\w*\n?", "", text).strip()
                data = json.loads(text)

                if not metadata.gr_number and data.get("gr_number"):
                    metadata.gr_number = data["gr_number"]
                if not metadata.publication_date and data.get("publication_date"):
                    try:
                        metadata.publication_date = date.fromisoformat(data["publication_date"])
                    except (ValueError, TypeError):
                        pass
                if not metadata.department and data.get("department"):
                    metadata.department = data["department"]
                if not metadata.department_mr and data.get("department_mr"):
                    metadata.department_mr = data["department_mr"]
                if not metadata.title and data.get("title"):
                    metadata.title = data["title"]
                if not metadata.title_mr and data.get("title_mr"):
                    metadata.title_mr = data["title_mr"]
                if not metadata.description and data.get("description"):
                    metadata.description = data["description"]

        except Exception as e:
            logger.warning(f"Gemini metadata extraction failed: {e}")

        return metadata

    def _extract_gr_number(self, text: str) -> Optional[str]:
        """Extract government resolution/order number (supports Devanagari + Latin codes)."""
        patterns = [
            # Pattern: TPS-3026/69/CR-300/2026/UD-30
            r"(TPS[\-/]\d+[\-/]\d+[\-/]CR[\-/]\d+[\-/]\d+[\-/][A-Z]+[\-/]\d+)",
            # Marathi GR number: शासन निर्णय/आदेश क्र./क्रमांक: संकीर्ण-2026/प्र.क्र.367/मासैक
            r"(?:शासन\s*(?:निर्णय|आदेश)\s*(?:क्र\.?|क्रमांक[.:]?)\s*[:\-]?\s*)([^\s,;]+)",
            # Generic: क्र.TPS-XXXX or क्रमांक: XXX/XXX/XXX
            r"(?:क्र\.|क्रमांक[.:]\s*|No\.?\s*)([^\s,;]*\d+[\-/][^\s,;]+)",
            # English: Government Resolution No. / Order No.
            r"(?:Government\s+(?:Resolution|Order)\s+No\.?\s*:?\s*)([^\s,;]+)",
            # Generic alphanumeric with slashes
            r"([A-Za-z]{2,5}[-/]\d{2,4}[-/]\d+[-/]CR[-/]\d+[-/]\d{4}[-/][A-Za-z]{2,4}[-/]\d+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                val = match.group(1).strip().strip(".,;:")
                if len(val) >= 3:
                    return val
        return None

    def _extract_date(self, text: str, filename: str = "") -> Optional[date]:
        """Extract publication date from text (with Devanagari digit support) or filename."""
        norm_text = to_arabic_num(text)
        # Try English date patterns: DD/MM/YYYY, DD-MM-YYYY, DD Month YYYY
        en_patterns = [
            (r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", "dmy"),
            (r"(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})", "dMy"),
            (r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})", "Mdy"),
        ]

        en_months = {
            "january": 1, "february": 2, "march": 3, "april": 4,
            "may": 5, "june": 6, "july": 7, "august": 8,
            "september": 9, "october": 10, "november": 11, "december": 12,
        }

        # Try Marathi date first near "दिनांक" if available, then anywhere
        for scope in (norm_text[:1500], norm_text):
            for mr_month, num in MARATHI_MONTHS.items():
                pattern = rf"(\d{{1,2}})\s*{mr_month}\s*[,]?\s*(\d{{4}})"
                match = re.search(pattern, scope)
                if match:
                    try:
                        d, y = int(match.group(1)), int(match.group(2))
                        if 1 <= d <= 31 and 1900 <= y <= 2100:
                            return date(y, num, d)
                    except ValueError:
                        continue

        for pattern, fmt in en_patterns:
            match = re.search(pattern, norm_text, re.IGNORECASE)
            if match:
                try:
                    if fmt == "dmy":
                        d, m, y = int(match.group(1)), int(match.group(2)), int(match.group(3))
                    elif fmt == "dMy":
                        d = int(match.group(1))
                        m = en_months[match.group(2).lower()]
                        y = int(match.group(3))
                    else:
                        m = en_months[match.group(1).lower()]
                        d = int(match.group(2))
                        y = int(match.group(3))
                    if 1 <= d <= 31 and 1 <= m <= 12 and 1900 <= y <= 2100:
                        return date(y, m, d)
                except (ValueError, KeyError):
                    continue

        # Try extracting from filename: Mouje-Golwadi-25-11-2026.pdf
        fn_match = re.search(r"(\d{1,2})-(\d{1,2})-(\d{4})", filename)
        if fn_match:
            try:
                d, m, y = int(fn_match.group(1)), int(fn_match.group(2)), int(fn_match.group(3))
                if 1 <= d <= 31 and 1 <= m <= 12:
                    return date(y, m, d)
            except ValueError:
                pass

        return None

    def _extract_department(self, text: str) -> tuple[Optional[str], Optional[str]]:
        """Extract issuing department name in English and Marathi (prioritizes GR header)."""
        for scope in (text[:1200], text):
            # Check Marathi department names
            for en_name, translations in DEPARTMENTS.items():
                if translations["mr"] in scope:
                    return en_name, translations["mr"]

            # Check English department names
            for en_name in DEPARTMENTS:
                pattern = re.compile(re.escape(en_name), re.IGNORECASE)
                if pattern.search(scope):
                    return en_name, DEPARTMENTS[en_name]["mr"]

        # Check for common department keywords
        dept_keywords = {
            "नगर विकास": "Urban Development",
            "शिक्षण": "Education",
            "महसूल": "Revenue",
            "गृह": "Home",
            "वित्त": "Finance",
            "कृषी": "Agriculture",
            "आरोग्य": "Health",
            "उद्योग": "Industries",
        }
        for scope in (text[:1200], text):
            for mr_key, en_name in dept_keywords.items():
                if mr_key in scope:
                    return en_name, DEPARTMENTS.get(en_name, {}).get("mr", mr_key)

        return None, None

    def _extract_title(self, text: str) -> tuple[Optional[str], Optional[str]]:
        """Extract document title/subject (supports 'विषय:' and standard MH GR header paragraph)."""
        mr_match = re.search(r"विषय\s*[:—-]\s*(.+?)(?:\n|$)", text)
        en_match = re.search(r"Subject\s*[:—-]\s*(.+?)(?:\n|$)", text, re.IGNORECASE)

        title_mr = mr_match.group(1).strip() if mr_match else None
        title_en = en_match.group(1).strip() if en_match else None

        # Standard Maharashtra GR PDFs place the subject paragraph at the very top before "महाराष्ट्र शासन"
        if not title_mr:
            header_split = re.split(r"महाराष्ट्र\s+शासन", text, maxsplit=1)
            if len(header_split) > 1:
                candidate = " ".join(header_split[0].strip().split())
                if 15 <= len(candidate) <= 400:
                    title_mr = candidate

        return title_en, title_mr

    def _detect_language(self, text: str) -> str:
        devanagari = sum(1 for c in text if "\u0900" <= c <= "\u097F")
        latin = sum(1 for c in text if "a" <= c.lower() <= "z")
        return "mr" if devanagari > latin else "en"

    def _build_description(self, metadata: ExtractedMetadata) -> str:
        parts = []
        if metadata.department:
            parts.append(f"Department: {metadata.department}")
        if metadata.gr_number:
            parts.append(f"GR No: {metadata.gr_number}")
        if metadata.publication_date:
            parts.append(f"Date: {metadata.publication_date.isoformat()}")
        return " | ".join(parts) if parts else ""
