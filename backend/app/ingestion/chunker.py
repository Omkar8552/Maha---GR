"""
GR Sarthi – Text chunking with section awareness and page-number preservation.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import List, Optional

from app.core.config import settings
from app.ingestion.pdf_processor import PageContent


@dataclass
class TextChunk:
    """A chunk of text with metadata for indexing."""
    chunk_id: str
    content: str
    page_number: int
    chunk_index: int
    section_heading: Optional[str] = None
    language: Optional[str] = None


class DocumentChunker:
    """Split extracted PDF pages into indexable chunks."""

    def __init__(
        self,
        chunk_size: int = settings.chunk_size,
        chunk_overlap: int = settings.chunk_overlap,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_pages(self, pages: List[PageContent]) -> List[TextChunk]:
        """
        Convert a list of PageContent into overlapping TextChunks.
        Preserves page numbers and detects section headings.
        """
        chunks: List[TextChunk] = []
        chunk_index = 0

        for page in pages:
            if page.is_blank or not page.text.strip():
                continue

            # Split page into sections by headings
            sections = self._split_by_sections(page.text, page.headings)

            for heading, section_text in sections:
                section_text = section_text.strip()
                if not section_text:
                    continue

                # Detect language of this section
                lang = self._detect_section_language(section_text)

                # Split section into chunks
                section_chunks = self._split_text(section_text)

                for text_piece in section_chunks:
                    if len(text_piece.strip()) < 20:
                        continue
                    chunks.append(TextChunk(
                        chunk_id=str(uuid.uuid4()),
                        content=text_piece.strip(),
                        page_number=page.page_number,
                        chunk_index=chunk_index,
                        section_heading=heading,
                        language=lang,
                    ))
                    chunk_index += 1

        return chunks

    def _split_by_sections(self, text: str, headings: List[str]) -> List[tuple[Optional[str], str]]:
        """Split text by detected headings. Returns list of (heading, text) tuples."""
        if not headings:
            return [(None, text)]

        sections = []
        current_heading = None
        current_text_parts = []
        lines = text.split("\n")

        for line in lines:
            stripped = line.strip()
            # Check if this line matches a heading
            matched_heading = None
            for h in headings:
                if stripped and h and stripped.startswith(h[:min(20, len(h))]):
                    matched_heading = stripped
                    break

            if matched_heading:
                # Save previous section
                if current_text_parts:
                    sections.append((current_heading, "\n".join(current_text_parts)))
                current_heading = matched_heading
                current_text_parts = []
            else:
                current_text_parts.append(line)

        # Save last section
        if current_text_parts:
            sections.append((current_heading, "\n".join(current_text_parts)))

        return sections if sections else [(None, text)]

    def _split_text(self, text: str) -> List[str]:
        """
        Split text into chunks of approximately chunk_size characters
        with chunk_overlap overlap. Splits on paragraph/sentence boundaries.
        """
        if len(text) <= self.chunk_size:
            return [text]

        chunks = []
        # Split on paragraph boundaries first
        paragraphs = re.split(r"\n\s*\n", text)

        current_chunk = ""
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            # If adding this paragraph exceeds chunk_size, save current and start new
            if len(current_chunk) + len(para) + 1 > self.chunk_size and current_chunk:
                chunks.append(current_chunk)
                # Overlap: keep the last part of current chunk
                overlap_text = current_chunk[-self.chunk_overlap:] if len(current_chunk) > self.chunk_overlap else current_chunk
                current_chunk = overlap_text + "\n" + para
            else:
                current_chunk = current_chunk + "\n" + para if current_chunk else para

            # If a single paragraph is too long, split by sentences
            if len(current_chunk) > self.chunk_size * 2:
                sentence_chunks = self._split_by_sentences(current_chunk)
                if len(sentence_chunks) > 1:
                    for sc in sentence_chunks[:-1]:
                        chunks.append(sc)
                    current_chunk = sentence_chunks[-1]

        if current_chunk.strip():
            chunks.append(current_chunk)

        return chunks

    def _split_by_sentences(self, text: str) -> List[str]:
        """Split text by sentence boundaries (supports Devanagari danda ।)."""
        # Split on period, Devanagari danda, double danda, or numbered items
        sentences = re.split(r"(?<=[।॥.!?])\s+|(?<=\d\.)\s+", text)

        chunks = []
        current = ""
        for sent in sentences:
            if len(current) + len(sent) + 1 > self.chunk_size and current:
                chunks.append(current.strip())
                overlap = current[-self.chunk_overlap:] if len(current) > self.chunk_overlap else ""
                current = overlap + " " + sent
            else:
                current = current + " " + sent if current else sent

        if current.strip():
            chunks.append(current.strip())

        return chunks

    def _detect_section_language(self, text: str) -> str:
        """Quick language detection for a text section."""
        devanagari = sum(1 for c in text if "\u0900" <= c <= "\u097F")
        latin = sum(1 for c in text if "a" <= c.lower() <= "z")
        if devanagari > latin:
            return "mr"
        return "en"
