# UniAI backend — APIs, ingestion and retrieval services

[Product README](../Readme.md) · [Architecture diagrams](../docs/architecture.md) · [Frontend](../frontend/README.md)

## Service boundaries

The backend separates scheduled ingestion (write workload) from interactive student queries (read and inference workload). MongoDB stores the authoritative processed notices and session state; Pinecone stores search representations.

| Component | Source | Documentation |
| --- | --- | --- |
| Discovery and revisions | [Module1/scrapper.py](Module1/scrapper.py) | [Module 1](Module1/README.md) |
| PDF extraction and validation | [Module2/main.py](Module2/main.py) | [Module 2](Module2/README.md) |
| Vector indexing | [Module3/main.py](Module3/main.py) | [Module 3](Module3/Readme.md) |
| Conversational RAG | [Module4/main.py](Module4/main.py), [retrieve.py](retrieve.py) | [Module 4](Module4/README.md) |
| Scheduled ingestion | [scheduler/sync_notices.py](scheduler/sync_notices.py) | [Scheduler](scheduler/README.md) |
| HTTP gateway and sessions | [app.py](app.py), [session_persistence.py](session_persistence.py) | This guide |
| Evaluation | [evaluation/run_50.py](evaluation/run_50.py) | [Evaluation](evaluation/README.md) |

```mermaid
flowchart LR
  W["GitHub Actions worker"] --> D[("MongoDB notices")]
  D --> V[("Pinecone")]
  C["React client"] --> A["FastAPI"]
  A --> R["RAG + evidence"]
  R --> D
  R --> V
  A <--> S[("MongoDB sessions")]
  R --> A
```

## Runtime setup

Python 3.11. Use separate dependency sets for the API and ingestion worker.

```bash
# Repository root
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-api.txt
```

Create an ignored root .env:

```dotenv
MONGO_URI=your_development_mongodb_uri
PINECONE_API_KEY=your_key
GROQ_API_KEY=your_key
GROQ_MODEL=openai/gpt-oss-20b
UNIAI_SESSION_STORAGE=mongo
```

Provision the integrated embedding index uniai (text field mapping text) and ingest notices using the scheduler. Do not reuse production credentials in local experiments.

```bash
cd backend
python -m uvicorn app:app --env-file ../.env --host 127.0.0.1 --port 8000
```

Swagger: http://127.0.0.1:8000/docs. Health: http://127.0.0.1:8000/health.

## REST API contract

| Endpoint | Behavior |
| --- | --- |
| GET /health | status, service, active_sessions (local registry), revision |
| POST /api/chat | question, optional conversation_id and request_id in; answer, sources, conversation_id out |
| GET /docs | Interactive API schema |

Question length is 1–2,000 characters; optional IDs are 1–128 characters matching alphanumerics, underscores and hyphens. Create unpredictable conversation IDs and fresh request IDs. Retain the same request ID only for retries of the identical question.

```json
{
  "question": "Show the latest 3 notices",
  "conversation_id": "a4a69790-03bc-442a-9063-81108537dbd0",
  "request_id": "request-1"
}
```

Illustrative response shape (not a real notice answer):

```json
{
  "answer": "I could not find this information in the available university notices.",
  "sources": [],
  "conversation_id": "a4a69790-03bc-442a-9063-81108537dbd0"
}
```

When present, each source contains title, url and date. FastAPI validation errors return 422; conflicting or busy durable sessions can return 409; unavailable durable storage/service returns 503. In-memory chat failures can return 500.

## State persistence and concurrency

| Setting | Default |
| --- | --- |
| UNIAI_SESSION_STORAGE | mongo if MONGO_URI exists; otherwise memory |
| UNIAI_SESSION_TTL_SECONDS | 21600 (6 hours) |
| UNIAI_SESSION_LEASE_SECONDS | 600 (10 minutes) |
| UNIAI_MAX_SESSIONS | 500 (in-memory registry) |
| UNIAI_CORS_ORIGINS | Additional comma-separated origins |
| UNIAI_GROQ_TIMEOUT | 18 seconds per configured model call |

MongoDB uses university_assistant.uniai_chat_sessions with an expiry index and a lease token per session. Snapshots contain bounded history, notice references and a cache of up to 15 recent requests. Restore resolves records from MongoDB rather than duplicating OCR text. A lease serializes concurrent requests across workers; expired leases can be reclaimed. Mongo failures do not silently fall back to memory.

The memory mode uses per-conversation locks and TTL/LRU eviction. The health revision comes from RENDER_GIT_COMMIT or UNIAI_BUILD_SHA, or unknown; it is not a full dependency health probe.

## Ingestion and testing

From repository root, install Tesseract/Poppler and backend/requirements-phase5.txt before running:

```bash
python backend/scheduler/sync_notices.py
```

This writes to configured data services and may consume model quota. See [scheduler operations](scheduler/README.md) for review, limits and isolated integration tests.

Representative offline commands:

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_release_guard.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_document_evidence.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_fee_evidence.py' -v
```

Additional regression commands are in the [reliability guide](Module4/README_FIXES.md); CI configuration is in [.github/workflows](../.github/workflows/). The opt-in live evaluation needs a deployed revision and human source review.

## Operational boundaries

Session IDs are bearer secrets, not user authentication. The API includes CORS restrictions, request bounds and storage controls, but is not a comprehensive security or load-tested service. Keep keys server-side, restrict access to deployment resources, and add authenticated ownership/rate limits before broad rollout. The separate [GPT research package](../docs/LLM_ARCHITECTURE.md) is not part of serving the current RAG API.
