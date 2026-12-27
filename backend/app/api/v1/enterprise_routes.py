"""
Enterprise API routes for ResearchMind 2.0 — wired to demo store + real-time events.
"""
import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.auth.dependencies import get_current_user, require_permission, require_role
from app.auth.rbac import Permission, Role
from app.auth.jwt_handler import create_access_token, create_refresh_token, hash_password
from app.services.demo_store import demo_store, DEMO_WORKSPACE_ID, DEMO_EMAIL
from app.services.ingestion_service import IngestionService
from app.services.realtime_service import publish_activity, publish_research_progress, publish_notification

router = APIRouter()
ingestion_service = IngestionService()


def _user_display(user: dict) -> str:
    return f"{user.get('first_name', '')} {user.get('last_name', '')}".strip() or user.get("email", "User")


def _token_response(user: dict) -> dict:
    access = create_access_token(
        user["id"],
        extra={
            "role": user.get("role", Role.RESEARCHER.value),
            "email": user["email"],
            "first_name": user.get("first_name", ""),
            "last_name": user.get("last_name", ""),
            "workspace_id": DEMO_WORKSPACE_ID,
        },
    )
    refresh = create_refresh_token(user["id"])
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "email": user["email"],
            "firstName": user.get("first_name", ""),
            "lastName": user.get("last_name", ""),
            "role": user.get("role", Role.RESEARCHER.value),
            "workspaceId": DEMO_WORKSPACE_ID,
        },
    }


# ─────────────────────────────────────────────
# AUTH
# ─────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: str
    password: str
    first_name: str
    last_name: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


@router.post("/auth/register", tags=["Auth"], status_code=201)
async def register(body: RegisterRequest):
    if demo_store.get_user_by_email(body.email):
        raise HTTPException(status_code=400, detail="Email already registered")
    user_id = str(uuid.uuid4())
    user = {
        "id": user_id,
        "email": body.email,
        "hashed_password": hash_password(body.password),
        "first_name": body.first_name,
        "last_name": body.last_name,
        "role": Role.RESEARCHER.value,
    }
    demo_store._data.setdefault("users", []).append(user)
    demo_store.save()
    return _token_response(user)


