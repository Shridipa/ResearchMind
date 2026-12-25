"""
Persistent demo data store for ResearchMind 2.0.
JSON-backed so judges can use the full demo without PostgreSQL.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from app.auth.jwt_handler import hash_password, verify_password
from app.auth.rbac import Role
from app.core.config import settings

logger = logging.getLogger(__name__)

DEMO_USER_ID = "demo-user-001"
DEMO_WORKSPACE_ID = "demo-workspace-001"
DEMO_EMAIL = "demo@researchmind.ai"
DEMO_PASSWORD = "Demo@123"

_lock = threading.Lock()
_store_path = settings.data_dir / "demo_store.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_store() -> dict[str, Any]:
    return {
        "users": [
            {
                "id": DEMO_USER_ID,
                "email": DEMO_EMAIL,
                "hashed_password": hash_password(DEMO_PASSWORD),
                "first_name": "Demo",
                "last_name": "Admin",
                "role": Role.WORKSPACE_ADMIN.value,
            }
        ],
        "workspaces": [
            {
                "id": DEMO_WORKSPACE_ID,
                "name": "ResearchMind Demo Workspace",
                "description": "Pre-loaded demo workspace for judges and evaluators",
                "created_at": _now(),
                "member_count": 4,
            }
        ],
        "workspace_members": [
            {"workspace_id": DEMO_WORKSPACE_ID, "user_id": DEMO_USER_ID, "role": Role.WORKSPACE_ADMIN.value},
        ],
        "documents": [],
        "research_projects": [
            {"id": "rp-001", "workspace_id": DEMO_WORKSPACE_ID, "name": "AI Adoption Research", "status": "active"},
            {"id": "rp-002", "workspace_id": DEMO_WORKSPACE_ID, "name": "Healthcare Analytics Study", "status": "active"},
            {"id": "rp-003", "workspace_id": DEMO_WORKSPACE_ID, "name": "FinTech Market Research", "status": "completed"},
        ],
        "ingestion_jobs": [],
        "research_jobs": [],
        "activity": [],
        "notifications": [],
        "metrics": {},,
    }


class DemoStore:
    def __init__(self):
        self._data: dict[str, Any] = {}

    def load(self) -> None:
        _store_path.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            if _store_path.exists():
                try:
                    self._data = json.loads(_store_path.read_text(encoding="utf-8"))
                    logger.info("Demo store loaded from %s", _store_path)
                    return
                except Exception as exc:
                    logger.warning("Demo store corrupt, re-seeding: %s", exc)
            self._data = _default_store()
            self._save_unlocked()

    def _save_unlocked(self) -> None:
        _store_path.write_text(json.dumps(self._data, indent=2, default=str), encoding="utf-8")

    def save(self) -> None:
        with _lock:
            self._save_unlocked()

    def get_user_by_email(self, email: str) -> dict | None:
        for u in self._data.get("users", []):
            if u["email"].lower() == email.lower():
                return u
        return None

    def get_user_by_id(self, user_id: str) -> dict | None:
        for u in self._data.get("users", []):
            if u["id"] == user_id:
                return u
        return None

    def authenticate(self, email: str, password: str) -> dict | None:
        user = self.get_user_by_email(email)
        if not user or not verify_password(password, user["hashed_password"]):
            return None
        return user

    def list_workspaces_for_user(self, user_id: str) -> list[dict]:
        ws_ids = {m["workspace_id"] for m in self._data.get("workspace_members", []) if m["user_id"] == user_id}
        return [w for w in self._data.get("workspaces", []) if w["id"] in ws_ids]

    def get_workspace(self, workspace_id: str) -> dict | None:
        for w in self._data.get("workspaces", []):
            if w["id"] == workspace_id:
                return w
        return None

    def list_documents(self, workspace_id: str) -> list[dict]:
        return [d for d in self._data.get("documents", []) if d["workspace_id"] == workspace_id]

    def get_document(self, workspace_id: str, document_id: str) -> dict | None:
        for d in self._data.get("documents", []):
            if d["id"] == document_id and d["workspace_id"] == workspace_id:
                return d
        return None

    def add_document(self, workspace_id: str, file_name: str, uploaded_by: str) -> dict:
        doc_id = str(uuid.uuid4())
        ext = file_name.rsplit(".", 1)[-1].upper() if "." in file_name else "FILE"
        doc = {
            "id": doc_id,
            "workspace_id": workspace_id,
            "title": file_name.rsplit(".", 1)[0],
            "file_name": file_name,
            "file_type": ext,
            "size_bytes": 0,
            "status": "PENDING",
            "progress": 0,
            "uploaded_by": uploaded_by,
            "uploaded_at": _now(),
            "versions": [{"version": 1, "created_at": _now(), "author": uploaded_by, "summary": "Initial upload"}],
        }
        with _lock:
            self._data.setdefault("documents", []).append(doc)
            self._save_unlocked()
        return doc

    def create_ingestion_job(self, job_id: str, document_id: str, workspace_id: str, document_name: str) -> dict:
        job = {
            "id": job_id,
            "document_id": document_id,
            "workspace_id": workspace_id,
            "document_name": document_name,
            "status": "PENDING",
            "progress": 0,
            "error_message": None,
            "created_at": _now(),
        }
        with _lock:
            self._data.setdefault("ingestion_jobs", []).append(job)
            self._save_unlocked()
        return job

    def update_ingestion_job(self, job_id: str, status: str, progress: int, error_message: str | None = None) -> dict | None:
        with _lock:
            for job in self._data.get("ingestion_jobs", []):
                if job["id"] == job_id:
                    job["status"] = status
                    job["progress"] = progress
                    if error_message:
                        job["error_message"] = error_message
                    for doc in self._data.get("documents", []):
                        if doc["id"] == job["document_id"]:
                            doc["status"] = status
                            doc["progress"] = progress
                    self._save_unlocked()
                    return job
        return None

    def get_ingestion_job(self, job_id: str) -> dict | None:
        for job in self._data.get("ingestion_jobs", []):
            if job["id"] == job_id:
                return job
        return None

    def list_ingestion_jobs(self, workspace_id: str | None = None) -> list[dict]:
        jobs = self._data.get("ingestion_jobs", [])
        if workspace_id:
            jobs = [j for j in jobs if j["workspace_id"] == workspace_id]
        return sorted(jobs, key=lambda j: j.get("created_at", ""), reverse=True)

    def add_activity(self, workspace_id: str, action: str, message: str, user: str) -> dict:
        entry = {
            "id": str(uuid.uuid4()),
            "workspace_id": workspace_id,
            "action": action,
            "message": message,
            "user": user,
            "timestamp": _now(),
        }
        with _lock:
            self._data.setdefault("activity", []).insert(0, entry)
            self._data["activity"] = self._data["activity"][:100]
            self._save_unlocked()
        return entry

    def list_activity(self, workspace_id: str, limit: int = 50) -> list[dict]:
        items = [a for a in self._data.get("activity", []) if a["workspace_id"] == workspace_id]
        return items[:limit]

    def get_metrics(self) -> dict:
        documents = self._data.get("documents", [])
        jobs = self._data.get("ingestion_jobs", [])
        research_jobs = self._data.get("research_jobs", [])
        completed = sum(job.get("status") == "COMPLETED" for job in jobs)
        failed = sum(job.get("status") == "FAILED" for job in jobs)
        active = sum(job.get("status") not in ("COMPLETED", "FAILED") for job in jobs)
        total_jobs = completed + failed
        storage_bytes = sum(int(doc.get("size_bytes", 0)) for doc in documents)
        today = datetime.now(timezone.utc).date()
        processed_today = 0
        for doc in documents:
            try:
                uploaded = datetime.fromisoformat(doc["uploaded_at"].replace("Z", "+00:00"))
                processed_today += uploaded.date() == today and doc.get("status") == "COMPLETED"
            except (KeyError, TypeError, ValueError):
                continue
        return {
            "documents_processed_today": processed_today,
            "active_research_jobs": sum(job.get("status") not in ("COMPLETED", "FAILED") for job in research_jobs),
            "queue_depth": sum(job.get("status") == "PENDING" for job in jobs),
            "workspace_members": len(self._data.get("workspace_members", [])),
            "storage_used_gb": round(storage_bytes / (1024 ** 3), 4),
            "search_queries_today": 0,
            "avg_processing_time_sec": 0,
            "documents_total": len(documents),
            "research_sessions_total": len(research_jobs),
            "reliability_pct": round(100 * completed / total_jobs, 1) if total_jobs else 0,
            "active_jobs": active,
            "completed_jobs": completed,
            "failed_jobs": failed,
            "documents_in_workspace": len(documents),
        }

    def get_dashboard_activity_chart(self) -> list[dict]:
        # Activity chart is intentionally empty until real timestamped chart events exist.
        return []

    def create_research_job(self, workspace_id: str, query: str, user: str) -> dict:
        job_id = str(uuid.uuid4())
        job = {
            "id": job_id,
            "workspace_id": workspace_id,
            "query": query,
            "status": "INITIALIZING",
            "progress": 0,
            "created_by": user,
            "created_at": _now(),
        }
        with _lock:
            self._data.setdefault("research_jobs", []).append(job)
            self._save_unlocked()
        return job

    def get_research_job(self, job_id: str) -> dict | None:
        for j in self._data.get("research_jobs", []):
            if j["id"] == job_id:
                return j
        return None

    def update_research_job(self, job_id: str, status: str, progress: int, result: str | None = None) -> dict | None:
        with _lock:
            for j in self._data.get("research_jobs", []):
                if j["id"] == job_id:
                    j["status"] = status
                    j["progress"] = progress
                    if result:
                        j["result"] = result
                    self._save_unlocked()
                    return j
        return None

    def list_research_projects(self, workspace_id: str) -> list[dict]:
        return [p for p in self._data.get("research_projects", []) if p["workspace_id"] == workspace_id]

    def add_notification(self, user_id: str, title: str, message: str, ntype: str = "info") -> dict:
        n = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "type": ntype,
            "title": title,
            "message": message,
            "read": False,
            "timestamp": _now(),
        }
        with _lock:
            self._data.setdefault("notifications", []).insert(0, n)
            self._save_unlocked()
        return n

    def list_notifications(self, user_id: str) -> list[dict]:
        return [n for n in self._data.get("notifications", []) if n["user_id"] == user_id]


demo_store = DemoStore()
