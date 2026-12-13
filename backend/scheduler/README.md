# Scheduler — Notice synchronization and operations runbook

[Project overview](../../Readme.md) · [Backend](../README.md) · [Workflow](../../.github/workflows/notice_sync.yml)

## Purpose and schedule

The scheduler is a one-shot batch job, not a continuously running web server. It separates document processing from online chat. GitHub Actions schedules it at **37 */3 * * * (UTC)** and supports manual workflow_dispatch. Cron execution is best-effort, not a freshness SLA.

```mermaid
flowchart TD
  A["Schedule or manual trigger"] --> B["Install Python + Tesseract + Poppler"]
  B --> C["Validate trusted CA chain and settings"]
  C --> D["Temporary Atlas runner IP access"]
  D --> E["Discovery"]
  E --> F["Rotating revision checks"]
  F --> G["Extraction"]
  G --> H["Index eligible records"]
  H --> I["Structured summary + exit status"]
  I --> J["Attempt Atlas access cleanup"]
```

## Actual workflow configuration

| Setting | Scheduled value | Meaning |
| --- | --- | --- |
| SYNC_PROCESS_LIMIT | 3 | Processing slots per run |
| SYNC_INDEX_LIMIT | 10 | Passed to indexer as limit |
| SYNC_RECHECK_EXISTING | 3 | Existing PDF digest checks |
| SYNC_MAX_ATTEMPTS | 4 | Processing attempt cap |
| AUTO_APPROVE_LONG_NOTICES | 0 | Long documents require review |
| LLM_PROVIDER | groq | Extraction provider |
| GROQ_MODEL | openai/gpt-oss-20b | Extraction model |
| Job timeout | 25 minutes | GitHub job cap |

Eight nominal runs/day imply 24 processing slots, up to 80 indexing slots and 24 revision checks/day. These are settings-derived capacities, not observed metrics. The standalone sync orchestrator defaults to 2 revision checks when unset. Avoid a zero index limit: PyMongo cursor.limit(0) means unbounded results, not "disable indexing".

The workflow serializes jobs using a concurrency group, with cancel-in-progress=false. Extraction or indexing failures cause a nonzero exit. Revision errors are reported in the summary but are not by themselves a failure condition. Alert delivery depends on GitHub notification/monitoring settings.

## Secure cloud access

The workflow verifies a fetched GlobalSign intermediate certificate fingerprint and appends it to the trusted CA bundle; TLS remains enabled. It validates required configuration before starting the wrapper.

The Atlas wrapper obtains the runner public IPv4, authenticates via Atlas Admin API OAuth, creates temporary access with a 60-minute expiry, waits for connectivity, runs sync and attempts cleanup in finally. Expiry provides a fallback if cleanup fails. Existing access entries must not be treated as owned by the current job.

| Secret / variable | Location |
| --- | --- |
| MONGO_URI, PINECONE_API_KEY, GROQ_API_KEY | GitHub Actions secrets |
| ATLAS_CLIENT_ID, ATLAS_CLIENT_SECRET | GitHub Actions secrets (Atlas service account credentials) |
| ATLAS_PROJECT_ID | GitHub Actions variable |

Use least-privilege credentials; never commit secrets or put them in frontend environment variables.

## Commands

Use Python 3.11 and install backend/requirements-phase5.txt plus Tesseract and Poppler. All examples below are from repository root. Use development/staging resources; ingestion and review commands can change data.

```bash
# Direct sync when the current machine is already authorized
python backend/scheduler/sync_notices.py
# Cloud-style temporary authorization (requires Atlas credentials)
python backend/scheduler/run_with_atlas_access.py
# Read-only audit and dry-run hash migration
python backend/scheduler/report_pdf_baselines.py --limit 10
python backend/scheduler/backfill_pdf_hashes.py --limit 10
```

Backfill only persists verified hashes with --apply, after matching current extracted text to stored text. Inspect the dry-run before any apply. Baseline reports are CSV files, with default output under backend/phase5_reports.

## Human review

Long documents are not auto-indexed by default. Review the source PDF and extracted fields; inspect merge warnings.

```bash
python backend/scheduler/review_notices.py list --limit 10
python backend/scheduler/review_notices.py show NOTICE_ID
# Only after reviewing the actual source:
python backend/scheduler/review_notices.py approve NOTICE_ID --reviewer "Reviewer" --notes "Verified source and fields"
```

If warnings remain, the CLI requires explicit --acknowledge-warnings where applicable. Reject using the reject subcommand with reviewer and notes. Approvals use optimistic concurrency checks on status and PDF hash, and make the notice eligible for the next indexing run. A revised PDF invalidates old approvals.

## Isolated cloud integration

[phase5_isolated_e2e_test.py](phase5_isolated_e2e_test.py) exercises discovery/extraction/indexing with temporary database and namespace names, verifies the vector, and attempts cleanup. It uses real services and quota; it is not an offline test. The [cloud E2E workflow](../../.github/workflows/phase5_cloud_e2e.yml) and [Atlas wrapper](run_isolated_e2e_with_atlas_access.py) configure access for that path.

## Troubleshooting and observability

| Symptom | Inspect |
| --- | --- |
| No notices discovered | Portal markup and HTTP/TLS failures |
| MongoDB connection failure | IP rule, URI, permissions and Atlas connectivity |
| OCR/extraction failure | Poppler/Tesseract, PDF size/signature, provider errors, retry state |
| Pending review backlog | list/show commands; original notice and extraction warnings |
| Missing vector | processed status, review flag, Pinecone index mapping, index errors |
| Same-URL update not yet reflected | Existing digest, last_content_checked_at, revision batch size and queue |
| Delayed runs | Actions history, concurrency, workflow status, configured limits |

Monitor discovery/new counts, revisions checked/changed/errors, extraction failures, review backlog and indexing outcomes. Measure publication-to-index delay and revision detection lag before claiming freshness. Consider adaptive scheduling and validated conditional HTTP requests as future improvements.
