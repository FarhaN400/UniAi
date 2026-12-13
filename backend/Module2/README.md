# Module 2 — PDF processing and structured document intelligence

[Project overview](../../Readme.md) · [Previous: acquisition](../Module1/README.md) · [Next: indexing](../Module3/Readme.md)

## Purpose

University notices may be born-digital PDFs or image scans. Module 2 extracts usable text, converts it into a validated structured record, and stores the result for later retrieval. It retains raw extracted text so the answer engine can inspect evidence beyond the summary.

```mermaid
flowchart TD
  A["Eligible MongoDB notice"] --> B["Atomic claim / processing"]
  B --> C["Bounded PDF download + SHA-256"]
  C --> D["pypdf native text"]
  D --> E{"Usable digital text?"}
  E -->|No| F["300 DPI Tesseract OCR"]
  E -->|Yes| G["Normalize text"]
  F --> G
  G --> H{"Over 7000 characters?"}
  H -->|Yes| I["Chunk extraction and merge"]
  H -->|No| J["Single extraction"]
  I --> K["Pydantic structured data"]
  J --> K
  K --> L{"Needs review?"}
  L -->|Yes| M["review_required"]
  L -->|No| N["processed"]
  M --> O["Human review CLI"]
  O -->|Approved| N
  N --> P["Module 3"]
```

## Implementation map

| File | Responsibility |
| --- | --- |
| [main.py](main.py) | Download, hash, provider configuration, leases, chunking, persistence |
| [ocr.py](ocr.py) | Native extraction, image conversion, OCR and cleanup |
| [schema.py](schema.py) | Pydantic V2 contracts |
| [prompt.py](prompt.py) | Extraction prompt and output parser |
| [review_workflow.py](../review_workflow.py) | Approval/rejection validation |
| [review_notices.py](../scheduler/review_notices.py) | Human review command-line interface |

## Text extraction

The downloader accepts official HTTPS MAKAUT URLs, uses a temporary local PDF, enforces a 25 MiB size bound and verifies PDF content. The temporary file is removed in a finally block.

Native pypdf extraction is attempted first; the OCR utility accepts direct text longer than 80 characters. Otherwise it renders pages through Poppler at 300 DPI, converts to grayscale, applies 1.5× contrast and calls Tesseract (`--oem 3 --psm 6`). If no usable text is returned, the processing wrapper attempts OCR and fails explicitly if both paths are empty.

Normalization includes whitespace cleanup, common misread time patterns, numeric date repairs and removal of isolated logo artifacts. These heuristics are not a guarantee of perfect OCR; mixed image/text pages, tables, poor scans and ambiguous characters remain challenging.

## Structured contract

`NoticeSchema` forbids extra keys. The schema supports these 12 fields:

| Field | Type / role |
| --- | --- |
| notice_type | Examination, Admission, Scholarship, Discipline, Administrative, Academic Calendar or General |
| title | String |
| reference_no, issue_date, target_audience | Nullable strings |
| important_dates | Object with nullable start_date and last_date |
| fees | Nullable amount/currency/type within an object; type distinguishes application, admission, registration, examination, tuition, processing, counselling or other |
| action_required | Nullable string |
| required_documents | List of strings; defaults to empty for older data |
| key_points | List of strings |
| issued_by | Nullable string |
| summary | String |

Fee amounts accept numeric/string inputs normalized to strings; boolean amounts are rejected. Null or empty fields do not establish that a requirement is absent in the original document. Structural validation cannot establish factual correctness.

## Long-document strategy

Documents above 7,000 characters use paragraph-oriented chunking with a 2,500-character target. Each chunk undergoes extraction and the results are merged deterministically. Conflicting fields may produce verification warnings. Long notices require manual review by default; enabling auto-approval still checks merge-warning text.

This trades immediate coverage for safer indexing. Reviewers should inspect the original PDF, the raw extraction and the merged data. A new PDF revision invalidates earlier approval.

## State and failure recovery

The worker uses MongoDB find_one_and_update to claim an eligible notice, changes status to processing and increments its attempt counter. Eligible records are new, retry-due failed, or abandoned processing records older than one hour, subject to the attempt cap.

Failures record an error, timestamp and retry time using exponential backoff (15 minutes × 2^(attempt−1), capped at 480 minutes). Invalid PDFs can be retried before quarantine. The default maximum is four attempts. Successful extraction stores raw_text, structured_data, pdf_sha256, extraction_model, timestamps and review/index flags. Indexing is a separate step.

## Provider and setup

Use Python 3.11, Tesseract, Poppler and ingestion dependencies:

```bash
python -m pip install -r backend/requirements-phase5.txt
```

Root .env example (placeholders only):

```dotenv
MONGO_URI=your_development_mongodb_uri
LLM_PROVIDER=groq
GROQ_API_KEY=your_key
GROQ_MODEL=openai/gpt-oss-20b
SYNC_PROCESS_LIMIT=3
SYNC_MAX_ATTEMPTS=4
AUTO_APPROVE_LONG_NOTICES=0
```

For local extraction, use `LLM_PROVIDER=ollama` and `OLLAMA_MODEL=qwen3:4b-instruct`, with Ollama running and its model pulled. The standalone extractor defaults to Ollama if the provider is unset. The scheduled job explicitly selects Groq. The chat service uses its own Groq integration.

```bash
# From repository root; standalone script explicitly processes up to 2 notices.
python backend/Module2/main.py
# Full configured batch, including indexing:
python backend/scheduler/sync_notices.py
# Inspect human review queue:
python backend/scheduler/review_notices.py list --limit 10
```

Use development resources: these operations write records, download documents and may consume model quota.

## Evaluation

Review native and OCR results against original PDFs, verify field extraction and fee category, exercise empty/invalid PDF handling, check retry recovery and ensure unapproved long notices are excluded from retrieval. For review commands and operational limits see the [scheduler guide](../scheduler/README.md).

Potential next steps: per-field extraction precision/recall, table-aware parsing, mixed-page extraction, OCR confidence reporting and a review dashboard. No accuracy score is asserted without a labelled dataset.
