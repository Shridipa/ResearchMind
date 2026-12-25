# ResearchMind 2.0 Enterprise

> **Local-first AI research assistant** — upload PDFs, extract and chunk their text, create local embeddings, and search indexed content with semantic + BM25 retrieval. The verified free local path does not require cloud storage, Redis, PostgreSQL, or a paid LLM API.

![Version](https://img.shields.io/badge/version-2.0.0-blue)
![License](https://img.shields.io/badge/license-Apache--2.0-green)
![Stack](https://img.shields.io/badge/stack-FastAPI%20%7C%20Next.js%20%7C%20Celery%20%7C%20Redis%20%7C%20PostgreSQL-purple)

---

## Current verified architecture (free local mode)

The current working ingestion path runs inside the FastAPI backend:

```
PDF upload
   ↓
Save PDF to local data/workspaces/
   ↓
PyMuPDF text extraction
   ↓
Adaptive text chunking
   ↓
Sentence Transformers embeddings (local model)
   ↓
FAISS vector index + BM25 keyword index
   ↓
Search returns matching document chunks and page references
```

The enterprise dashboard uses a local JSON-backed store for accounts, workspaces, documents, and job status. This is suitable for local development and evaluation, not production multi-user deployment. Ingestion currently runs synchronously in the API process. Celery/Redis/S3/PostgreSQL/Kubernetes files elsewhere in the repository are not required for this free local workflow and are not evidence of a verified distributed deployment.

## Key Features

| Feature | Description |
|---------|-------------|
| 🏗️ **Multi-tenant Workspaces** | Organizations → Workspaces → Documents/Research |
| 🔄 **PDF Ingestion** | Local pipeline: Upload → Extract → Chunk → Embed → Index → Search Ready |
| 📡 **Event-Driven Architecture** | Redis Pub/Sub domain events, WebSocket real-time updates |
| 🔐 **RBAC Security** | JWT + Refresh tokens, 5-level role hierarchy, permission guards |
| 🔍 **Hybrid Search** | BM25 keyword + semantic vector similarity combined |
| 📊 **Observability** | Prometheus metrics, Grafana dashboards, structured logging |
| 🛡️ **Audit System** | Append-only audit log (who, when, what, where) |
| 📋 **Document Versioning** | Full version history, comparison, and rollback |
| ⚡ **Real-time UI** | WebSocket-driven progress updates, notifications |
| 🆓 **Free Local Mode** | Local PDF storage and local ML models; no paid API or cloud service required |

---

## Quick Start (Free Local Development)

### Prerequisites
- Python 3.12+
- Node.js 20+
- Git

Docker, PostgreSQL, Redis, AWS credentials, and paid API keys are **not required** for the local PDF upload and search workflow.

### 1. Clone the stabilization branch
```powershell
git clone -b work/researchmind-stabilization https://github.com/Shridipa/ResearchMind.git
cd ResearchMind
```

### 2. Start the backend (PowerShell)
```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

On first run, Sentence Transformers downloads the public `all-MiniLM-L6-v2` model. The model runs locally; it does not require a paid inference API.

Backend API docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

### 3. Start the frontend in a second PowerShell window
```powershell
cd ResearchMind\frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

### 4. Use the application
1. Sign in with the demo login, or register a local account.
2. Open Documents and upload a text-based PDF.
3. Wait for the job to reach `COMPLETED`.
4. Open Search and search for terms from the PDF.
5. Ask questions in Chat; answers use indexed chunks when supporting evidence is available.

Uploaded PDFs and indexes are stored under the repository's local `data/` directory. Back up that folder to preserve uploaded documents and indexes. Do not deploy this local-storage configuration to an ephemeral cloud filesystem and expect uploaded files to persist.

### Free-tier / billing note
This local mode uses open-source packages, a public downloadable embedding model, and GitHub Actions for CI. It does not provision cloud infrastructure or require a payment card. Optional cloud integrations elsewhere in the repository are not used by this local ingestion workflow.

## Architecture Details

### Backend Structure
```
backend/app/
├── api/
│   ├── v1/
│   │   ├── enterprise_routes.py   # Auth, Workspaces, Documents, Search, Admin
│   │   ├── routes/                # Existing RAG/Chat/Papers routes
│   │   └── router.py
│   └── websockets.py              # Redis Pub/Sub → WebSocket bridge
├── auth/
│   ├── jwt_handler.py             # JWT creation/verification
│   ├── rbac.py                    # Role/Permission matrix
│   └── dependencies.py            # FastAPI RBAC guards
├── domain/
│   └── models/                    # SQLAlchemy models (User, Workspace, Document, etc.)
├── events/
│   ├── domain_events.py           # Typed domain event dataclasses
│   └── event_bus.py               # Redis-backed async EventBus
├── services/
│   ├── ingestion_service.py       # Upload → Celery dispatch orchestration
│   └── audit_service.py           # Audit log writer
└── workers/
    ├── celery_app.py              # Celery config + queue routing
    ├── document_worker.py         # 5-stage ingestion pipeline
    ├── embedding_worker.py        # GPU-bound embedding tasks
    ├── research_worker.py         # Async AI research sessions
    ├── cleanup_worker.py          # GC for dead jobs/vectors
    └── notification_worker.py     # Email/in-app notifications
```

### Frontend Structure
```
frontend/app/
├── (dashboard)/
│   ├── layout.tsx         # Sidebar + command palette + animated transitions
│   ├── dashboard/         # Metrics, activity charts, ingestion tracker
│   ├── workspace/         # Workspace grid, team members, activity feed
│   ├── documents/         # Upload zone, status table, version history
│   ├── search/            # Hybrid/semantic/keyword search UI
│   └── admin/             # System health, queue monitor, audit logs, users
└── globals.css            # Enterprise design system (glassmorphism, tokens)

frontend/store/
└── appStore.ts            # Zustand: auth, WebSocket, real-time events
```

### RBAC Roles
| Role | Create WS | Delete WS | Upload | Delete Docs | Manage Users | Admin Panel |
|------|-----------|-----------|--------|-------------|--------------|-------------|
| SUPER_ADMIN | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| ORG_ADMIN | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| WORKSPACE_ADMIN | ❌ | ❌ | ✅ | ✅ | ✅ | ❌ |
| RESEARCHER | ❌ | ❌ | ✅ | ❌ | ❌ | ❌ |
| VIEWER | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |

### Ingestion Pipeline
```
Document Upload (API)
       ↓
  IngestionService.start_ingestion()
       ↓
  ingestion_jobs (PENDING) → DB
       ↓
  Celery Task → documents queue
       ↓ ─────────────────────────────────────────┐
  PROCESSING  →  CHUNKING  →  EMBEDDING  →  INDEXING  →  COMPLETED
       ↓ (at each step)
  Redis PUBLISH "document_updates" channel
       ↓
  WebSocket pushes to connected browser clients
```

### Redis Pub/Sub Channels
| Channel | Events |
|---------|--------|
| `document_updates` | `DocumentUploadedEvent`, `DocumentProcessedEvent`, `IngestionProgressEvent` |
| `research_updates` | `ResearchGeneratedEvent` |
| `workspace_updates` | `WorkspaceCreatedEvent` |
| `notifications` | General user notifications |

---

## API Reference

Base URL: `http://localhost:8000/api/v1`

Interactive docs: [http://localhost:8000/api/docs](http://localhost:8000/api/docs)

### Auth
| Method | Path | Description |
|--------|------|-------------|
| POST | `/auth/register` | Register new user |
| POST | `/auth/login` | Get JWT tokens |
| POST | `/auth/refresh` | Refresh access token |

### Workspaces
| Method | Path | Description |
|--------|------|-------------|
| GET | `/workspaces` | List user's workspaces |
| POST | `/workspaces` | Create workspace |
| GET | `/workspaces/{id}` | Get workspace |
| POST | `/workspaces/{id}/members` | Invite member |
| DELETE | `/workspaces/{id}/members/{uid}` | Remove member |

### Documents
| Method | Path | Description |
|--------|------|-------------|
| POST | `/workspaces/{id}/documents` | Upload document (async) |
| GET | `/workspaces/{id}/documents` | List documents |
| DELETE | `/workspaces/{id}/documents/{docId}` | Soft-delete document |
| GET | `/ingestion-jobs/{jobId}` | Poll job status |

### Search & Admin
| Method | Path | Description |
|--------|------|-------------|
| POST | `/search` | Hybrid search |
| GET | `/admin/health` | System health |
| GET | `/admin/queue-stats` | Celery queue stats |
| GET | `/admin/audit-logs` | Paginated audit logs |

### WebSocket
```
ws://localhost:8000/ws/{workspace_id}?token={access_token}
```

---

## Deployment (Kubernetes)

```bash
kubectl apply -f infra/k8s/postgres-deployment.yaml
kubectl apply -f infra/k8s/redis-deployment.yaml
kubectl apply -f infra/k8s/app-deployments.yaml
```

---

## Monitoring

| Service | URL | Credentials |
|---------|-----|-------------|
| Grafana | http://localhost:3001 | admin / admin |
| Prometheus | http://localhost:9090 | — |
| API Metrics | http://localhost:8000/metrics | — |

---

## License

Apache 2.0 — see [LICENSE](LICENSE)
