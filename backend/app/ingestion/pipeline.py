"""
GR Sarthi – Complete Ingestion Pipeline.

Orchestrates:
PDF validation -> Text/OCR Extraction -> Metadata Extraction ->
Chunking -> Vector Embedding -> FAISS Indexing -> Database Registration ->
Document Versioning -> BM25 refresh.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_faiss_index, rebuild_bm25_index
from app.core.security import compute_file_hash
from app.database import crud
from app.database.models import Document
from app.ingestion.chunker import DocumentChunker, TextChunk
from app.ingestion.embedder import MultilingualEmbedder
from app.ingestion.indexer import FAISSIndexer
from app.ingestion.metadata_extractor import MetadataExtractor
from app.ingestion.pdf_processor import PDFExtractionResult, PDFProcessor, create_pages_from_text

logger = logging.getLogger("gr_sarthi.pipeline")


class IngestionPipeline:
    """End-to-end PDF ingestion and indexing coordinator."""

    def __init__(self):
        self.pdf_processor = PDFProcessor()
        self.chunker = DocumentChunker()
        self.metadata_extractor = MetadataExtractor()
        self.embedder = MultilingualEmbedder()

    @staticmethod
    def _resolve_pdf_path(filepath: str, filename: str) -> Optional[Path]:
        """Resolve PDF path portably even if workspace directory was moved/renamed."""
        candidates = [
            Path(settings.pdf_upload_dir) / Path(filepath).name,
            Path(settings.pdf_upload_dir) / filename,
            Path(filepath),
        ]
        for cand in candidates:
            try:
                if cand.exists():
                    return cand
            except OSError:
                continue
        return None

    async def ingest_pdf(
        self,
        filepath: str,
        original_filename: str,
        session: AsyncSession,
        existing_doc_id: Optional[str] = None,
        force_reprocess: bool = False,
        user_id: Optional[int] = None,
    ) -> Document:
        """
        Execute full ingestion workflow for a given PDF file.
        Tracks granular processing stages, avoids per-user duplicates, and records versions.
        """
        path = self._resolve_pdf_path(filepath, original_filename)
        if not path:
            raise FileNotFoundError(f"File not found: {filepath}")

        with open(path, "rb") as f:
            file_bytes = f.read()
        file_hash = compute_file_hash(file_bytes)
        file_size = len(file_bytes)

        # 1. Duplicate / Update Check (scoped to user_id when provided)
        if not existing_doc_id and not force_reprocess:
            duplicate = await crud.get_document_by_hash(session, file_hash, user_id=user_id)
            if duplicate and duplicate.status == "indexed":
                logger.info(f"Duplicate upload detected: returning existing permanent {duplicate.doc_id}")
                return duplicate

            # Same filename with modified content -> version update under same permanent doc_id
            same_name_doc = await crud.get_document_by_filename(session, original_filename, user_id=user_id)
            if same_name_doc and same_name_doc.file_hash != file_hash:
                existing_doc_id = same_name_doc.doc_id

        # 2. Get or create Document record
        is_version_update = False
        if existing_doc_id:
            doc = await crud.get_document_by_id(session, existing_doc_id, user_id=user_id)
            if not doc:
                raise ValueError(f"Document {existing_doc_id} not found for re-indexing")

            if doc.file_hash and doc.file_hash != file_hash:
                is_version_update = True
                doc.current_version = (doc.current_version or 1) + 1

            # Clear old chunks and FAISS vectors cleanly before re-indexing
            old_chunks = await crud.get_chunks_by_document(session, doc.id)
            if old_chunks:
                faiss_idx: FAISSIndexer = get_faiss_index()
                faiss_idx.remove_by_chunk_uuids([c.chunk_id for c in old_chunks])
                await crud.delete_chunks_by_document(session, doc.id)

            doc.filepath = str(path)
            doc.file_hash = file_hash
            doc.file_size_bytes = file_size
            if user_id is not None and doc.user_id is None:
                doc.user_id = user_id
            doc.status = "processing"
            doc.processing_stage = "processing"
            doc.indexing_status = "in_progress"
            doc.error_message = None
            doc.updated_at = datetime.utcnow()
        else:
            doc = await crud.create_document(
                session,
                user_id=user_id,
                filename=original_filename,
                filepath=str(path),
                file_hash=file_hash,
                file_size_bytes=file_size,
                status="processing",
                processing_stage="processing",
                indexing_status="pending",
                current_version=1,
            )

        job = await crud.create_processing_job(session, doc.id)
        job.status = "processing"
        job.stage = "processing"
        job.started_at = datetime.utcnow()
        await session.commit()

        try:
            # Step 1: Text & OCR Extraction
            logger.info(f"[{doc.doc_id}] Extracting text/OCR from {original_filename}...")
            extraction: PDFExtractionResult = await self.pdf_processor.process_pdf(str(path))
            doc.ocr_required = bool(extraction.has_scanned_pages)
            doc.processing_stage = "ocr_required" if extraction.has_scanned_pages else "text_extracted"
            job.stage = doc.processing_stage
            job.progress = 0.35
            await session.commit()

            # Step 2: Metadata Extraction
            combined_text = "\n".join(p.text for p in extraction.pages if p.text)
            logger.info(f"[{doc.doc_id}] Extracting metadata ({len(combined_text)} chars)...")
            extracted_meta = await self.metadata_extractor.extract_with_gemini(combined_text, original_filename)

            dept_id = None
            if extracted_meta.department:
                dept = await crud.get_or_create_department(
                    session,
                    name=extracted_meta.department,
                    name_mr=extracted_meta.department_mr or "",
                )
                dept_id = dept.id

            job.progress = 0.50
            await session.commit()

            # Step 3: Semantic Chunking
            logger.info(f"[{doc.doc_id}] Chunking {extraction.total_pages} pages...")
            chunks: list[TextChunk] = self.chunker.chunk_pages(extraction.pages)
            if not chunks:
                raise ValueError(
                    "No readable text could be extracted from this PDF. "
                    "If this is a scanned document, OCR is required."
                )

            doc.processing_stage = "embedding_in_progress"
            doc.indexing_status = "in_progress"
            job.stage = "embedding_in_progress"
            job.progress = 0.65
            await session.commit()

            # Step 4: Multilingual Embedding
            logger.info(f"[{doc.doc_id}] Generating embeddings for {len(chunks)} chunks...")
            chunk_texts = [c.content for c in chunks]
            vectors = self.embedder.embed_texts(chunk_texts)

            job.progress = 0.85
            await session.commit()

            # Step 5: FAISS Vector Indexing
            faiss_idx: FAISSIndexer = get_faiss_index()
            chunk_uuids = [c.chunk_id for c in chunks]
            faiss_ids = faiss_idx.add_vectors(vectors, chunk_uuids)

            # Step 6: Store Document Chunks in SQLite
            db_chunk_dicts = []
            for c, f_id in zip(chunks, faiss_ids):
                db_chunk_dicts.append({
                    "chunk_id": c.chunk_id,
                    "document_id": doc.id,
                    "page_number": c.page_number,
                    "chunk_index": c.chunk_index,
                    "content": c.content,
                    "section_heading": c.section_heading,
                    "faiss_index_id": f_id,
                    "language": c.language,
                })
            await crud.create_chunks_batch(session, db_chunk_dicts)

            # Step 7: Record Document Version (explicit async query avoids lazy-load greenlet errors)
            from sqlalchemy import select as _sa_select
            from app.database.models import DocumentVersion as _DocVersion
            existing_ver = (
                await session.execute(
                    _sa_select(_DocVersion.id)
                    .where(_DocVersion.document_id == doc.id)
                    .limit(1)
                )
            ).scalar_one_or_none()
            if is_version_update or existing_ver is None:
                await crud.create_document_version(
                    session=session,
                    document_id=doc.id,
                    version_number=doc.current_version or 1,
                    file_hash=file_hash,
                    filepath=str(path),
                    file_size_bytes=file_size,
                    total_pages=extraction.total_pages,
                    changelog="Updated file re-indexed" if is_version_update else "Initial upload",
                )

            # Step 8: Update Document Status
            doc.gr_number = extracted_meta.gr_number or doc.gr_number
            doc.title = extracted_meta.title or original_filename
            doc.title_mr = extracted_meta.title_mr
            doc.department_id = dept_id or doc.department_id
            doc.publication_date = extracted_meta.publication_date or doc.publication_date
            doc.description = extracted_meta.description
            doc.language = extraction.language
            doc.total_pages = extraction.total_pages
            doc.total_chunks = len(chunks)
            doc.status = "indexed"
            doc.processing_stage = "indexed"
            doc.indexing_status = "indexed"
            doc.error_message = None
            doc.updated_at = datetime.utcnow()

            job.status = "completed"
            job.stage = "indexed"
            job.progress = 1.0
            job.completed_at = datetime.utcnow()
            await session.commit()

            # Step 9: Refresh BM25 Index
            await rebuild_bm25_index()

            logger.info(
                f"Successfully indexed {doc.doc_id} ({original_filename}): "
                f"{extraction.total_pages} pages, {len(chunks)} chunks, FAISS total={faiss_idx.total_vectors}"
            )
            return doc

        except Exception as e:
            logger.error(f"Ingestion failed for [{doc.doc_id}] {original_filename}: {e}", exc_info=True)
            doc.status = "failed"
            doc.processing_stage = "failed"
            doc.indexing_status = "failed"
            doc.error_message = str(e)
            job.status = "failed"
            job.stage = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            await session.commit()
            raise


async def seed_sample_government_order(session: AsyncSession) -> Document:
    """
    Seed the sample Maharashtra Government Order:
    'Mouje-Golwadi-25-11-2026.pdf' (TPS-3026/69/CR-300/2026/UD-30)
    with accurate 10-page Marathi & English content and permanent ID DOC-10001.
    """
    filename = "Mouje-Golwadi-25-11-2026.pdf"
    file_path = Path(settings.pdf_upload_dir) / filename
    file_path.parent.mkdir(parents=True, exist_ok=True)

    # Check if already seeded under DOC-10001 or legacy sample ID
    existing = await crud.get_document_by_id(session, "DOC-10001")
    if not existing:
        existing = await crud.get_document_by_id(session, "sample-mouje-golwadi-2026")
    if not existing:
        existing = await crud.get_document_by_hash(session, "sample-mouje-golwadi-hash-2026")

    pages_dict = {
        1: (
            "महाराष्ट्र शासन\n"
            "नगर विकास विभाग, मंत्रालय, मुंबई-४०००३२.\n"
            "शासन आदेश क्रमांक: TPS-3026/69/CR-300/2026/UD-30\n"
            "दिनांक: २५ नोव्हेंबर २०२६\n\n"
            "विषय: मौजे गोलवाडी, ता. व जि. छत्रपती संभाजीनगर येथील सिडकोच्या मंजूर विकास योजनेतील "
            "तांत्रिक महाविद्यालयाचे आरक्षण अंशतः व्यपगत करणेबाबत.\n"
            "संदर्भ: महाराष्ट्र प्रादेशिक व नगर रचना अधिनियम, १९६६ चे कलम १२७(२).\n"
            "स्वाक्षरी: कार्यासन अधिकारी, नगर विकास विभाग, महाराष्ट्र शासन."
        ),
        2: (
            "प्रशासकीय संप्रेषण व वितरण तपशील:\n"
            "प्रत माहिती व योग्य त्या कार्यवाहीसाठी अग्रेषित:\n"
            "१. महानगर आयुक्त, छत्रपती संभाजीनगर महानगर प्रदेश विकास प्राधिकरण.\n"
            "२. मुख्य नियोजक, सिडको (CIDCO), वाळूज महानगर, छत्रपती संभाजीनगर.\n"
            "३. संचालक, नगर रचना, महाराष्ट्र राज्य, पुणे.\n"
            "४. सह संचालक, नगर रचना, छत्रपती संभाजीनगर विभाग.\n"
            "५. जिल्हाधिकारी, छत्रपती संभाजीनगर.\n"
            "६. संबंधित भूधारक / अर्जदार."
        ),
        3: (
            "शासन आदेश प्रस्तावना व कायदेशीर पार्श्वभूमी:\n"
            "१. सिडको, वाळूज महानगर, छत्रपती संभाजीनगर येथील विकास योजना महाराष्ट्र प्रादेशिक व नगर रचना अधिनियम, "
            "१९६६ च्या कलम ३१ अन्वये शासनाने मंजूर केली आहे.\n"
            "२. सदर विकास योजनेमध्ये मौजे गोलवाडी, ता. व जि. छत्रपती संभाजीनगर येथील गट क्र. ३२ (भाग) ही जमीन "
            "साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय (Technical College) या सार्वजनिक प्रयोजनार्थ आरक्षित करण्यात आली होती.\n"
            "३. सदर आरक्षणासाठी सिडको, वाळूज महानगर हे संबंधित नियोजन प्राधिकरण / योग्य प्राधिकरण (Appropriate Authority) होते.\n"
            "४. विकास योजना लागू झाल्याच्या दिनांकापासून १० वर्षांच्या विहित मुदतीत संबंधित प्राधिकरणाने आरक्षित जमिनीचे संपादन केले नाही."
        ),
        4: (
            "न्यायालयीन आदेश व आरक्षण व्यपगत निर्णय:\n"
            "५. संबंधित जमीन मालकांनी महाराष्ट्र प्रादेशिक व नगर रचना अधिनियम, १९६६ च्या कलम १२७(१) अन्वये दिनांक १३ ऑक्टोबर २०१७ रोजी "
            "खरेदी सूचना (Purchase Notice) नियोजन प्राधिकरणास बजावली होती.\n"
            "६. जमीन संपादन न झाल्यामुळे जमीन मालकांनी मा. मुंबई उच्च न्यायालय, खंडपीठ औरंगाबाद येथे रिट याचिका क्र. ८२५३/२०२४ दाखल केली.\n"
            "७. मा. उच्च न्यायालयाने दिनांक ७ ऑगस्ट २०२४ रोजी अंतिम आदेश पारित केले.\n"
            "८. शासनाने वैधानिक तरतुदींचा विचार करून गट क्र. ३२ (भाग), मौजे गोलवाडी येथील साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय "
            "हे आरक्षण अधिनियम कलम १२७(२) अन्वये अंशतः व्यपगत (Partly Lapsed) झाल्याचे घोषित केले आहे.\n\n"
            "लागू केलेल्या अटी (Conditions):\n"
            "अट क्र. १: सूचना देणाऱ्या पक्षकारांनी जमिनीचा अद्ययावत व प्रमाणित मोजणी नकाशा (Mojani Sheet) सादर केलेला नाही. "
            "त्यामुळे आदेशात नमूद क्षेत्रफळाबाबत भविष्यात कोणताही वाद अथवा तक्रार उद्भवल्यास त्याची सर्वस्वी जबाबदारी संबंधितांची राहील."
        ),
        5: (
            "उर्वरित अटी व परिशिष्ट (Annexure):\n"
            "अट क्र. २: आदेशानुसार भाग आराखडा (Part Plan) प्रमाणीकृत करण्यापूर्वी, संबंधित जमीन मालकांनी भूमी अभिलेख विभागाकडून "
            "त्यांच्या प्रस्तावित क्षेत्राचा अद्ययावत व प्रमाणित मोजणी नकाशा (Mojani Sheet) प्राप्त करून संबंधित नियोजन प्राधिकरणास सादर करणे बंधनकारक राहील.\n\n"
            "परिशिष्ट:\n"
            "गाव: मौजे गोलवाडी, तालुका व जिल्हा: छत्रपती संभाजीनगर\n"
            "गट क्रमांक: गट क्र. ३२ (भाग)\n"
            "बाधित क्षेत्र: याचिकाकर्त्यांच्या मालकीचे बाधित क्षेत्र\n"
            "आरक्षण: साईट क्र. ०४/११७ - तांत्रिक महाविद्यालय (अंशतः व्यपगत)\n"
            "सदर भाग नकाशा नागरिकांच्या तपासणीसाठी महानगर आयुक्त, छत्रपती संभाजीनगर महानगर प्रदेश विकास प्राधिकरण "
            "यांच्या कार्यालयात कामकाजाच्या दिवशी एक महिन्यासाठी उपलब्ध राहील."
        ),
        6: "\n",
        7: (
            "GOVERNMENT OF MAHARASHTRA\n"
            "Urban Development Department, Mantralaya, Mumbai-400032.\n"
            "Government Order No.: TPS-3026/69/CR-300/2026/UD-30\n"
            "Date: 25th November 2026\n\n"
            "Subject: Partial lapse of reservation for Technical College in the Sanctioned Development Plan "
            "of CIDCO, Waluj Mahanagar, at Mouje Golwadi, Taluka and District Chhatrapati Sambhajinagar.\n"
            "Reference: Section 127(2) of the Maharashtra Regional and Town Planning Act, 1966.\n\n"
            "Background:\n"
            "1. The Development Plan for CIDCO, Waluj Mahanagar, Chhatrapati Sambhajinagar was sanctioned by the Government "
            "under Section 31 of the Maharashtra Regional and Town Planning Act, 1966.\n"
            "2. Land bearing Gut No. 32 (Part), Mouje Golwadi, was reserved for Site No. 04/117 - Technical College.\n"
            "3. CIDCO, Waluj Mahanagar was the designated Appropriate Authority for this reservation.\n"
            "4. The reserved land was not acquired within ten years from the date of coming into force of the Development Plan."
        ),
        8: (
            "Legal Reasoning & Declaration of Lapse:\n"
            "5. The landowners served a statutory purchase notice dated 13th October 2017 under Section 127(1) of the Act.\n"
            "6. The landowners subsequently filed Writ Petition No. 8253/2024 before the Hon'ble Bombay High Court, Bench at Aurangabad.\n"
            "7. The Hon'ble High Court passed its final order on 7th August 2024.\n"
            "8. Consequently, the Government of Maharashtra declares that the reservation for Site No. 04/117 - Technical College "
            "on Gut No. 32 (Part), Mouje Golwadi, has partly lapsed under Section 127(2) of the MR&TP Act, 1966, "
            "subject to the following conditions:\n\n"
            "Condition 1:\n"
            "The notice-serving parties have not submitted a recent and certified Mojani Sheet (measurement map) of the land. "
            "Therefore, they will be solely responsible for any future dispute or complaint concerning the land area mentioned in this order.\n\n"
            "Condition 2:\n"
            "Before authenticating the part plan according to this order, the concerned landowners must submit a recent and certified "
            "Mojani Sheet showing their proposed area, obtained from the Land Records Department, to the concerned Planning Authority."
        ),
        9: (
            "Annexure & Public Notice:\n"
            "ANNEXURE:\n"
            "Village: Mouje Golwadi\n"
            "Taluka and District: Chhatrapati Sambhajinagar\n"
            "Survey/Gut No.: Gut No. 32 (Part)\n"
            "Land Affected: Area owned by the petitioners\n"
            "Reservation: Site No. 04/117 - Technical College (Partly Lapsed)\n\n"
            "Inspection of Part Plan:\n"
            "A copy of the part plan showing the affected reservation area shall be available for public inspection at the office of "
            "the Metropolitan Commissioner, Chhatrapati Sambhajinagar Metropolitan Region Development Authority, during office hours "
            "on working days for a period of one month from the date of publication."
        ),
        10: "\n",
    }

    # Ensure valid physical 10-page PDF exists at settings.pdf_upload_dir
    if not file_path.exists() or file_path.stat().st_size < 1000:
        try:
            import fitz
            doc_pdf = fitz.open()
            for pg_num in range(1, 11):
                p = doc_pdf.new_page(width=595, height=842)
                content = pages_dict.get(pg_num, "").strip()
                if content:
                    html = "<pre style='font-family:sans-serif;white-space:pre-wrap;font-size:10pt'>" + content + "</pre>"
                    p.insert_htmlbox(fitz.Rect(45, 45, 550, 795), html)
                else:
                    p.insert_text(fitz.Point(50, 50), f"[Page {pg_num} - Blank]", fontsize=10)
            doc_pdf.save(str(file_path))
            doc_pdf.close()
            logger.info(f"Generated valid 10-page sample PDF at {file_path}")
        except Exception as e:
            logger.warning(f"Could not generate physical sample PDF with fitz: {e}")

    if existing and existing.status == "indexed":
        # Ensure filepath points to consolidated directory
        if existing.filepath != str(file_path) and file_path.exists():
            existing.filepath = str(file_path)
            existing.file_size_bytes = file_path.stat().st_size
            await session.commit()
        return existing

    chunker = DocumentChunker()
    embedder = MultilingualEmbedder()
    faiss_idx = get_faiss_index()

    extraction = create_pages_from_text("", filename, pages_dict)

    dept = await crud.get_or_create_department(
        session,
        name="Urban Development",
        name_mr="नगर विकास विभाग",
        name_hi="शहरी विकास विभाग",
    )

    default_user = await crud.get_or_create_default_user(session)

    doc = await crud.create_document(
        session,
        user_id=default_user.id,
        doc_id="DOC-10001",
        gr_number="TPS-3026/69/CR-300/2026/UD-30",
        title="Partial lapse of reservation for Technical College, Mouje Golwadi",
        title_mr="मौजे गोलवाडी येथील तांत्रिक महाविद्यालय आरक्षण अंशतः व्यपगत करणेबाबत शासन आदेश",
        department_id=dept.id,
        publication_date=datetime(2026, 11, 25).date(),
        filename=filename,
        filepath=str(file_path),
        file_hash="sample-mouje-golwadi-hash-2026",
        file_size_bytes=file_path.stat().st_size if file_path.exists() else 0,
        status="processing",
        processing_stage="processing",
        indexing_status="in_progress",
        language="mr",
        total_pages=10,
        description="Maharashtra Government Order regarding partial lapse of Technical College reservation at Mouje Golwadi, Gut No. 32 (Part)",
    )
    await session.commit()

    chunks = chunker.chunk_pages(extraction.pages)
    chunk_texts = [c.content for c in chunks]
    vectors = embedder.embed_texts(chunk_texts)
    chunk_uuids = [c.chunk_id for c in chunks]
    faiss_ids = faiss_idx.add_vectors(vectors, chunk_uuids)

    db_chunks = []
    for c, f_id in zip(chunks, faiss_ids):
        db_chunks.append({
            "chunk_id": c.chunk_id,
            "document_id": doc.id,
            "page_number": c.page_number,
            "chunk_index": c.chunk_index,
            "content": c.content,
            "section_heading": c.section_heading,
            "faiss_index_id": f_id,
            "language": c.language,
        })
    await crud.create_chunks_batch(session, db_chunks)

    doc.total_chunks = len(chunks)
    doc.status = "indexed"
    doc.processing_stage = "indexed"
    doc.indexing_status = "indexed"
    await session.commit()

    await rebuild_bm25_index()
    logger.info("Successfully seeded sample Government Order (DOC-10001)!")
    return doc
