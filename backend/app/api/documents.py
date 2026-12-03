"""
GR Sarthi – Centralized Document Library, Lifecycle Management, PDF Serving, and Dashboard Stats Endpoints.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.security import compute_file_hash, sanitize_filename, validate_pdf_upload
from app.database import crud
from app.database.engine import async_session_factory, get_session
from app.database.models import User
from app.ingestion.pipeline import IngestionPipeline

logger = logging.getLogger("gr_sarthi.api.documents")

router = APIRouter(prefix="/api/documents", tags=["Documents"])


async def _run_background_ingest(
    filepath: str,
    filename: str,
    doc_id: str,
    force_reprocess: bool = False,
    user_id: Optional[int] = None,
):
    """Background task for async PDF ingestion without blocking request."""
    async with async_session_factory() as session:
        try:
            pipeline = IngestionPipeline()
            await pipeline.ingest_pdf(
                filepath=filepath,
                original_filename=filename,
                session=session,
                existing_doc_id=doc_id,
                force_reprocess=force_reprocess,
                user_id=user_id,
            )
        except Exception as e:
            logger.error(f"Background ingestion failed for [{doc_id}] {filename}: {e}")


@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    wait: bool = Query(False, description="Wait for synchronous indexing before returning"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """
    Upload a government resolution PDF into the user's isolated Document Library.
    - Validates file size and %PDF signature.
    - Computes SHA-256 hash to prevent duplicate documents & vectors per user.
    - Assigns a permanent sequential Document ID (DOC-10001...).
    - Handles version updates if the same filename is re-uploaded with changed content.
    """
    content = await validate_pdf_upload(file)
    file_hash = compute_file_hash(content)
    file_size = len(content)
    orig_filename = file.filename or "uploaded_gr.pdf"

    # 1. Duplicate check BEFORE creating a duplicate record or saving duplicate file (per user)
    existing_by_hash = await crud.get_document_by_hash(session, file_hash, user_id=current_user.id)
    if existing_by_hash:
        if existing_by_hash.status == "indexed":
            logger.info(f"Duplicate upload avoided for user {current_user.id}: returning {existing_by_hash.doc_id}")
            return {
                "doc_id": existing_by_hash.doc_id,
                "filename": existing_by_hash.filename,
                "status": existing_by_hash.status,
                "processing_stage": existing_by_hash.processing_stage,
                "indexing_status": existing_by_hash.indexing_status,
                "duplicate": True,
                "message": f"Document already exists in Document Library as {existing_by_hash.doc_id}.",
            }
        # If previous attempt failed, re-process existing record cleanly
        target_path = Path(existing_by_hash.filepath)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with open(target_path, "wb") as f:
            f.write(content)
        existing_by_hash.status = "processing"
        existing_by_hash.processing_stage = "uploaded"
        existing_by_hash.indexing_status = "pending"
        existing_by_hash.error_message = None
        await session.commit()

        if wait:
            pipeline = IngestionPipeline()
            doc = await pipeline.ingest_pdf(
                filepath=str(target_path),
                original_filename=existing_by_hash.filename,
                session=session,
                existing_doc_id=existing_by_hash.doc_id,
                force_reprocess=True,
                user_id=current_user.id,
            )
            return {**doc.to_dict(), "duplicate": False, "message": "Document reprocessed and indexed."}

        background_tasks.add_task(
            _run_background_ingest,
            filepath=str(target_path),
            filename=existing_by_hash.filename,
            doc_id=existing_by_hash.doc_id,
            force_reprocess=True,
            user_id=current_user.id,
        )
        return {
            "doc_id": existing_by_hash.doc_id,
            "filename": existing_by_hash.filename,
            "status": "processing",
            "processing_stage": "uploaded",
            "duplicate": False,
            "message": "Re-processing previously failed document.",
        }

    # 2. Save physical file permanently
    safe_name = sanitize_filename(orig_filename)
    upload_dir = Path(settings.pdf_upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    # Check if filename already exists with DIFFERENT hash for this user (document update -> new version)
    existing_by_name = await crud.get_document_by_filename(session, orig_filename, user_id=current_user.id)
    if existing_by_name:
        ver_num = (existing_by_name.current_version or 1) + 1
        stem = Path(safe_name).stem
        suffix = Path(safe_name).suffix
        dest_path = upload_dir / f"u{current_user.id}_{stem}_v{ver_num}_{int(time.time())}{suffix}"
        with open(dest_path, "wb") as f:
            f.write(content)

        if wait:
            pipeline = IngestionPipeline()
            doc = await pipeline.ingest_pdf(
                filepath=str(dest_path),
                original_filename=orig_filename,
                session=session,
                existing_doc_id=existing_by_name.doc_id,
                user_id=current_user.id,
            )
            return {**doc.to_dict(), "duplicate": False, "version_updated": True, "message": "New document version indexed."}

        existing_by_name.status = "processing"
        existing_by_name.processing_stage = "uploaded"
        existing_by_name.indexing_status = "pending"
        await session.commit()
        background_tasks.add_task(
            _run_background_ingest,
            filepath=str(dest_path),
            filename=orig_filename,
            doc_id=existing_by_name.doc_id,
            user_id=current_user.id,
        )
        return {
            "doc_id": existing_by_name.doc_id,
            "filename": existing_by_name.filename,
            "status": "processing",
            "processing_stage": "uploaded",
            "version_updated": True,
            "message": f"Updated file uploaded for {existing_by_name.doc_id}. Re-indexing started.",
        }

    dest_path = upload_dir / f"u{current_user.id}_{safe_name}"
    if dest_path.exists():
        stem = dest_path.stem
        suffix = dest_path.suffix
        dest_path = upload_dir / f"{stem}_{int(time.time())}{suffix}"

    with open(dest_path, "wb") as f:
        f.write(content)

    # 3. Pre-register document with permanent DOC-XXXXX ID owned by current_user
    doc = await crud.create_document(
        session,
        filename=orig_filename,
        filepath=str(dest_path),
        file_hash=file_hash,
        file_size_bytes=file_size,
        status="processing",
        processing_stage="uploaded",
        indexing_status="pending",
        user_id=current_user.id,
    )
    await session.commit()

    if wait:
        pipeline = IngestionPipeline()
        indexed_doc = await pipeline.ingest_pdf(
            filepath=str(dest_path),
            original_filename=orig_filename,
            session=session,
            existing_doc_id=doc.doc_id,
            user_id=current_user.id,
        )
        return {
            **indexed_doc.to_dict(),
            "duplicate": False,
            "message": f"File uploaded and indexed permanently as {indexed_doc.doc_id}.",
        }

    # Launch ingestion asynchronously
    background_tasks.add_task(
        _run_background_ingest,
        filepath=str(dest_path),
        filename=orig_filename,
        doc_id=doc.doc_id,
        user_id=current_user.id,
    )

    return {
        "doc_id": doc.doc_id,
        "filename": doc.filename,
        "file_size_bytes": file_size,
        "status": "processing",
        "processing_stage": "uploaded",
        "indexing_status": "pending",
        "duplicate": False,
        "message": f"File uploaded permanently as {doc.doc_id}. Processing started.",
    }


@router.get("")
async def list_documents(
    department_id: Optional[int] = None,
    status: Optional[str] = None,
    language: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    sort_by: str = Query("created_at", pattern="^(created_at|title|name|doc_id)$"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """List user's isolated Document Library items with search, filtering, and sorting."""
    docs, total = await crud.list_documents(
        session=session,
        department_id=department_id,
        status=status,
        language=language,
        search=search,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
        user_id=current_user.id,
    )
    return {
        "documents": [d.to_dict() for d in docs],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/stats")
async def get_dashboard_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Fetch live statistics for the authenticated user's Document Library & Dashboard widgets."""
    stats = await crud.get_document_stats(session, user_id=current_user.id)
    departments = await crud.list_departments(session)
    stats["departments"] = [d.to_dict() for d in departments]
    return stats


@router.get("/{doc_id}")
async def get_document(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get metadata, version history, and processing status for a document owned by the user."""
    doc = await crud.get_document_by_id(session, doc_id, user_id=current_user.id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    data = doc.to_dict()
    data["versions"] = [v.to_dict() for v in (doc.versions or [])]
    return data


@router.get("/{doc_id}/pdf")
async def serve_pdf(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Serve PDF file directly for the in-browser PDF viewer."""
    doc = await crud.get_document_by_id(session, doc_id, user_id=current_user.id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    path = Path(settings.pdf_upload_dir) / Path(doc.filepath).name
    if not path.exists():
        alt_path = Path(settings.pdf_upload_dir) / doc.filename
        if alt_path.exists():
            path = alt_path
        else:
            try:
                stored = Path(doc.filepath)
                if stored.exists():
                    path = stored
                else:
                    raise HTTPException(status_code=404, detail="PDF file not found on disk")
            except OSError:
                raise HTTPException(status_code=404, detail="PDF file not found on disk")

    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=doc.filename,
    )


@router.delete("/{doc_id}")
async def delete_document(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Delete user's document, its chunks, associated FAISS vectors, and update conversation refs."""
    doc = await crud.get_document_by_id(session, doc_id, user_id=current_user.id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    from app.core.dependencies import get_faiss_index, rebuild_bm25_index
    chunks = await crud.get_chunks_by_document(session, doc.id)
    if chunks:
        faiss_idx = get_faiss_index()
        faiss_idx.remove_by_chunk_uuids([c.chunk_id for c in chunks])

    # Remove physical file (keeping protected sample if applicable)
    try:
        p = Path(doc.filepath)
        if p.exists() and doc.doc_id not in ("DOC-10001", "sample-mouje-golwadi-2026"):
            p.unlink()
    except Exception as e:
        logger.warning(f"Could not unlink file {doc.filepath}: {e}")

    await crud.delete_document(session, doc.doc_id, user_id=current_user.id)
    await session.commit()
    await rebuild_bm25_index()

    logger.info(f"Deleted document {doc.doc_id} ({doc.filename}) for user {current_user.id}.")
    return {"status": "deleted", "doc_id": doc.doc_id}


@router.post("/{doc_id}/reindex")
async def reindex_document(
    doc_id: str,
    background_tasks: BackgroundTasks,
    wait: bool = Query(False),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Trigger re-processing and re-indexing of an existing document owned by the user."""
    doc = await crud.get_document_by_id(session, doc_id, user_id=current_user.id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    filepath = str(Path(settings.pdf_upload_dir) / Path(doc.filepath).name)
    if not Path(filepath).exists():
        alt = Path(settings.pdf_upload_dir) / doc.filename
        if alt.exists():
            filepath = str(alt)
        else:
            try:
                if Path(doc.filepath).exists():
                    filepath = doc.filepath
                else:
                    raise HTTPException(status_code=404, detail="Source PDF file not found on disk")
            except OSError:
                raise HTTPException(status_code=404, detail="Source PDF file not found on disk")

    doc.status = "processing"
    doc.processing_stage = "processing"
    doc.indexing_status = "in_progress"
    doc.error_message = None
    await session.commit()

    if wait:
        pipeline = IngestionPipeline()
        updated = await pipeline.ingest_pdf(
            filepath=filepath,
            original_filename=doc.filename,
            session=session,
            existing_doc_id=doc.doc_id,
            force_reprocess=True,
            user_id=current_user.id,
        )
        return {**updated.to_dict(), "message": "Re-indexing completed"}

    background_tasks.add_task(
        _run_background_ingest,
        filepath=filepath,
        filename=doc.filename,
        doc_id=doc.doc_id,
        force_reprocess=True,
        user_id=current_user.id,
    )

    return {"status": "processing", "doc_id": doc.doc_id, "message": "Re-indexing initiated"}
