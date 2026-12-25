from pathlib import Path

import numpy as np
import pytest

from app.document_processing.types import PageText, ParsedDocument
from app.services import ingestion_service as ingestion_module


class FakeStore:
    def __init__(self):
        self.documents = {
            ("workspace-1", "document-1"): {
                "id": "document-1",
                "workspace_id": "workspace-1",
                "title": "sample",
                "file_name": "sample.pdf",
                "size_bytes": 0,
                "status": "PENDING",
                "progress": 0,
            }
        }
        self.jobs = {}

    def get_document(self, workspace_id, document_id):
        return self.documents.get((workspace_id, document_id))

    def create_ingestion_job(self, job_id, document_id, workspace_id, document_name):
        job = {
            "id": job_id,
            "document_id": document_id,
            "workspace_id": workspace_id,
            "document_name": document_name,
            "status": "PENDING",
            "progress": 0,
            "error_message": None,
        }
        self.jobs[job_id] = job
        return job

    def get_ingestion_job(self, job_id):
        return self.jobs.get(job_id)

    def update_ingestion_job(self, job_id, status, progress, error_message=None):
        job = self.jobs[job_id]
        job.update(status=status, progress=progress, error_message=error_message)
        document = self.documents.get((job["workspace_id"], job["document_id"]))
        if document:
            document.update(status=status, progress=progress)
        return job

    def save(self):
        return None


class FakeVectorStore:
    def __init__(self):
        self.removed = []
        self.added = []

    def remove_chunks(self, paper_ids):
        self.removed.extend(paper_ids)

    def add(self, chunks, embeddings):
        self.added.append((chunks, embeddings))


class FakeBM25:
    def __init__(self):
        self.removed = []
        self.added = []

    def remove_chunks(self, paper_ids):
        self.removed.extend(paper_ids)

    def add_chunks(self, chunks):
        self.added.extend(chunks)


class FakeEmbedder:
    def encode(self, texts):
        return np.ones((len(texts), 3), dtype="float32")


class FakeParser:
    def parse(self, path: Path, paper_id: str, title: str):
        return ParsedDocument(
            paper_id=paper_id,
            title=title,
            pages=[PageText(page=1, text="ResearchMind extracts and indexes this research text.")],
        )


def setup_pipeline(monkeypatch, tmp_path):
    store = FakeStore()
    vector_store = FakeVectorStore()
    bm25 = FakeBM25()
    monkeypatch.setattr(ingestion_module, "demo_store", store)
    monkeypatch.setattr(ingestion_module.settings, "data_dir", tmp_path)
    monkeypatch.setattr(ingestion_module, "PdfParser", FakeParser)
    monkeypatch.setattr(ingestion_module, "get_embedder", lambda: FakeEmbedder())
    monkeypatch.setattr(ingestion_module, "get_vector_store", lambda: vector_store)
    monkeypatch.setattr(ingestion_module, "get_bm25_index", lambda: bm25)
    monkeypatch.setattr(ingestion_module, "publish_ingestion_progress", lambda **kwargs: None)
    monkeypatch.setattr(ingestion_module, "publish_activity", lambda *args, **kwargs: None)
    return store, vector_store, bm25


def test_upload_runs_real_extract_chunk_embed_and_index_steps(monkeypatch, tmp_path):
    store, vector_store, bm25 = setup_pipeline(monkeypatch, tmp_path)
    service = ingestion_module.IngestionService()

    result = service.process_upload(
        document_id="document-1",
        workspace_id="workspace-1",
        document_name="sample.pdf",
        uploaded_by="Test User",
        content=b"%PDF-1.7 fake test bytes",
    )

    assert result["status"] == "COMPLETED"
    assert result["chunks_indexed"] == 1
    assert vector_store.added[0][1].shape == (1, 3)
    assert len(bm25.added) == 1
    assert store.documents[("workspace-1", "document-1")]["status"] == "COMPLETED"
    assert Path(store.documents[("workspace-1", "document-1")]["file_path"]).is_file()
    assert store.jobs[result["job_id"]]["status"] == "COMPLETED"


def test_invalid_pdf_is_marked_failed_and_not_indexed(monkeypatch, tmp_path):
    store, vector_store, bm25 = setup_pipeline(monkeypatch, tmp_path)
    service = ingestion_module.IngestionService()

    with pytest.raises(ValueError, match="valid PDF"):
        service.process_upload(
            document_id="document-1",
            workspace_id="workspace-1",
            document_name="sample.pdf",
            uploaded_by="Test User",
            content=b"not a PDF",
        )

    job = next(iter(store.jobs.values()))
    assert job["status"] == "FAILED"
    assert store.documents[("workspace-1", "document-1")]["status"] == "FAILED"
    assert vector_store.added == []
    assert bm25.added == []
