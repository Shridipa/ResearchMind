"""Local, free-tier document ingestion.

The web process owns the uploaded bytes and local indexes. This deliberately avoids
pretending that an unconfigured S3/Celery worker has persisted or indexed a file.
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path

from app.core.config import settings
from app.document_processing.pdf_parser import PdfParser
from app.rag.chunking import AdaptiveChunker
from app.services.demo_store import demo_store
from app.services.dependencies import get_bm25_index, get_embedder, get_vector_store
from app.services.realtime_service import publish_activity, publish_ingestion_progress

logger = logging.getLogger(__name__)


class IngestionService:
    """Persist and index an uploaded PDF using local, free libraries."""

    def process_upload(
        self,
        *,
        document_id: str,
        workspace_id: str,
        document_name: str,
        uploaded_by: str,
        content: bytes,
        job_id: str | None = None,
    ) -> dict:
        job_id = job_id or str(uuid.uuid4())
        if demo_store.get_ingestion_job(job_id) is None:
            demo_store.create_ingestion_job(job_id, document_id, workspace_id, document_name)
        document_path = settings.data_dir / "workspaces" / workspace_id / "documents" / f"{document_id}.pdf"

        try:
            if not content:
                raise ValueError("The uploaded file is empty.")
            if not document_name.lower().endswith(".pdf") or not content.startswith(b"%PDF-"):
                raise ValueError("Only valid PDF files are supported.")

            document_path.parent.mkdir(parents=True, exist_ok=True)
            document_path.write_bytes(content)
            doc = demo_store.get_document(workspace_id, document_id)
            if doc is not None:
                doc["size_bytes"] = len(content)
                doc["file_path"] = str(document_path)
                demo_store.save()

            self._status(job_id, document_id, workspace_id, document_name, "PROCESSING", 20)
            parsed = PdfParser().parse(document_path, paper_id=document_id, title=Path(document_name).stem)
            chunks = AdaptiveChunker(settings.chunk_size, settings.chunk_overlap).chunk(parsed)
            if not chunks:
                raise ValueError("No searchable text could be extracted from this PDF.")

            self._status(job_id, document_id, workspace_id, document_name, "EMBEDDING", 55)
            embeddings = get_embedder().encode([chunk.text for chunk in chunks])

            self._status(job_id, document_id, workspace_id, document_name, "INDEXING", 85)
            # Make retries idempotent: replace any partial/previous index entries.
            get_vector_store().remove_chunks([document_id])
            get_bm25_index().remove_chunks([document_id])
            get_vector_store().add(chunks, embeddings)
            get_bm25_index().add_chunks(chunks)

            if doc is not None:
                doc["title"] = parsed.title
                doc["chunks_indexed"] = len(chunks)
                doc["status"] = "COMPLETED"
                doc["progress"] = 100
                demo_store.save()

            self._status(job_id, document_id, workspace_id, document_name, "COMPLETED", 100)
            publish_activity(workspace_id, "DOCUMENT_INDEXED", f"{document_name} is searchable ({len(chunks)} chunks)", uploaded_by)
            return {"job_id": job_id, "status": "COMPLETED", "chunks_indexed": len(chunks)}
        except Exception as exc:
            logger.exception("Document ingestion failed: %s", exc)
            try:
                document_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._status(job_id, document_id, workspace_id, document_name, "FAILED", 100, str(exc))
            raise

    def _status(
        self,
        job_id: str,
        document_id: str,
        workspace_id: str,
        document_name: str,
        status: str,
        progress: int,
        error_message: str | None = None,
    ) -> None:
        demo_store.update_ingestion_job(job_id, status, progress, error_message)
        publish_ingestion_progress(
            job_id=job_id,
            document_id=document_id,
            workspace_id=workspace_id,
            document_name=document_name,
            status=status,
            progress=progress,
        )

    async def get_job_status(self, job_id: str, db=None) -> dict | None:
        job = demo_store.get_ingestion_job(job_id)
        if not job:
            return None
        return {
            "job_id": job["id"],
            "status": job["status"],
            "progress": job["progress"],
            "error_message": job.get("error_message"),
        }