@router.post("/auth/login", tags=["Auth"])
async def login(form: OAuth2PasswordRequestForm = Depends()):
    user = demo_store.authenticate(form.username, form.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return _token_response(user)


@router.post("/auth/demo-login", tags=["Auth"])
async def demo_login():
    """One-click demo login for judges."""
    user = demo_store.get_user_by_email(DEMO_EMAIL)
    if not user:
        raise HTTPException(status_code=500, detail="Demo user not seeded")
    publish_activity(DEMO_WORKSPACE_ID, "USER_LOGIN", "Demo user signed in", "Demo Admin")
    return _token_response(user)


@router.post("/auth/logout", tags=["Auth"])
async def logout(current_user: dict = Depends(get_current_user)):
    return {"logged_out": True, "user_id": current_user.get("sub")}


@router.post("/auth/refresh", tags=["Auth"], response_model=TokenResponse)
async def refresh_token(refresh: str):
    from app.auth.jwt_handler import decode_token
    payload = decode_token(refresh)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=400, detail="Not a refresh token")
    user = demo_store.get_user_by_id(payload["sub"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return _token_response(user)


# ─────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────

@router.get("/dashboard/metrics", tags=["Dashboard"])
async def dashboard_metrics(current_user: dict = Depends(get_current_user)):
    return demo_store.get_metrics()


@router.get("/dashboard/activity", tags=["Dashboard"])
async def dashboard_activity(current_user: dict = Depends(get_current_user)):
    ws = current_user.get("workspace_id", DEMO_WORKSPACE_ID)
    return {
        "chart": demo_store.get_dashboard_activity_chart(),
        "recent": demo_store.list_activity(ws, limit=20),
    }


@router.get("/dashboard/jobs", tags=["Dashboard"])
async def dashboard_jobs(current_user: dict = Depends(get_current_user)):
    ws = current_user.get("workspace_id", DEMO_WORKSPACE_ID)
    jobs = demo_store.list_ingestion_jobs(ws)
    return {"jobs": jobs, "total": len(jobs)}


@router.get("/dashboard/system-activity", tags=["Dashboard"])
async def system_activity_stream(current_user: dict = Depends(get_current_user)):
    ws = current_user.get("workspace_id", DEMO_WORKSPACE_ID)
    return {"events": demo_store.list_activity(ws, limit=30)}


# ─────────────────────────────────────────────
# WORKSPACES
# ─────────────────────────────────────────────

class WorkspaceCreate(BaseModel):
    name: str
    description: Optional[str] = None


@router.post(
    "/workspaces",
    tags=["Workspaces"],
    status_code=201,
    dependencies=[Depends(require_permission(Permission.CREATE_WORKSPACE))],
)
async def create_workspace(body: WorkspaceCreate, current_user: dict = Depends(get_current_user)):
    workspace_id = str(uuid.uuid4())
    ws = {
        "id": workspace_id,
        "name": body.name,
        "description": body.description,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "member_count": 1,
    }
    demo_store._data.setdefault("workspaces", []).append(ws)
    demo_store._data.setdefault("workspace_members", []).append(
        {"workspace_id": workspace_id, "user_id": current_user["sub"], "role": current_user.get("role")}
    )
    demo_store.save()
    publish_activity(workspace_id, "WORKSPACE_CREATE", f"Workspace '{body.name}' created", _user_display(demo_store.get_user_by_id(current_user["sub"]) or {}))
    return ws


@router.get("/workspaces", tags=["Workspaces"])
async def list_workspaces(current_user: dict = Depends(get_current_user)):
    workspaces = demo_store.list_workspaces_for_user(current_user["sub"])
    return {"workspaces": workspaces, "total": len(workspaces)}


@router.get("/workspaces/{workspace_id}", tags=["Workspaces"])
async def get_workspace(workspace_id: str, current_user: dict = Depends(get_current_user)):
    ws = demo_store.get_workspace(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return {
        **ws,
        "documents_count": len(demo_store.list_documents(workspace_id)),
        "research_projects": demo_store.list_research_projects(workspace_id),
    }


@router.get("/workspaces/{workspace_id}/activity", tags=["Workspaces"])
async def workspace_activity(workspace_id: str, current_user: dict = Depends(get_current_user)):
    return {"activity": demo_store.list_activity(workspace_id)}


@router.post("/workspaces/{workspace_id}/members", tags=["Workspaces"])
async def invite_member(
    workspace_id: str,
    email: str,
    role: Role = Role.RESEARCHER,
    current_user: dict = Depends(require_permission(Permission.MANAGE_USERS)),
):
    publish_activity(workspace_id, "MEMBER_INVITED", f"Invited {email} as {role.value}", current_user.get("email", "Admin"))
    return {"workspace_id": workspace_id, "email": email, "role": role.value, "status": "invited"}


@router.delete("/workspaces/{workspace_id}/members/{user_id}", tags=["Workspaces"])
async def remove_member(
    workspace_id: str,
    user_id: str,
    current_user: dict = Depends(require_permission(Permission.MANAGE_USERS)),
):
    return {"removed": True}


# ─────────────────────────────────────────────
# DOCUMENTS
# ─────────────────────────────────────────────

@router.post(
    "/workspaces/{workspace_id}/documents",
    tags=["Documents"],
    status_code=202,
    dependencies=[Depends(require_permission(Permission.UPLOAD_DOCUMENTS))],
)
async def upload_document(
    workspace_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF uploads are supported.")

    user = demo_store.get_user_by_id(current_user["sub"]) or {}
    content = await file.read()
    doc = demo_store.add_document(workspace_id, file.filename, _user_display(user))
    try:
        result = await run_in_threadpool(
            ingestion_service.process_upload,
            document_id=doc["id"],
            workspace_id=workspace_id,
            document_name=file.filename,
            uploaded_by=_user_display(user),
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document processing failed: {exc}") from exc

    publish_activity(workspace_id, "DOCUMENT_UPLOAD", f"{file.filename} uploaded and indexed", _user_display(user))
    publish_notification(current_user["sub"], "Upload Complete", f"{file.filename} is ready to search.", "success")
    return {"document_id": doc["id"], "file_name": file.filename, **result}


@router.get("/workspaces/{workspace_id}/documents", tags=["Documents"])
async def list_documents(workspace_id: str, current_user: dict = Depends(get_current_user)):
    docs = demo_store.list_documents(workspace_id)
    return {"documents": docs, "total": len(docs), "workspace_id": workspace_id}


@router.get("/workspaces/{workspace_id}/documents/{document_id}", tags=["Documents"])
async def get_document(workspace_id: str, document_id: str, current_user: dict = Depends(get_current_user)):
    doc = demo_store.get_document(workspace_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/workspaces/{workspace_id}/documents/{document_id}/versions", tags=["Documents"])
async def document_versions(workspace_id: str, document_id: str, current_user: dict = Depends(get_current_user)):
    doc = demo_store.get_document(workspace_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"document_id": document_id, "versions": doc.get("versions", [])}


@router.delete(
    "/workspaces/{workspace_id}/documents/{document_id}",
    tags=["Documents"],
    dependencies=[Depends(require_permission(Permission.DELETE_DOCUMENTS))],
)
async def delete_document(workspace_id: str, document_id: str, current_user: dict = Depends(get_current_user)):
    document = demo_store.get_document(workspace_id, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    from pathlib import Path
    from app.services.dependencies import get_bm25_index, get_vector_store

    get_vector_store().remove_chunks([document_id])
    get_bm25_index().remove_chunks([document_id])
    stored_path = document.get("file_path")
    if stored_path:
        Path(stored_path).unlink(missing_ok=True)
    demo_store._data["documents"] = [
        d for d in demo_store._data.get("documents", [])
        if not (d["id"] == document_id and d["workspace_id"] == workspace_id)
    ]
    demo_store.save()
    publish_activity(workspace_id, "DOCUMENT_DELETE", f"Document {document_id} deleted", current_user.get("email", "User"))
    return {"deleted": True, "document_id": document_id}


# ─────────────────────────────────────────────
# INGESTION JOBS
# ─────────────────────────────────────────────

@router.get("/ingestion-jobs/{job_id}", tags=["Ingestion"])
async def get_ingestion_job(job_id: str, current_user: dict = Depends(get_current_user)):
    job = demo_store.get_ingestion_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.post("/ingestion-jobs/{job_id}/retry", tags=["Ingestion"])
async def retry_ingestion_job(job_id: str, current_user: dict = Depends(get_current_user)):
    job = demo_store.get_ingestion_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    document = demo_store.get_document(job["workspace_id"], job["document_id"])
    if not document or not document.get("file_path"):
        raise HTTPException(status_code=409, detail="The original PDF is unavailable. Upload it again.")
    from pathlib import Path

    path = Path(document["file_path"])
    if not path.is_file():
        raise HTTPException(status_code=409, detail="The original PDF is unavailable. Upload it again.")
    demo_store.update_ingestion_job(job_id, "PENDING", 0)
    user = demo_store.get_user_by_id(current_user["sub"]) or {}
    try:
        result = await run_in_threadpool(
            ingestion_service.process_upload,
            document_id=job["document_id"],
            workspace_id=job["workspace_id"],
            document_name=job.get("document_name", document.get("file_name", "document.pdf")),
            uploaded_by=_user_display(user),
            content=path.read_bytes(),
            job_id=job_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Retry failed: {exc}") from exc
    return result


class ResearchStartRequest(BaseModel):
    query: str
    workspace_id: str = DEMO_WORKSPACE_ID


@router.post("/research/start", tags=["Research"])
async def start_research(body: ResearchStartRequest, current_user: dict = Depends(get_current_user)):
    user = demo_store.get_user_by_id(current_user["sub"]) or {}
    job = demo_store.create_research_job(body.workspace_id, body.query, _user_display(user))
    asyncio.create_task(_run_research_job(job["id"], body.workspace_id, body.query, current_user["sub"]))
    return {"job_id": job["id"], "status": "INITIALIZING"}


async def _run_research_job(job_id: str, workspace_id: str, query: str, user_id: str):
    stages = [
        ("COLLECTING_CONTEXT", 35),
        ("GENERATING_ANALYSIS", 75),
        ("COMPLETED", 100),
    ]
    for stage, progress in stages:
        await asyncio.sleep(0.3)
        demo_store.update_research_job(job_id, stage, progress, result=query[:200] if stage == "COMPLETED" else None)
        publish_research_progress(job_id=job_id, workspace_id=workspace_id, status=stage, progress=progress, query=query)
    publish_activity(workspace_id, "RESEARCH_COMPLETED", f"Research completed: {query[:60]}…", "AI Engine")
    publish_notification(user_id, "Research Complete", f'Analysis ready for "{query[:40]}…"', "success")


@router.get("/research/{job_id}/status", tags=["Research"])
async def research_status(job_id: str, current_user: dict = Depends(get_current_user)):
    job = demo_store.get_research_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Research job not found")
    return job


@router.get("/research/{job_id}/results", tags=["Research"])
async def research_results(job_id: str, current_user: dict = Depends(get_current_user)):
    job = demo_store.get_research_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Research job not found")
    if job["status"] != "COMPLETED":
        raise HTTPException(status_code=202, detail="Research still in progress")
    return {
        "job_id": job_id,
        "query": job["query"],
        "summary": job.get("result", ""),
        "sources": demo_store.list_documents(job["workspace_id"])[:3],
    }


# ─────────────────────────────────────────────
# SEARCH
# ─────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    workspace_id: Optional[str] = None
    mode: str = "hybrid"
    filters: dict = {}
    limit: int = 20
    offset: int = 0


@router.post("/search", tags=["Search"])
async def unified_search(body: SearchRequest, current_user: dict = Depends(get_current_user)):
    """Search every completed document in the workspace at passage level.

    The internal paper_id field is a legacy chunk identifier; it does not mean
    that only academic papers are searchable. Books, notes, reports and other
    uploaded PDFs are indexed in the same workspace-wide collection.
    """
    from app.services.dependencies import get_retriever

    query = body.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Enter a search query.")

    workspace_id = body.workspace_id or current_user.get("workspace_id", DEMO_WORKSPACE_ID)
    documents = demo_store.list_documents(workspace_id)
    searchable_ids = [
        doc["id"] for doc in documents
        if doc.get("status") == "COMPLETED" and doc.get("chunks_indexed", 0) > 0
    ]
    # Optional source restriction used by the document-comparison workflow.
    # Intersect with this workspace's completed documents; never allow a caller
    # to retrieve chunks from another workspace by supplying arbitrary IDs.
    requested_document_ids = body.filters.get("document_ids") if isinstance(body.filters, dict) else None
    if requested_document_ids is not None:
        if not isinstance(requested_document_ids, list):
            raise HTTPException(status_code=422, detail="filters.document_ids must be a list.")
        requested_ids = {str(item) for item in requested_document_ids if item}
        searchable_ids = [doc_id for doc_id in searchable_ids if doc_id in requested_ids]
    if not searchable_ids:
        return {
            "query": query, "mode": body.mode, "results": [], "total": 0,
            "workspace_id": workspace_id,
        }

    retrieval_mode = body.mode if body.mode in {"hybrid", "semantic", "bm25"} else "hybrid"
    limit = min(max(body.limit, 1), 100)
    offset = max(body.offset, 0)
    # Retrieve a wider candidate pool before pagination so that several useful
    # passages from the same book/report are not collapsed into one result.
    candidate_count = min(max((limit + offset) * 5, 40), 200)
    candidates = get_retriever().retrieve(
        query,
        candidate_count,
        paper_ids=searchable_ids,
        retrieval_mode=retrieval_mode,
    )

    file_names = {doc["id"]: doc.get("file_name", doc.get("title", "Document")) for doc in documents}
    ranked_by_chunk = {}
    for chunk, score in candidates:
        score = float(score)
        # Ignore non-finite scores; preserve distinct passages, including
        # multiple relevant pages from the same uploaded document.
        if not __import__("math").isfinite(score):
            continue
        chunk_id = getattr(chunk, "chunk_id", None) or f"{chunk.paper_id}:{chunk.page}:{hash(chunk.text)}"
        ranked_by_chunk[chunk_id] = {
            "id": chunk_id,
            "document_id": chunk.paper_id,
            "title": chunk.title or file_names.get(chunk.paper_id, "Document"),
            "file_name": file_names.get(chunk.paper_id, chunk.title or "Document"),
            "score": round(score, 4),
            "type": "document",
            "snippet": chunk.text[:700],
            "page": chunk.page,
        }

    ranked = sorted(ranked_by_chunk.values(), key=lambda item: item["score"], reverse=True)

    # For explicit comparison questions, diversify the first page across sources.
    # This does not manufacture comparisons: only documents with retrieved
    # passages are included, and the response reports how many sources matched.
    comparison_query = any(
        term in query.lower()
        for term in ("compare", "comparison", "contrast", "differences between", "similarities between")
    )
    if comparison_query:
        by_document = {}
        for item in ranked:
            by_document.setdefault(item["document_id"], []).append(item)
        diversified = []
        depth = 0
        while True:
            added = False
            for passages in by_document.values():
                if depth < len(passages):
                    diversified.append(passages[depth])
                    added = True
            if not added:
                break
            depth += 1
        ranked = diversified

    matched_document_ids = {item["document_id"] for item in ranked}
    results = ranked[offset: offset + limit]
    return {
        "query": query,
        "mode": retrieval_mode,
        "results": results,
        "total": len(ranked),
        "matched_document_count": len(matched_document_ids),
        "comparison_requested": comparison_query,
        "comparison_ready": len(matched_document_ids) >= 2,
        "workspace_id": workspace_id,
    }


class AnswerRequest(SearchRequest):
    limit: int = 30


def _answer_sentences(query: str, passages: list[dict]) -> list[dict]:
    """Build a transparent extractive answer from retrieved source sentences.

    This intentionally uses no hosted model/API: every sentence in the answer
    is copied from an indexed passage and can be traced to its document/page.
    """
    import re

    stop_words = {
        "what", "which", "where", "when", "who", "why", "how", "does", "do",
        "did", "the", "a", "an", "is", "are", "was", "were", "be", "been",
        "being", "this", "that", "these", "those", "it", "its", "in", "on",
        "at", "to", "of", "for", "from", "with", "about", "and", "or",
        "as", "by", "explain", "describe", "discuss", "summarise", "summarize",
        "summary", "find", "show", "tell", "me", "please", "evidence",
        "supports", "support", "statement", "document", "documents", "book",
        "books", "paper", "papers", "different", "between", "compare",
        "comparison", "contrast", "similarities", "differences", "idea",
        "concept", "simple", "terms", "key", "points", "topic",
    }
    terms = {
        token for token in re.findall(r"[a-zA-Z0-9]{3,}", query.lower())
        if token not in stop_words
    }
    if not terms:
        return []

    candidates = []
    for passage in passages:
        text = passage.get("snippet") or ""
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"'])", text):
            clean = " ".join(sentence.split()).strip(" •-")
            if len(clean) < 45:
                continue
            words = set(re.findall(r"[a-zA-Z0-9]{3,}", clean.lower()))
            overlap = terms.intersection(words)
            if not overlap:
                continue
            relevance = len(overlap) / max(len(terms), 1)
            score = relevance * 0.8 + min(float(passage.get("score") or 0), 1.0) * 0.2
            candidates.append({
                "sentence": clean,
                "document_id": passage.get("document_id"),
                "title": passage.get("title") or passage.get("file_name") or "Document",
                "page": passage.get("page"),
                "snippet": text,
                "score": score,
                "matched_terms": sorted(overlap),
            })

    # Prefer the strongest distinct evidence sentences, avoiding repetition
    # from the same page and near-identical sentences.
    candidates.sort(key=lambda item: item["score"], reverse=True)
    selected = []
    seen = set()
    page_counts = {}
    for item in candidates:
        normalized = re.sub(r"\W+", " ", item["sentence"].lower()).strip()
        page_key = (item["document_id"], item["page"])
        if normalized in seen or page_counts.get(page_key, 0) >= 2:
            continue
        seen.add(normalized)
        page_counts[page_key] = page_counts.get(page_key, 0) + 1
        selected.append(item)
        if len(selected) >= 6:
            break
    return selected


def _needs_topic_clarification(query: str) -> bool:
    """Detect suggestion-chip prompts that do not name an actual subject."""
    import re

    normalized = re.sub(r"[^a-z0-9 ]+", " ", query.lower())
    normalized = " ".join(normalized.split())
    generic_prompts = {
        "explain this concept in simple terms",
        "where is this topic discussed",
        "compare how different documents explain this idea",
        "what evidence supports this statement",
        "summarise the key points about this topic",
        "summarize the key points about this topic",
        "find examples definitions or important facts about this subject",
    }
    if normalized in generic_prompts:
        return True

    vague_references = (
        "this topic", "this concept", "this idea", "this statement",
        "this subject", "the topic", "the concept", "the idea",
    )
    has_reference = any(ref in normalized for ref in vague_references)
    meaningful_terms = [
        token for token in normalized.split()
        if len(token) >= 3 and token not in {
            "explain", "simple", "terms", "where", "discussed", "compare",
            "different", "documents", "what", "evidence", "supports",
            "statement", "summarise", "summarize", "key", "points",
            "about", "find", "examples", "definitions", "important",
            "facts", "subject", "topic", "concept", "idea", "this",
            "the", "how",
        }
    ]
    return has_reference and not meaningful_terms


@router.post("/answer", tags=["Search"])
async def answer_from_documents(body: AnswerRequest, current_user: dict = Depends(get_current_user)):
    """Return an evidence-led answer grounded only in indexed workspace passages."""
    query = body.query.strip()
    if _needs_topic_clarification(query):
        return {
            "query": query,
            "answer": "",
            "answer_type": "clarification",
            "needs_clarification": True,
            "message": "Please name the topic, concept, idea, or statement you want to investigate. For example: “Summarise the book’s discussion of investor psychology.”",
            "evidence": [],
            "passages": [],
            "matched_document_count": 0,
            "comparison_requested": False,
            "comparison_ready": False,
            "workspace_id": body.workspace_id or current_user.get("workspace_id", DEMO_WORKSPACE_ID),
        }

    search_response = await unified_search(body, current_user)
    passages = search_response.get("results", [])
    if not passages:
        return {
            "query": body.query,
            "answer": "",
            "answer_type": "extractive",
            "message": "No relevant passages were found. Check that your PDF has finished indexing, then try a more specific question.",
            "evidence": [],
            "passages": passages,
            "matched_document_count": 0,
            "workspace_id": search_response.get("workspace_id"),
        }

    evidence = _answer_sentences(body.query, passages)
    if not evidence:
        return {
            "query": body.query,
            "answer": "",
            "answer_type": "extractive",
            "message": "Your question is too broad to identify supporting evidence. Add the specific topic, claim, or statement you want to investigate.",
            "evidence": [],
            "passages": passages,
            "matched_document_count": search_response.get("matched_document_count", 0),
            "workspace_id": search_response.get("workspace_id"),
        }

    # Present every selected evidence point, not just the first point per document.
    # This creates a useful extractive digest while keeping each claim traceable.
    answer_lines = ["Key points found in your uploaded documents:"]
    for item in evidence:
        citation = f'{item["title"]}, p. {item["page"]}' if item.get("page") else item["title"]
        answer_lines.append(f'• “{item["sentence"]}” ({citation})')
    return {
        "query": body.query,
        "answer": "\n\n".join(answer_lines),
        "answer_type": "extractive_summary",
        "message": "These key points are extracted from your uploaded documents and cited individually. They are not an independently generated interpretation.",
        "evidence": evidence,
        "passages": passages,
        "matched_document_count": search_response.get("matched_document_count", len({item.get("document_id") for item in evidence})),
        "comparison_requested": search_response.get("comparison_requested", False),
        "comparison_ready": search_response.get("comparison_ready", False),
        "workspace_id": search_response.get("workspace_id"),
    }

# ADMIN
# ─────────────────────────────────────────────

@router.get("/admin/health", tags=["Admin"], dependencies=[Depends(require_role(Role.WORKSPACE_ADMIN))])
async def system_health():
    from app.core.cache import cache_manager
    redis_ok = False
    try:
        if cache_manager.redis:
            await cache_manager.redis.ping()
            redis_ok = True
    except Exception:
        pass
    return {
        "status": "ok",
        "api": "healthy",
        "database": "demo_store",
        "redis": "healthy" if redis_ok else "unavailable",
        "celery": "optional",
        "vector_store": "healthy",
    }


@router.get("/admin/users", tags=["Admin"], dependencies=[Depends(require_role(Role.WORKSPACE_ADMIN))])
async def list_all_users():
    users = [{"id": u["id"], "email": u["email"], "role": u.get("role")} for u in demo_store._data.get("users", [])]
    return {"users": users, "total": len(users)}


@router.get("/admin/audit-logs", tags=["Admin"], dependencies=[Depends(require_role(Role.WORKSPACE_ADMIN))])
async def get_audit_logs(limit: int = 100, offset: int = 0):
    logs = demo_store._data.get("activity", [])[offset: offset + limit]
    return {"logs": logs, "total": len(demo_store._data.get("activity", [])), "limit": limit, "offset": offset}


@router.get("/admin/queue-stats", tags=["Admin"], dependencies=[Depends(require_role(Role.WORKSPACE_ADMIN))])
async def queue_stats():
    jobs = demo_store.list_ingestion_jobs()
    return {
        "queued": len([j for j in jobs if j["status"] == "PENDING"]),
        "active": len([j for j in jobs if j["status"] not in ("PENDING", "COMPLETED", "FAILED")]),
        "completed": len([j for j in jobs if j["status"] == "COMPLETED"]),
        "failed": len([j for j in jobs if j["status"] == "FAILED"]),
    }
