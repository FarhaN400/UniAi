# UniAI — Evidence-grounded University Assistant

**Ask a university question. Get an answer backed by official notices.**

UniAI is an independent, end-to-end academic information assistant built for students of Maulana Abul Kalam Azad University of Technology (MAKAUT), West Bengal. It transforms scattered university PDF circulars into a searchable knowledge base and a conversational web experience with links to supporting documents.

[**Try the web app**](https://uniai.imfarhan-kol.workers.dev/) · [Official notice board](https://makautwb.ac.in/page.php?id=340) · [Architecture](docs/architecture.md) · [Evaluation](backend/evaluation/README.md) · [Custom GPT research](#8-custom-gpt-research) · [Report an issue](https://github.com/FarhaN400/UniAi/issues)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-20232A?logo=react)
![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-47A248?logo=mongodb&logoColor=white)
![Pinecone](https://img.shields.io/badge/Pinecone-Vector_Search-334155)
![PyTorch](https://img.shields.io/badge/PyTorch-GPT_Research-EE4C2C?logo=pytorch&logoColor=white)

![UniAI chat interface — repository screenshot](assets/frontend-preview.png)

## 1. Product overview

### The problem

Students often have to search multiple circulars to identify the correct exam schedule, admission process, fee, required document or deadline. Notices may be scanned PDFs, refer to different academic sessions, or be revised without changing their URLs. A generic chatbot can produce plausible but unsupported answers, and a keyword search alone may surface the wrong notice.

### The solution

UniAI combines scheduled document ingestion, OCR, structured extraction, hybrid retrieval and source-aware answer generation. Instead of requiring students to know the exact title of a notice, it lets them ask natural-language questions, refine them through follow-ups, and inspect the original source.

| Audience | Intended value |
| --- | --- |
| Students | Less manual searching; clearer access to notices and supporting PDFs |
| University support teams | Potential to reduce repetitive information requests and identify missing information |
| Engineering teams | A modular document-to-answer pipeline with reproducible evaluation and operational controls |

**Project status:** MAKAUT-focused B.Tech CSE capstone and deployed application prototype, with a separate custom language-model research track. Institutional adoption, user counts, factual accuracy and cost savings have not been independently established. UniAI is not an official university service.

### Try a short walkthrough

| Ask | What to look for |
| --- | --- |
| Show the latest 3 notices. | Chronological results with dates and document links |
| Explain the second one. | Follow-up grounded in the previous notice list |
| What documents are required for WBJEE admission reporting? | Requirements from matching admission evidence, not a generic checklist |
| What is the application fee for the requested session? | Correct fee category and academic session; explicit uncertainty if absent |
| Compare the deadlines in these two notices. | Separate evidence for each notice and supported comparison |

These are example prompts, not recorded answers or guaranteed results. The available answers depend on the notices currently ingested and the deployed backend.

## 2. System architecture

Two independent workflows share the document database and search index. Ingestion runs as a scheduled batch; chat requests do not have to crawl the university site in real time.

### A. Notice ingestion and indexing

```mermaid
flowchart LR
    A["MAKAUT notice portal"] --> B["Discover notices<br/>URL identity + PDF revision checks"]
    S["GitHub Actions<br/>scheduled / manual"] --> B
    B --> M[("MongoDB Atlas<br/>notice records")]
    M --> C["Download PDF<br/>digital text / OCR"]
    C --> D["LLM extraction<br/>Pydantic schema"]
    D --> E{"Review required?"}
    E -->|Yes| H["Human review CLI"]
    H -->|Approved| M
    E -->|No| M
    M -->|Eligible processed records| I["Build retrieval text"]
    I --> P[("Pinecone<br/>integrated embeddings")]
    I -->|Index status| M
```

### B. Student question to sourced response

```mermaid
flowchart TD
    U["Student"] --> F["React web client"]
    F -->|POST /api/chat| A["FastAPI"]
    A <-->|Session state| S[("MongoDB sessions")]
    A --> Q["Intent, academic scope<br/>and follow-up resolution"]
    Q -->|Previous notice| C["Selected evidence"]
    Q -->|Date / latest notices| T["Chronological retrieval"]
    Q -->|Topic search| R["Hybrid semantic + lexical retrieval"]
    R --> P[("Pinecone")]
    P --> M[("MongoDB notice records")]
    R --> M
    T --> M
    M --> C
    C --> G["Deterministic answer or Groq LLM"]
    G --> V["Scope / evidence checks"]
    V -->|Answer + sources| A
    A --> F
```

See the [detailed architecture guide](docs/architecture.md) for the data flows and source-code entry points. The diagrams describe the implementation, not a claim of verified live infrastructure health.

## 3. Engineering deep dive

| Module | Responsibility | Key source files |
| --- | --- | --- |
| 1 — Acquisition | Official portal scraping, deduplication, PDF revision monitoring | [scrapper.py](backend/Module1/scrapper.py) |
| 2 — Document intelligence | Download, text extraction, OCR, structured LLM output and review | [main.py](backend/Module2/main.py), [ocr.py](backend/Module2/ocr.py), [schema.py](backend/Module2/schema.py) |
| 3 — Indexing | Retrieval representation, year metadata and vector upsert | [main.py](backend/Module3/main.py) |
| 4 — Conversational RAG | Query interpretation, search, context, answer generation and evidence checks | [main.py](backend/Module4/main.py), [retrieve.py](backend/retrieve.py), [evidence.py](backend/Module4/evidence.py) |
| 5 — Automation | Bounded synchronization, temporary Atlas access, review tooling | [sync_notices.py](backend/scheduler/sync_notices.py), [notice_sync.yml](.github/workflows/notice_sync.yml) |
| 6 — Application | REST API, durable sessions, responsive chat and source display | [app.py](backend/app.py), [session_persistence.py](backend/session_persistence.py), [frontend](frontend/) |

### 3.1 Detecting updates even when a notice URL stays the same

A URL-derived identity and a content-derived fingerprint serve different purposes:

```text
notice_id  = SHA256(official_notice_url)
pdf_sha256 = SHA256(downloaded_pdf_bytes)
```

- A unique MongoDB index and idempotent upserts prevent duplicate records for the same URL.
- The scheduler rechecks a bounded, oldest-checked-first sample of previously processed or review-pending PDFs.
- When the content hash changes, the record returns to the processing queue, indexing state is reset and old review approvals are cleared. The same notice identity is retained.
- Downloads are bounded to 25 MB and checked for the PDF signature. Failed checks are reported rather than silently treated as unchanged.

This is a deliberate trade-off: bounded revision checks reduce download workload, but cannot guarantee immediate detection of every changed notice.

### 3.2 Handling real university PDFs

Module 2 first attempts native text extraction with pypdf. If insufficient text is extracted, it renders pages at 300 DPI and runs Tesseract OCR with grayscale and contrast preprocessing. The extracted text is normalized before structured processing.

The Pydantic schema captures notice type, title, reference number, issue date, target audience, important dates, typed fees, action required, required documents, key points, issuing authority and summary. Missing fields remain missing rather than being inferred.

Text longer than 7,000 characters follows a chunking path with a 2,500-character target and deterministic merging. Long documents enter a manual review queue by default. Processing leases, retries and temporary-file cleanup help recover from interruptions.

The ingestion extractor supports Groq (default model when selected: `openai/gpt-oss-20b`) or local Ollama (`qwen3:4b-instruct`). The scheduled workflow uses Groq. The chat answer pipeline currently uses Groq, not the local Ollama extractor.

### 3.3 Hybrid retrieval: choosing the right notice

MongoDB is the canonical document store; Pinecone is a retrieval index, not the authority for facts. Module 3 creates one retrieval representation per eligible notice from structured title, summary, key points, document names, dates and fees. Pinecone generates integrated embeddings in index `uniai`, namespace `notices`.

| Query type | Retrieval strategy |
| --- | --- |
| Latest / today / yesterday | Chronological MongoDB lookup |
| Topic or natural-language question | Pinecone dense search, MongoDB lexical candidates and reranking |
| Explicit year, session, issue date or admission topic | Scope-aware filtering and source selection |
| Ordinal or active-notice follow-up | Reuse relevant conversation context |
| Comparison | Resolve separately scoped supporting notices |

The semantic route includes reciprocal rank fusion (RRF), bounded candidate retrieval and bulk hydration of vector matches from MongoDB. Academic scope checks help prevent substituting the wrong year, exam or admission process simply because its vector is similar.

### 3.4 Grounding and answer reliability

UniAI does not treat generated text as evidence. The answer pipeline builds server-side evidence references from selected notice records. For generated claims, the validator checks notice IDs, evidence references, numeric values, date months, currency, URLs and certain exam-specific terms against stored evidence. Specialized paths handle fees, documents and eligibility. Deterministic answers are preferred where supported; LLM classification is opt-in.

When matching evidence is unavailable, the assistant can refuse to infer a requirement, report missing information, or request a more specific notice. Sources are returned as separate structured objects and rendered as clickable links.

**Important limitation:** these structural and lexical checks reduce unsupported claims; they do not prove full semantic factuality or eliminate hallucinations. OCR errors and retrieval mistakes remain possible. Verify critical deadlines, fees and eligibility against the original official PDF.

### 3.5 Conversation state and API resilience

- MongoDB-backed sessions are the default when a MongoDB URI is configured; local development can use in-memory sessions.
- Durable sessions retain bounded conversation text and notice IDs, not entire OCR records. The default context window is five turns, with up to 25 stored turns.
- Per-conversation leases serialize durable requests across backend workers. Default expiry is six hours; the lease defaults to ten minutes.
- Optional request IDs allow safe replay of a recent identical request instead of regenerating a duplicate turn. Reusing the same ID for a different question returns HTTP 409.
- The API fails explicitly if durable storage is unavailable instead of quietly discarding context. Session IDs act as bearer secrets, not authenticated user accounts.

Read [session persistence](backend/session_persistence.py), [query understanding](backend/Module4/query_understanding.py) and [conversation state](backend/Module4/conversation_state.py) for implementation details.

## 4. Deployment and operating model

| Component | Configuration |
| --- | --- |
| Web client | React 18, Vite, Tailwind CSS; Cloudflare Workers static-asset configuration in [wrangler.jsonc](frontend/wrangler.jsonc) |
| Chat service | Python 3.11, FastAPI, Uvicorn; Render endpoint documented in the evaluation guide |
| Document and session storage | MongoDB Atlas: `university_assistant` database |
| Semantic search | Pinecone integrated embeddings |
| Cloud inference | Groq, configurable `GROQ_MODEL` |
| Ingestion | GitHub Actions, Tesseract, Poppler, Python worker |

The configured ingestion cron is **`37 */3 * * *` (UTC)**, with manual dispatch also supported. The workflow uses concurrency control and a 25-minute job timeout. Each scheduled run is configured to process 3 notices, index up to 10 and recheck 3 existing PDF hashes. At eight scheduled runs per day, that is a nominal 24 processing slots and 24 revision checks per day, before failures, delays or backlog. These are configured capacities, not observed throughput.

The job temporarily authorizes its runner's public IP in Atlas (60-minute expiry), attempts cleanup afterward, and uses a checked intermediate certificate to preserve TLS verification. Credentials stay in backend environment variables or GitHub Actions secrets.

[Sync workflow](.github/workflows/notice_sync.yml) · [Scheduler guide](backend/scheduler/README.md) · [Workflow runs](https://github.com/FarhaN400/UniAi/actions)

## 5. API reference

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Service status, local session count and source revision (when configured) |
| POST | `/api/chat` | Submit a question and optional conversation/request IDs |
| GET | `/docs` | FastAPI interactive OpenAPI documentation |

Example local request:

```bash
curl -X POST http://127.0.0.1:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"Show the latest 3 notices","conversation_id":"a4a69790-03bc-442a-9063-81108537dbd0","request_id":"request-1"}'
```

The conversation ID above is illustrative. Generate a fresh unpredictable UUID per real conversation and a new request ID per user message; reuse the latter only when retrying that message.

The response contract is `answer: string`, `sources: array` (each with title, URL and date when available) and `conversation_id: string`. A question may contain up to 2,000 characters. A successful HTTP response is not by itself proof of answer accuracy.

## 6. Run locally

**Prerequisites:** Python 3.11, Node.js 22 (as used by frontend CI), npm, MongoDB access, a Pinecone integrated-embedding index named `uniai` with text field mapping `text`, and a Groq API key. Real answers require an ingested knowledge base. Use your own development resources; never use production credentials for experiments.

### Backend

```bash
git clone https://github.com/FarhaN400/UniAi.git
cd UniAi
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-api.txt
```

Create a git-ignored `.env` at the repository root with your own values:

```dotenv
MONGO_URI=your_mongodb_connection_uri
PINECONE_API_KEY=your_pinecone_key
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-20b
UNIAI_SESSION_STORAGE=mongo
# Optional: comma-separated deployed frontend origins
# UNIAI_CORS_ORIGINS=https://your-frontend.example
```

```bash
cd backend
python -m uvicorn app:app --env-file ../.env --host 127.0.0.1 --port 8000
```

For local-only session state, set `UNIAI_SESSION_STORAGE=memory`. The retrieval service still needs its database/index credentials. Check `http://127.0.0.1:8000/health` before opening the frontend.

### Frontend

In another terminal, from the repository root:

```bash
cd frontend
npm ci
cp .env.example .env
# Set VITE_API_BASE_URL=http://127.0.0.1:8000 in frontend/.env
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). Leaving the API base URL empty enables an explicitly labelled frontend-only demo mode, not real university Q&A. Run `npm run build` to create deployable static assets.

### Populate the knowledge base

From the repository root with the Python environment active, install Tesseract and Poppler (for example, `brew install tesseract poppler` on macOS or `sudo apt-get install tesseract-ocr poppler-utils` on Ubuntu).

```bash
python -m pip install -r backend/requirements-phase5.txt
export LLM_PROVIDER=groq
python backend/scheduler/sync_notices.py
python backend/scheduler/review_notices.py --help
```

Ensure your machine is authorized in Atlas and the index exists before running sync. The operation downloads real notices, writes records/vectors and may consume inference quota. For local extraction with Ollama, install and run Ollama, pull `qwen3:4b-instruct`, and set `LLM_PROVIDER=ollama`; the chat API still needs Groq. See the [review and scheduler documentation](backend/scheduler/README.md) for approval and cloud access setup.

## 7. Testing, evaluation and quality

The repository includes regression suites for academic scope, document evidence, fee evidence, source routing, release guards and conversation behavior. Frontend tests cover retry handling and source attribution. Cloud integration and scheduled ingestion are separate workflows.

Representative offline regression commands (from the repository root):

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_release_guard.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_academic_scope.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_document_evidence.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_fee_evidence.py' -v

cd frontend
node --test tests/retry.test.mjs tests/sources.test.mjs
npm run build
```

### Real-world evaluation

The [50-question evaluation suite](backend/evaluation/) covers nine categories: retrieval, dated/recent notices, deadlines and academic sessions, fees and eligibility, required documents, multi-turn follow-ups, comparisons, missing information and out-of-scope requests. It records answer text, sources, HTTP status and response duration, with fields for human verdicts.

The runner requires an explicit live opt-in and can verify the deployed Git revision before sending requests. Follow the [evaluation guide](backend/evaluation/README.md); compare each answer against the original official PDFs rather than relying on HTTP success or valid URLs alone.

| Quality metric | How to establish it |
| --- | --- |
| Retrieval Recall@k / MRR | Label relevant official notices for each query; measure candidate rankings |
| Citation precision | Verify whether each returned source actually supports the answer |
| Claim factuality | Manually grade dates, numbers, requirements and statements against PDFs |
| Abstention quality | Measure unsupported questions answered safely vs unnecessarily refused |
| Latency and freshness | Record p50/p95 response duration and publication-to-index delay |

These are proposed measurement criteria, not published performance results. This README does not claim a 50/50 score, zero hallucinations, specific response latency or a measured uptime.

## 8. Custom GPT research

Alongside the deployed RAG system, UniAI contains a separate PyTorch decoder-only GPT implementation intended to explore model ownership and future task specialization. It is **not** the model currently serving the chat API.

| Small GPT profile | Configuration |
| --- | --- |
| Parameters | 29,019,136 |
| Vocabulary | 50,257 GPT-2 BPE tokens |
| Context length | 512 tokens |
| Embedding width | 256 |
| Transformer blocks / attention heads | 4 / 4 |
| Dropout | 0.1 |

Implemented components include token and learned position embeddings, causal multi-head self-attention, LayerNorm, residual blocks, GELU feed-forward layers, next-token datasets, autoregressive generation, checkpoint metadata and independent specialization factories.

### Training results

[01 · Architecture validation and Alice pilot](notebooks/01_architecture_and_alice.ipynb) used *The Wonderful Wizard of Oz* for validation. The WikiText runs below started from a fresh model in notebook 02. Each subsequent run continued from the previous checkpoint.

Experiments 02–05 evaluated the same 7,764 WikiText-2 validation windows of 32 tokens each. Lower cross-entropy means the model assigned higher probability to the actual next tokens on average.

| Training stage | Mean training loss | WikiText-2 validation loss |
|---|---:|---:|
| Random initialization | — | 10.98739 |
| [02 · WikiText-2](notebooks/02_wikitext2.ipynb) | 6.11810 | 5.89835 |
| [03 · WikiText-103](notebooks/03_wikitext103.ipynb) | 5.66382 | 5.60070 |
| [04 · Wikipedia and science books](notebooks/04_wikipedia_and_science.ipynb) | **5.46844** | **5.41310** |
| [05 · Simple English Wikipedia](notebooks/05_simple_english_wikipedia.ipynb) | 5.95498 | 6.28751 |
| 06 · Balanced Simple English with replay | 5.72728 | 5.53263 |

Use the validation column to compare stages because the training texts changed. The saved outputs in each notebook show the measurements.

Experiment 05 trained on 1,756 Simple English Wikipedia articles with 128-token windows. Loss on 78 held-out articles at that length fell from 7.73862 to 5.58312. Experiment 04 retained the lowest loss on the original 32-token WikiText-2 benchmark.

Experiment 06 mixed Simple English Wikipedia with replay from the previous science/Wikipedia corpus. Its Simple English validation loss fell from 7.73862 to 5.53176, while WikiText-2 validation loss moved from 5.41310 to 5.53263. The retained `checkpoints/best_model.pth` is the earlier science-mix checkpoint because it remains the best general WikiText-2 model.

### Official notice extraction specialization

The notice-extraction experiment is a separate task-specific model and is not
the model currently serving the chat API. It extends the pretrained
`checkpoints/best_model.pth` from 512 to 4,096 tokens, then fine-tunes with
prompt-masked loss so the model learns the structured JSON completion. The
completed run used 209 training examples and 42 validation examples; 13
oversized notices without aligned chunk labels were excluded rather than
assigned unreliable targets. Validation completion loss reached 4.77795 after
three epochs.

The resulting artifact is stored locally at
`checkpoints/notice-extraction-4k/best_model.pth`. Generated checkpoints and
MongoDB-derived datasets are ignored by Git; use the [checkpoint guide](checkpoints/README.md)
for reproducible export, context extension and fine-tuning commands.

### Running the GPT package

```bash
# From the repository root, in a suitable Python environment
python -m pip install -r requirements-llm.txt
python -m llm.scripts.inspect_model
python -m llm.scripts.initialize_model --output checkpoints/base_gpt/model.pth
python -m llm.scripts.test_generation --prompt "University examination" --max-new-tokens 8
python -m llm.scripts.test_generation \
  --checkpoint checkpoints/notice-extraction-4k/best_model.pth \
  --prompt "University notice" --max-new-tokens 8
python -m pytest tests/llm -q -rs
```

Initialization creates random weights; use a fresh checkpoint path to avoid overwriting prior work. The tokenizer may require an initial internet download. Random-model generation is an architecture demonstration, not a factual assistant. Training data and large checkpoints are managed separately.

[GPT architecture and mathematics](docs/LLM_ARCHITECTURE.md) · [Book references](docs/BOOK_REFERENCES.md) · [Colab setup](docs/COLAB_SETUP.md) · [Checkpoint guide](checkpoints/README.md)

## 9. Repository map

```text
UniAi/
├── assets/                  # Interface screenshot
├── backend/
│   ├── Module1/             # Notice discovery and PDF hashing
│   ├── Module2/             # OCR, extraction, validation and processing
│   ├── Module3/             # Vector indexing
│   ├── Module4/             # RAG, query understanding and evidence
│   ├── app.py               # FastAPI
│   ├── retrieve.py          # Hybrid retrieval and academic filters
│   ├── session_persistence.py
│   ├── scheduler/           # Sync, review and audit utilities
│   ├── evaluation/          # 50-question opt-in live evaluation
│   └── tests/               # Backend regression tests
├── frontend/                # React interface, API client and tests
├── llm/                     # Independent GPT research implementation
├── notebooks/               # Architecture and pretraining experiments
├── tests/llm/               # Model-level tests
├── checkpoints/             # Checkpoint conventions
├── docs/                    # Architecture and model documentation
├── .github/workflows/       # Scheduled ingestion and quality checks
└── Readme.md
```

## 10. Design decisions, limitations and next steps

| Decision | Benefit | Trade-off / next improvement |
| --- | --- | --- |
| Scheduled ingestion instead of live crawling | Separates query latency from document processing | Monitor backlog, publication-to-index lag and changed PDF detection |
| Structured notice records + vector index | Supports exact facts, filters and semantic matching | Evaluate retrieval coverage and stale-index handling |
| OCR fallback and human review | Handles scanned notices and uncertain long-document merges | Benchmark extraction accuracy, especially tables and mixed PDFs |
| Deterministic answers + evidence checks | Reduces unsupported facts and unnecessary model calls | Add labelled semantic entailment and citation evaluation |
| Durable leased sessions | Preserves context and handles concurrent workers | Add authenticated ownership, rate limiting and privacy controls before wider rollout |

For module-specific setup, data contracts, failure modes and verification commands, use the linked guides below. Additional roadmap opportunities (not current features): expand to other universities through configurable adapters and isolated indexes; build an administrative review interface; add ingestion health metrics and alerts; establish reproducible cost/latency baselines; evaluate task-specific GPT models for extraction, intent understanding and grounded generation before integration.

Current coverage is limited to available MAKAUT notices. External service quotas, hosting cold starts, changed portal markup and OCR quality can affect results. The current bearer-ID session model is not a substitute for authentication or a full security audit.

## 11. Documentation and feedback

| Guide | Read more |
| --- | --- |
| Notice acquisition | [Module 1](backend/Module1/README.md) |
| Document processing | [Module 2](backend/Module2/README.md) |
| Vector knowledge base | [Module 3](backend/Module3/Readme.md) |
| Conversational RAG | [Module 4](backend/Module4/README.md) · [Reliability fixes](backend/Module4/README_FIXES.md) |
| Operations and deployment | [Backend/API](backend/README.md) · [Scheduler](backend/scheduler/README.md) · [Frontend](frontend/README.md) |
| Model artifacts | [Checkpoint guide](checkpoints/README.md) · [GPT architecture](docs/LLM_ARCHITECTURE.md) |
| Reliability and evaluation | [Evaluation guide](backend/evaluation/README.md) · [GitHub Actions](https://github.com/FarhaN400/UniAi/actions) |

Feedback is welcome, particularly on retrieval relevance, citation accuracy, OCR reliability, session isolation and scalable ingestion. For a reproducible issue, include a question, the expected official source, the actual behavior and the backend revision if available. Do not include secrets, private conversation IDs or personal student information.

## Author

**Farhan Akhtar** — B.Tech Computer Science & Engineering, MAKAUT, West Bengal.

[GitHub profile](https://github.com/FarhaN400) · [UniAI web app](https://uniai.imfarhan-kol.workers.dev/)

---

*UniAI is an independent educational project. The official university circular remains the authoritative source for academic decisions.*
