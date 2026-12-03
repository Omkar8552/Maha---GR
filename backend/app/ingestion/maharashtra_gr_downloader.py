"""
GR Sarthi – Official Maharashtra Government Resolution Downloader & Ingestion Utility.
Source: https://gr.maharashtra.gov.in/1145/Government-Resolutions
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import urllib.parse
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Awaitable, Callable, Dict, List, Optional

import fitz
import httpx
from bs4 import BeautifulSoup
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import sanitize_filename
from app.database import crud
from app.ingestion.pipeline import IngestionPipeline

logger = logging.getLogger("gr_sarthi.downloader")

PORTAL_URL = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"
BASE_DOMAIN = "https://gr.maharashtra.gov.in"


@dataclass
class PortalGRItem:
    sr_no: int
    department: str
    title: str
    gr_code: str
    gr_date: str
    file_size_kb: str
    pdf_url: str
    language: str = "mr"
    is_indexed: bool = False
    doc_id: Optional[str] = None
    existing_status: Optional[str] = None


def _parse_gr_date(date_str: str) -> Optional[date]:
    if not date_str:
        return None
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _infer_language(pdf_url: str, title: str) -> str:
    low_url = (pdf_url or "").lower()
    if "/english/" in low_url:
        return "en"
    if "/hindi/" in low_url:
        return "hi"
    if "/marathi/" in low_url:
        return "mr"
    dev_chars = sum(1 for c in (title or "") if "\u0900" <= c <= "\u097F")
    latin_chars = sum(1 for c in (title or "") if "a" <= c.lower() <= "z")
    return "mr" if dev_chars >= latin_chars else "en"


class MaharashtraGRDownloader:
    """Automated utility for retrieving official Maharashtra Government Resolutions."""

    def __init__(self):
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
            "Accept-Language": "mr,en-US,en;q=0.9",
            "Referer": PORTAL_URL,
        }
        self.last_fetch_source: str = "live"
        self.last_fetch_error: Optional[str] = None

    async def _http_get_with_retry(
        self,
        url: str,
        timeout: float = 20.0,
        max_attempts: int = 3,
    ) -> httpx.Response:
        """Perform an async HTTP GET with exponential backoff for transient network failures."""
        last_exc: Optional[Exception] = None
        async with httpx.AsyncClient(
            headers=self.headers,
            follow_redirects=True,
            timeout=httpx.Timeout(timeout, connect=10.0),
        ) as client:
            for attempt in range(1, max_attempts + 1):
                try:
                    resp = await client.get(url)
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_attempts:
                        await asyncio.sleep(0.8 * attempt)
                        continue
                    resp.raise_for_status()
                    return resp
                except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError, httpx.HTTPStatusError) as exc:
                    last_exc = exc
                    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (400, 401, 403, 404):
                        raise
                    if attempt < max_attempts:
                        await asyncio.sleep(0.8 * attempt)
        assert last_exc is not None
        raise last_exc

    async def fetch_latest_grs(
        self,
        session: Optional[AsyncSession] = None,
        limit: int = 20,
        user_id: Optional[int] = None,
    ) -> List[PortalGRItem]:
        """
        Fetch and parse latest Government Resolutions from official portal.
        Cross-references with local database to mark truly indexed GRs.
        """
        items: List[PortalGRItem] = []
        self.last_fetch_error = None
        try:
            resp = await self._http_get_with_retry(PORTAL_URL, timeout=15.0, max_attempts=2)
            html = resp.text

            soup = BeautifulSoup(html, "html.parser")
            table = soup.find("table", {"id": "SitePH_dgvDocuments"})

            if not table:
                raise ValueError("Official GR portal table (SitePH_dgvDocuments) was not found in portal HTML.")

            rows = table.find_all("tr")[1:]  # Skip header
            for idx, r in enumerate(rows[:limit], start=1):
                cols = r.find_all("td")
                if len(cols) < 7:
                    continue

                dept = cols[1].get_text(strip=True)
                title = cols[2].get_text(strip=True)
                gr_code = cols[3].get_text(strip=True)
                gr_date = cols[4].get_text(strip=True)
                file_size = cols[5].get_text(strip=True)

                a_tag = cols[6].find("a", href=True)
                rel_href = a_tag["href"].strip() if a_tag else ""

                if rel_href.startswith("../"):
                    pdf_url = urllib.parse.urljoin(BASE_DOMAIN + "/1145/", rel_href)
                elif rel_href.startswith("/"):
                    pdf_url = BASE_DOMAIN + rel_href
                elif rel_href.startswith("http"):
                    pdf_url = rel_href
                else:
                    pdf_url = urllib.parse.urljoin(PORTAL_URL, rel_href) if rel_href else ""

                pdf_url = pdf_url.replace(" ", "%20")
                lang = _infer_language(pdf_url, title)

                items.append(
                    PortalGRItem(
                        sr_no=idx,
                        department=dept,
                        title=title,
                        gr_code=gr_code,
                        gr_date=gr_date,
                        file_size_kb=file_size,
                        pdf_url=pdf_url,
                        language=lang,
                    )
                )

            if not items:
                raise ValueError("Official portal returned 0 GR rows.")

            self.last_fetch_source = "live"
        except Exception as e:
            self.last_fetch_source = "offline_fallback"
            self.last_fetch_error = f"Could not reach live portal ({type(e).__name__}: {str(e)})"
            logger.warning(f"Live GR portal fetch unavailable ({e}). Exposing fallback list with warning.")
            items = self._get_fallback_gr_items()

        # Check indexing status against database (only mark is_indexed=True when genuinely indexed for this user!)
        if session:
            for item in items:
                existing = await self._find_existing_doc(session, item.gr_code, item.pdf_url, user_id=user_id)
                if existing:
                    item.doc_id = existing.doc_id
                    item.existing_status = existing.status
                    if existing.status == "indexed" and (existing.total_chunks or 0) > 0:
                        item.is_indexed = True

        return items

    async def _find_existing_doc(
        self,
        session: AsyncSession,
        gr_code: str,
        pdf_url: str = "",
        user_id: Optional[int] = None,
    ):
        """Find existing document by GR code, generated filename, or source URL (scoped by user_id)."""
        if gr_code:
            existing = await crud.get_document_by_id(session, gr_code, user_id=user_id)
            if existing:
                return existing
            safe_code = sanitize_filename(gr_code)
            fn_candidates = [f"MH-GR-{safe_code}.pdf"]
            if user_id is not None:
                fn_candidates.insert(0, f"MH-GR-u{user_id}-{safe_code}.pdf")
            for expected_fn in fn_candidates:
                existing = await crud.get_document_by_filename(session, expected_fn, user_id=user_id)
                if existing:
                    return existing
        if pdf_url:
            existing = await crud.get_document_by_source_url(session, pdf_url, user_id=user_id)
            if existing:
                return existing
        return None

    async def download_and_import(
        self,
        gr_item: PortalGRItem,
        session: AsyncSession,
        progress_cb: Optional[Callable[[str, str], Awaitable[None]]] = None,
        user_id: Optional[int] = None,
    ) -> Dict:
        """
        Download PDF from official website, validate PDF integrity & hash,
        extract text/OCR, store in SQLite, and index in FAISS + BM25.
        """
        async def notify(stage: str, msg: str):
            if progress_cb:
                await progress_cb(stage, msg)

        # 0. Validate URL
        if not gr_item.pdf_url or not gr_item.pdf_url.startswith(("http://", "https://")):
            return {
                "status": "error",
                "gr_code": gr_item.gr_code,
                "message": f"Invalid PDF URL for GR {gr_item.gr_code}: '{gr_item.pdf_url}'",
            }

        # 1. Duplicate check by GR Code / Filename / Source URL (only skip if genuinely indexed!)
        existing_doc = await self._find_existing_doc(session, gr_item.gr_code, gr_item.pdf_url, user_id=user_id)
        reuse_doc_id: Optional[str] = None
        if existing_doc:
            if existing_doc.status == "indexed" and (existing_doc.total_chunks or 0) > 0:
                return {
                    "status": "already_indexed",
                    "doc_id": existing_doc.doc_id,
                    "filename": existing_doc.filename,
                    "message": f"GR {gr_item.gr_code} is already indexed as {existing_doc.doc_id}.",
                }
            # Recover previously failed or incomplete record cleanly under the same DOC-ID
            reuse_doc_id = existing_doc.doc_id
            logger.info(f"Re-importing previously {existing_doc.status} GR {gr_item.gr_code} under {reuse_doc_id}")

        # 2. Download PDF with retries
        await notify("downloading", f"Downloading PDF for GR {gr_item.gr_code}...")
        upload_dir = Path(settings.pdf_upload_dir)
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_code = sanitize_filename(gr_item.gr_code or "portal_gr")
        user_prefix = f"u{user_id}-" if user_id is not None else ""
        sanitized_filename = f"MH-GR-{user_prefix}{safe_code}.pdf"
        target_path = upload_dir / sanitized_filename

        try:
            try:
                resp = await self._http_get_with_retry(gr_item.pdf_url, timeout=30.0, max_attempts=3)
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                return {
                    "status": "error",
                    "gr_code": gr_item.gr_code,
                    "message": f"Official portal returned HTTP {code} for PDF URL ({gr_item.pdf_url}). The file may be unavailable.",
                }
            except httpx.TimeoutException:
                return {
                    "status": "error",
                    "gr_code": gr_item.gr_code,
                    "message": f"Timed out downloading GR {gr_item.gr_code} after 3 attempts. Check network connectivity and retry.",
                }
            except Exception as exc:
                return {
                    "status": "error",
                    "gr_code": gr_item.gr_code,
                    "message": f"Network error while downloading GR {gr_item.gr_code}: {str(exc)}",
                }

            pdf_bytes = resp.content
            if not pdf_bytes or len(pdf_bytes) < 100:
                return {
                    "status": "error",
                    "gr_code": gr_item.gr_code,
                    "message": f"Downloaded file for GR {gr_item.gr_code} is empty or truncated ({len(pdf_bytes)} bytes).",
                }

            # 3. Validate PDF signature & structural readability with PyMuPDF
            await notify("validating", "Validating PDF signature and structure...")
            if not pdf_bytes[:16].lstrip().startswith(b"%PDF"):
                return {
                    "status": "error",
                    "gr_code": gr_item.gr_code,
                    "message": f"Official portal did not return a valid PDF for GR {gr_item.gr_code} (received non-PDF content).",
                }

            try:
                probe_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
                page_count = len(probe_doc)
                probe_doc.close()
                if page_count < 1:
                    raise ValueError("PDF contains 0 pages")
            except Exception as pdf_err:
                return {
                    "status": "error",
                    "gr_code": gr_item.gr_code,
                    "message": f"Downloaded PDF for GR {gr_item.gr_code} is malformed or corrupted: {str(pdf_err)}",
                }

            # 4. Check duplicate by SHA-256 content hash (per user)
            file_hash = hashlib.sha256(pdf_bytes).hexdigest()
            duplicate = await crud.get_document_by_hash(session, file_hash, user_id=user_id)
            if duplicate and duplicate.status == "indexed" and (duplicate.total_chunks or 0) > 0:
                return {
                    "status": "already_indexed",
                    "doc_id": duplicate.doc_id,
                    "filename": duplicate.filename,
                    "message": f"Identical PDF content is already indexed as {duplicate.doc_id} ({duplicate.filename}).",
                }
            if duplicate and not reuse_doc_id:
                reuse_doc_id = duplicate.doc_id

            with open(target_path, "wb") as f:
                f.write(pdf_bytes)

            # 5. Extract text, OCR if needed, chunk, embed, and index via IngestionPipeline
            await notify("indexing", "Extracting text, generating embeddings, and indexing into FAISS...")
            pipeline = IngestionPipeline()
            doc = await pipeline.ingest_pdf(
                filepath=str(target_path),
                original_filename=sanitized_filename,
                session=session,
                existing_doc_id=reuse_doc_id,
                force_reprocess=bool(reuse_doc_id),
                user_id=user_id,
            )

            # 6. Enrich & persist official portal metadata
            if gr_item.title:
                if gr_item.language == "mr" or any("\u0900" <= c <= "\u097F" for c in gr_item.title):
                    doc.title_mr = gr_item.title
                    if not doc.title or doc.title == sanitized_filename:
                        doc.title = gr_item.title
                else:
                    doc.title = gr_item.title
            if gr_item.gr_code:
                doc.gr_number = gr_item.gr_code
            if gr_item.pdf_url:
                doc.source_url = gr_item.pdf_url
            if gr_item.language:
                doc.language = gr_item.language
            parsed_date = _parse_gr_date(gr_item.gr_date)
            if parsed_date and not doc.publication_date:
                doc.publication_date = parsed_date
            if gr_item.department:
                dept = await crud.get_or_create_department(
                    session, name=gr_item.department, name_mr=gr_item.department
                )
                doc.department_id = dept.id

            await session.commit()
            await session.refresh(doc)

            # 7. Verify stored & indexed before reporting success
            if doc.status != "indexed" or (doc.total_chunks or 0) <= 0:
                return {
                    "status": "error",
                    "gr_code": gr_item.gr_code,
                    "doc_id": doc.doc_id,
                    "message": f"Document {doc.doc_id} was saved but failed vector indexing: {doc.error_message or '0 chunks created'}",
                }

            return {
                "status": "success",
                "doc_id": doc.doc_id,
                "filename": doc.filename,
                "title": doc.title_mr or doc.title,
                "department": gr_item.department,
                "total_pages": doc.total_pages,
                "total_chunks": doc.total_chunks,
                "message": f"GR {gr_item.gr_code} downloaded, verified, and indexed as {doc.doc_id}.",
            }

        except Exception as e:
            logger.error(f"Failed to download and ingest GR {gr_item.gr_code}: {e}", exc_info=True)
            return {
                "status": "error",
                "gr_code": gr_item.gr_code,
                "message": f"Failed to process GR {gr_item.gr_code}: {str(e)}",
            }

    def _get_fallback_gr_items(self) -> List[PortalGRItem]:
        """Verified official Government Resolutions for offline / fallback listing."""
        return [
            PortalGRItem(
                sr_no=1,
                department="कौशल्य विकास व उदयोजकता विभाग",
                title="श्री.एस.एम.चौहान, पूर्णवेळ शिक्षक, (सेवानिवृत्त) यांचे सेवानिवृत्ती वेतन व मृत्यु-नि-सेवा उपदानाची रक्कम मिळण्यास झालेल्या विलंबाच्या कालावधीतील व्याज अदा करणेबाबत.",
                gr_code="202611301209375503",
                gr_date="30-11-2026",
                file_size_kb="213",
                pdf_url="https://gr.maharashtra.gov.in/Site/Upload/Government%20Resolutions/Marathi/202611301209375503.pdf",
                language="mr",
            ),
            PortalGRItem(
                sr_no=2,
                department="नगर विकास विभाग",
                title="मौजे गोलवाडी, जि. छत्रपती संभाजीनगर येथील गट क्र. ३२ (भाग) मधील आरक्षण अंशतः व्यपगत करणेबाबत शासन आदेश.",
                gr_code="202611251642103002",
                gr_date="25-11-2026",
                file_size_kb="324",
                pdf_url="https://gr.maharashtra.gov.in/Site/Upload/Government%20Resolutions/Marathi/202611251642103002.pdf",
                language="mr",
            ),
            PortalGRItem(
                sr_no=3,
                department="शालेय शिक्षण व क्रीडा विभाग",
                title="राज्यातील स्थानिक स्वराज्य संस्थांच्या प्राथमिक व माध्यमिक शाळांमधील शिक्षकांच्या आंतरजिल्हा बदली धोरणाबाबत.",
                gr_code="202611281415204901",
                gr_date="28-11-2026",
                file_size_kb="452",
                pdf_url="https://gr.maharashtra.gov.in/Site/Upload/Government%20Resolutions/Marathi/202611281415204901.pdf",
                language="mr",
            ),
            PortalGRItem(
                sr_no=4,
                department="महसूल व वन विभाग",
                title="नैसर्गिक आपत्तीमुळे बाधित झालेल्या शेतकऱ्यांना विशेष मदत वाटप करण्याबाबत कार्यपद्धती.",
                gr_code="202611271105401904",
                gr_date="27-11-2026",
                file_size_kb="188",
                pdf_url="https://gr.maharashtra.gov.in/Site/Upload/Government%20Resolutions/Marathi/202611271105401904.pdf",
                language="mr",
            ),
        ]
