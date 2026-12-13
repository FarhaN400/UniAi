# Module 1 — Notice acquisition and revision tracking

[Project overview](../../Readme.md) · [Next: document processing](../Module2/README.md) · [Scheduler](../scheduler/README.md)

## Purpose

Module 1 converts the MAKAUT official notice board into a durable processing queue. Its responsibility is discovery and identity management, not understanding the PDF. Separating these tasks enables inexpensive repeated discovery and independent retry of extraction and indexing.

**Input:** [official notice board](https://makautwb.ac.in/page.php?id=340). **Output:** MongoDB records in `university_assistant.university_documents`.

## Architecture

```mermaid
flowchart TD
  A["MAKAUT HTML"] --> B["Requests + BeautifulSoup"]
  B --> C["Normalize URL and validate host"]
  C --> D["SHA-256 URL identity"]
  D --> E["Idempotent MongoDB upsert"]
  E --> F["New notice queue"]
  E --> G["Oldest checked PDF sample"]
  G --> H{"Content hash changed?"}
  H -->|Yes| F
  H -->|No| I["Refresh check timestamp"]
```

## Discovery and identity

[ scrapper.py ](scrapper.py) fetches the HTML with a 25-second timeout and selects `a.text-danger[href]`. Relative links are resolved against the MAKAUT base URL; empty titles, duplicate URLs and non-official HTTPS hosts are excluded. An adjacent image can indicate the site's NEW flag. This flag is not a trustworthy publication date.

If no notices are found, the function raises an error so a change in portal markup is not mistaken for a successful empty sync.

```python
notice_id = hashlib.sha256(url.encode("utf-8")).hexdigest()
```

The unique MongoDB index on `notice_id` and `$setOnInsert` preserve the original detection timestamp and processing state. Repeated discovery refreshes `last_seen_at` and `flagged_new_on_site` instead of creating a duplicate or resetting a processed record.

## Same-URL PDF updates

The notice ID identifies the URL; `pdf_sha256` identifies the downloaded bytes. The two hashes solve different problems.

1. Select records in processed or review-required status that have an existing PDF hash, ordered by oldest content check.
2. Stream each official PDF in 64 KiB chunks; enforce a 25 MiB maximum and check the PDF signature.
3. Compare the computed digest with the stored digest.
4. If it differs, conditionally reset status to new, indexing to false, processing attempts to zero, and remove previous review approval metadata.
5. If unchanged, refresh the check timestamp. Count and report download/check errors separately.

The changed record keeps its original ID; Module 2 persists the replacement content hash and Module 3 refreshes the index. The conditional MongoDB update protects against overwriting a concurrently changed status or digest.

**Freshness trade-off:** the production workflow configures three revision checks every three hours, nominally 24 checks per day. A stable backlog of N eligible documents takes approximately N/24 days to revisit under ideal execution. Failures, scheduling delays and missing legacy hashes can extend the interval. A change to the URL creates a new identity; identical content at different URLs is not deduplicated by the URL hash.

## Data contract

| Field | Meaning |
| --- | --- |
| notice_id | SHA-256 of normalized absolute URL |
| title, url | Portal metadata and official source |
| detected_at, last_seen_at | First discovery and latest observation (UTC) |
| flagged_new_on_site | Portal presentation flag |
| status | Initially new, or invalid for known invalid IDs |
| processing_attempts | Initial zero; managed by Module 2 |
| pinecone_indexed | False until successful indexing |
| pdf_sha256 | Content digest populated after extraction/backfill |
| last_content_checked_at | Last successful content check |
| content_change_detected_at | When a changed digest was detected |

The broader lifecycle is new → processing → processed or review_required; failures can retry or become invalid. Index eligibility is handled downstream.

## Run and inspect

Use Python 3.11, the ingestion dependencies and a development MongoDB URI in the ignored root .env. Commands from repository root:

```bash
python -m pip install -r backend/requirements-phase5.txt
python backend/Module1/scrapper.py
```

The standalone command runs discovery only. The scheduled pipeline performs discovery and revision checks together:

```bash
python backend/scheduler/sync_notices.py
```

The latter writes to MongoDB/Pinecone and can consume model quota. For missing historical digests, use the [read-only baseline and hash backfill tools](../scheduler/README.md) before applying changes.

## Verification and limitations

Review the discovery counts, unique index, stable detection timestamps, repeated-run behavior, same-URL changed/unchanged cases and handling of malformed PDFs. The [isolated cloud integration workflow](../../.github/workflows/phase5_cloud_e2e.yml) provides a separate end-to-end path. These are verification targets, not claimed test results.

Future improvements: conditional HTTP requests where validators are reliable, prioritization of recent/high-impact notices, robust portal adapters, and measured revision detection lag. SHA-256 confirms byte equality, not document correctness or publication time.
