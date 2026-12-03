"""
GR Sarthi – PDF text extraction with OCR support for scanned Marathi documents.

Strategy:
1. Try PyMuPDF text extraction first
2. If page has < 50 chars of text, it's likely scanned → use OCR
3. Primary OCR: Gemini Vision (excellent for Devanagari)
4. Fallback OCR: Tesseract (if Gemini unavailable)
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import fitz  # PyMuPDF
from PIL import Image

from app.core.config import settings
from app.core.text_utils import (
    is_garbled_devanagari,
    join_broken_pdf_lines,
    normalize_sakal_display_text,
    strip_digital_signature_noise,
)

logger = logging.getLogger("gr_sarthi.pdf")

SCANNED_PAGE_THRESHOLD = 50  # chars below which a page is considered scanned


@dataclass
class PageContent:
    """Extracted content from a single PDF page."""
    page_number: int  # 1-indexed (matches actual PDF page)
    text: str
    is_scanned: bool = False
    is_blank: bool = False
    headings: List[str] = field(default_factory=list)
    tables: List[str] = field(default_factory=list)


@dataclass
class PDFExtractionResult:
    """Complete extraction result for a PDF document."""
    filename: str
    total_pages: int
    pages: List[PageContent]
    language: str = "mr"  # detected primary language
    has_scanned_pages: bool = False
    extraction_errors: List[str] = field(default_factory=list)


class PDFProcessor:
    """Extract text from PDF files with OCR support for scanned pages."""

    def __init__(self):
        self._gemini_model = None

    async def process_pdf(self, filepath: str) -> PDFExtractionResult:
        """
        Process a PDF file and extract text from all pages.
        Automatically detects scanned pages and applies OCR.
        """
        filepath = Path(filepath)
        if not filepath.exists():
            raise FileNotFoundError(f"PDF not found: {filepath}")

        doc = fitz.open(str(filepath))
        pages: List[PageContent] = []
        has_scanned = False
        errors: List[str] = []

        try:
            for page_idx in range(len(doc)):
                page_num = page_idx + 1  # 1-indexed
                try:
                    page_content = await self._extract_page(doc, page_idx, page_num)
                    if page_content.is_scanned:
                        has_scanned = True
                    pages.append(page_content)
                except Exception as e:
                    logger.error(f"Error extracting page {page_num}: {e}")
                    errors.append(f"Page {page_num}: {str(e)}")
                    pages.append(PageContent(
                        page_number=page_num,
                        text="",
                        is_blank=True,
                    ))
        finally:
            doc.close()

        # Detect primary language
        all_text = " ".join(p.text for p in pages if p.text)
        language = self._detect_language(all_text)

        return PDFExtractionResult(
            filename=filepath.name,
            total_pages=len(pages),
            pages=pages,
            language=language,
            has_scanned_pages=has_scanned,
            extraction_errors=errors,
        )

    async def _extract_page(self, doc: fitz.Document, page_idx: int, page_num: int) -> PageContent:
        """Extract text from a single page, using OCR if needed."""
        page = doc[page_idx]

        # Step 1: Try direct text extraction
        text = page.get_text("text").strip()
        headings = self._detect_headings(page)

        # Check embedded fonts for legacy Sakal Marathi encodings
        has_sakal_font = False
        try:
            page_fonts = page.get_fonts(full=True)
            has_sakal_font = any("sakal" in (f[3] or "").lower() for f in page_fonts)
        except Exception:
            pass

        # Step 2: Check if page is scanned (insufficient text) or has garbled legacy Devanagari font CMap
        is_scanned = len(text) < SCANNED_PAGE_THRESHOLD
        has_garbled_font = is_garbled_devanagari(text) or (has_sakal_font and len(text) >= SCANNED_PAGE_THRESHOLD and is_garbled_devanagari(text))

        if is_scanned or has_garbled_font:
            # Try OCR (if Gemini Vision or Tesseract is configured)
            ocr_text = await self._ocr_page(page, page_num)
            if ocr_text and (len(ocr_text.strip()) > len(text) or has_garbled_font):
                text = ocr_text.strip()
                has_garbled_font = False
                is_scanned = False
            elif has_garbled_font:
                # Join wrapped lines first so multi-word Sakal repairs match across line breaks
                cleaned = strip_digital_signature_noise(text)
                joined = join_broken_pdf_lines(cleaned)
                text = normalize_sakal_display_text(joined)
                is_scanned = True
        else:
            cleaned = strip_digital_signature_noise(text)
            text = join_broken_pdf_lines(cleaned)
            if is_garbled_devanagari(text):
                text = normalize_sakal_display_text(text)

        # Step 3: Check if page is blank
        is_blank = len(text.strip()) < 10

        # Step 4: Try table extraction with pdfplumber for non-scanned pages
        tables = []
        if not is_scanned and not is_blank:
            tables = self._extract_tables_fallback(text)

        return PageContent(
            page_number=page_num,
            text=text,
            is_scanned=is_scanned,
            is_blank=is_blank,
            headings=headings,
            tables=tables,
        )

    def _detect_headings(self, page: fitz.Page) -> List[str]:
        """Detect headings by analyzing font sizes on the page."""
        headings = []
        try:
            blocks = page.get_text("dict")["blocks"]
            for block in blocks:
                if "lines" not in block:
                    continue
                for line in block["lines"]:
                    for span in line["spans"]:
                        # Headings typically have larger fonts or bold
                        if span["size"] > 12 or "Bold" in span.get("font", ""):
                            text = span["text"].strip()
                            if text and len(text) > 3:
                                headings.append(text)
        except Exception:
            pass
        return headings

    def _extract_tables_fallback(self, text: str) -> List[str]:
        """Simple table detection from text structure."""
        tables = []
        lines = text.split("\n")
        table_lines = []
        for line in lines:
            # Heuristic: lines with multiple pipe/tab separators might be table rows
            if line.count("|") >= 2 or line.count("\t") >= 2:
                table_lines.append(line)
            elif table_lines:
                if len(table_lines) >= 2:
                    tables.append("\n".join(table_lines))
                table_lines = []
        if len(table_lines) >= 2:
            tables.append("\n".join(table_lines))
        return tables

    async def _ocr_page(self, page: fitz.Page, page_num: int) -> Optional[str]:
        """OCR a scanned page using Gemini Vision or Tesseract."""
        provider = settings.ocr_provider.lower()

        # Render page to image
        pix = page.get_pixmap(dpi=200)
        img_bytes = pix.tobytes("png")
        pil_image = Image.open(io.BytesIO(img_bytes))

        if provider in ("gemini", "both"):
            text = await self._ocr_with_gemini(pil_image, page_num)
            if text:
                return text
            if provider == "gemini":
                logger.warning(f"Gemini OCR failed for page {page_num}")
                return None

        if provider in ("tesseract", "both"):
            return self._ocr_with_tesseract(pil_image, page_num)

        return None

    async def _ocr_with_gemini(self, image: Image.Image, page_num: int) -> Optional[str]:
        """Use Gemini Vision for OCR – excellent for Devanagari text."""
        try:
            import google.generativeai as genai
            from app.core.dependencies import get_gemini_model

            model = get_gemini_model()
            if model is None:
                return None

            prompt = (
                "Extract ALL text from this scanned government document page. "
                "This is a Maharashtra Government Order that may contain Marathi (Devanagari) "
                "and English text. Requirements:\n"
                "1. Preserve ALL text exactly as it appears including Marathi Unicode characters\n"
                "2. Maintain paragraph structure and numbered points\n"
                "3. Preserve government order numbers, dates, section references, and legal terms\n"
                "4. Extract table content in a structured format\n"
                "5. Identify headings and section titles\n"
                "6. Skip stamps, seals, and signatures – just note [SIGNATURE] or [SEAL]\n"
                "7. If text is unclear, mark it as [UNCLEAR: possible text]\n"
                "8. Do NOT translate – keep original language\n"
                "Output only the extracted text, nothing else."
            )

            response = model.generate_content([prompt, image])
            if response and response.text:
                logger.info(f"Gemini OCR successful for page {page_num}: {len(response.text)} chars")
                return response.text
        except Exception as e:
            logger.error(f"Gemini OCR error for page {page_num}: {e}")
        return None

    def _ocr_with_tesseract(self, image: Image.Image, page_num: int) -> Optional[str]:
        """Fallback OCR using Tesseract for Marathi, Hindi, and English."""
        try:
            import pytesseract
            if settings.tesseract_path:
                pytesseract.pytesseract.tesseract_cmd = settings.tesseract_path
            text = pytesseract.image_to_string(image, lang="mar+hin+eng")
            if text:
                logger.info(f"Tesseract OCR for page {page_num}: {len(text.strip())} chars")
                return text.strip()
        except ImportError:
            logger.warning("pytesseract not installed – Tesseract OCR unavailable")
        except Exception as e:
            logger.error(f"Tesseract OCR error for page {page_num}: {e}")
        return None

    def _detect_language(self, text: str) -> str:
        """Detect primary language of the document."""
        if not text:
            return "mr"
        try:
            from langdetect import detect
            lang = detect(text)
            lang_map = {"mr": "mr", "hi": "hi", "en": "en", "mar": "mr"}
            return lang_map.get(lang, "mr")
        except Exception:
            # Check for Devanagari characters
            devanagari_count = sum(1 for c in text if "\u0900" <= c <= "\u097F")
            if devanagari_count > len(text) * 0.1:
                return "mr"
            return "en"


# ── Process from text content (for seeding without actual PDF) ─────

def create_pages_from_text(
    text_content: str,
    filename: str,
    page_mapping: Optional[dict] = None,
) -> PDFExtractionResult:
    """
    Create a PDFExtractionResult from raw text content.
    Used for seeding the sample document without an actual PDF.
    page_mapping: dict mapping page numbers to text content.
    """
    if page_mapping:
        pages = []
        for page_num, text in sorted(page_mapping.items()):
            is_blank = len(text.strip()) < 10
            pages.append(PageContent(
                page_number=page_num,
                text=text,
                is_scanned=False,
                is_blank=is_blank,
            ))
    else:
        pages = [PageContent(page_number=1, text=text_content, is_scanned=False)]

    return PDFExtractionResult(
        filename=filename,
        total_pages=len(pages),
        pages=pages,
        has_scanned_pages=False,
    )
