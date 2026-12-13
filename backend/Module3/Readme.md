# Module 3 — Semantic knowledge base and vector indexing

[Project overview](../../Readme.md) · [Previous: extraction](../Module2/README.md) · [Next: conversational RAG](../Module4/README.md)

## Purpose

Module 3 bridges structured MongoDB notices and Pinecone semantic search. It builds one retrieval representation per eligible notice and uses Pinecone's integrated embeddings. MongoDB remains the authoritative record store; vector similarity is a candidate-generation signal, not factual evidence.

```mermaid
flowchart LR
  A[("MongoDB processed notices")] --> B["Quality and index filter"]
  B --> C["Build retrieval text"]
  C --> D["Attach ID, title, URL, type, year"]
  D --> E[("Pinecone uniai / notices")]
  E -->|Successful upsert| F["Conditional MongoDB index flag"]
```

## Source files

- [main.py](main.py): builds retrieval text, extracts year metadata, upserts vectors and records indexing status.
- [search.py](search.py): standalone semantic-search diagnostic, deduplicating returned hits by normalized title.
- [../retrieve.py](../retrieve.py): production hybrid retrieval and record hydration; distinct from the diagnostic script.

## Retrieval representation

The text combines structured title, notice type, summary, action required, key points, required documents, start/last dates and labelled fee amount. Empty values are omitted. Example (illustrative, not an official notice):

```text
Illustrative admission reporting notice
Admission
Candidates should follow the reporting instructions.
Required document: [document explicitly named in source]
Last date: [date from source]
Application fee: [amount from source]
```

This design helps natural-language questions match relevant notices even without exact titles. It does not embed every page or guarantee coverage of every fact; raw text remains in MongoDB.

## Index contract

| Item | Configuration |
| --- | --- |
| Index | uniai |
| Namespace | notices |
| Embedding | Pinecone integrated text embedding |
| Text field mapping | text |
| Record ID | notice_id (stable URL-derived hash) |
| Metadata | title, notice_type, url, optional year |

The year is extracted from structured issue_date, falling back to structured title. This is a calendar/year hint, not a complete academic-session classifier. The production retriever also applies scope checks against document content.

## Idempotency and quality gate

The indexer accepts processed notices with structured objects and excludes records with quality_review_required=true. Normally it skips records already marked indexed. Reindexing is supported by the Python function parameter.

An upsert uses the same stable ID for an updated notice. After Pinecone succeeds, a conditional MongoDB update matches the record ID, processed status, PDF digest and review flag. If the source changed during indexing, the flag is not set; a later run must repair the vector. This is not a distributed transaction across MongoDB and Pinecone.

## Setup and execution

Use a development MongoDB URI and Pinecone key in the ignored root .env. Provision an integrated-embedding index called uniai with field mapping text; the script connects to the index, it does not create it.

```bash
python -m pip install -r backend/requirements-phase5.txt
# From repository root; indexes all currently eligible records.
python backend/Module3/main.py
# Runs example semantic queries against the configured index.
python backend/Module3/search.py
```

Both commands contact remote services; the first writes vectors and MongoDB flags. To limit indexing to the configured sync batch, use the [scheduler](../scheduler/README.md).

## Verification and engineering trade-offs

Check that a processed notice receives a vector with the same ID, that a pending review notice is skipped, and that revision reprocessing updates the original vector instead of creating another ID. Test missing metadata, empty text, failed upserts and stale-index cases. Raw semantic scores and title deduplication are diagnostics, not citation accuracy or retrieval quality metrics.

Future work: labelled Recall@k/MRR, document/chunk retrieval comparison, embedding model/version tracking, index reconciliation and monitoring. See the [50-question evaluation guide](../evaluation/README.md) for the end-to-end question set.
