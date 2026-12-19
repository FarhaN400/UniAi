# UniAI — 50-question evaluation and release verification

[Project overview](../../Readme.md) · [RAG implementation](../Module4/README.md) · [Regression guide](../Module4/README_FIXES.md)

This folder contains the 50-question evaluation promised after fixing the
original 12 issues. The questions cover nine categories: retrieval (8),
recent/dated notices (6), deadlines/academic sessions (6), fee/eligibility
(6), required documents (6), six-turn follow-ups (6), comparison (4),
missing information (4), and out-of-scope requests (4).

## What's ready

- `questions_50.json`: 50 distinct prompts, grouped by topic, with the
  behavior that reviewers should check.
- `run_50.py`: **opt-in** real `POST /api/chat` evaluation. One conversation
  is reused across the six follow-up questions; all other questions start
  fresh. Uses unique request IDs. It records HTTP status, duration,
  responses, PDF sources and whether URLs use MAKAUT's official HTTPS domain.
- `results_50.csv`: produced locally when you run the command (not stored
  in GitHub).

## Verify the Render revision before evaluating

The Render **/health** endpoint reports the public source commit in `revision`
(from Render's built-in `RENDER_GIT_COMMIT`). This prevents an old deployment
from masquerading as a failed fix. Merge the patch, update your working copy,
then confirm the running backend revision before making any billable requests.

```bash
/usr/bin/git pull --ff-only origin main
REV=$(/usr/bin/git rev-parse --short=12 HEAD)
curl -fsS https://uniai-backend-1isk.onrender.com/health
```

The `revision` field must begin with `$REV`. If it does not, inspect
the active commit under **Render > your backend > Deploys**. A 200 health
response alone does not verify which GitHub commit was deployed.

First run only the four previously incorrect-source questions:

```bash
python3 backend/evaluation/run_50.py \
  --base-url https://uniai-backend-1isk.onrender.com \
  --expect-revision "$REV" \
  --only Q03 Q17 Q23 Q24 \
  --run-live \
  --out backend/evaluation/results_4_release_smoke.csv
```

Inspect the CSV for unrelated notice sources. Specifically: Q03 must not
cite anti-ragging/refund notices, Q17/Q24 must not cite generic lateral
registration as a JELET-specific notice, and Q23 must not cite a hostel
allotment notice. Incomplete results must clearly report what is unknown
rather than inventing requirements.

## Run the full evaluation AFTER deployment verification

```bash
python backend/evaluation/run_50.py \
  --base-url https://YOUR-DEPLOYED-FASTAPI-HOST \
  --expect-revision "$REV" \
  --run-live \
  --out backend/evaluation/results_50.csv
```

This makes **50 actual backend calls**, consuming AI and Pinecone quota; don't
run it as a GitHub CI gate. It requires a reachable backend, processed real
MAKAUT notices and MongoDB persistence for multi-turn testing. If your backend
is private, run from a machine allowed to access it.

## How to grade

The script **does not automatically claim 50/50 correctness**. URL validity
and response collection alone cannot prove that a required document, fee, date
or qualification actually appears in the correct official notice. For each
row, compare the answer and source against the original official PDF.

Change `manual_verdict` from `not_reviewed` to `pass` or `fail`, and write
the actual issue in `reviewer_notes`. Retest every failed case after it is
corrected, including the whole six-question conversation flow.

A missing or discontinued real notice is not grounds for manufacturing an
expected answer. A safe "no matching processed notice" answer may be
correct if the exact source is not present.

CI runs synthetic unit tests without network/model quota. The full live
evaluation must be initiated intentionally after deployment, then reviewed
against the original university PDFs. A 50/50 HTTP success rate does not
establish factual accuracy.


## Proposed measurement protocol

Use a versioned question set and manually labelled relevant notice IDs/URLs and reference facts. Save the code revision, dataset snapshot/date, inference model and run conditions. Separate retrieval-only diagnostics from end-to-end answers.

| Metric | Definition / interpretation |
| --- | --- |
| Recall@k | Relevant labelled notices in top k divided by all labelled relevant notices |
| MRR | Mean reciprocal rank of the first relevant notice; zero if none |
| Citation precision | Supporting returned citations divided by all returned citations, graded against the question and answer |
| Claim factuality | Supported checkable claims divided by all checkable claims |
| Abstention quality | Correct abstentions on unanswerable questions, plus unnecessary abstentions on answerable questions |
| Latency | p50/p95 of completed requests; report failures/timeouts separately |
| Freshness | Publication-to-index or revision-to-reindex lag; requires separate ingestion timestamps |

These are recommended metrics, not scores already produced by the runner. Retrieval rankings and claim-level labels require additional instrumentation or human review. A cited source can be official and still be irrelevant. For multi-turn evaluation, also verify that each answer uses the correct active notice and does not inherit unrelated citations.

Report numerator, denominator, exclusions and failure categories. Do not combine failed requests, abstentions and factual errors into an unexplained single accuracy number. Keep result files with reproducible run metadata; remove private conversation IDs and sensitive data before publishing. No live run or accuracy score is asserted here.


## Score reviewed results

After manually checking the exact cited PDFs, fill in the CSV review columns:
- `manual_verdict`: `pass` or `fail` for a completed answer.
- `supported_citations`: count of distinct cited URLs that actually support the answer; leave blank if unreviewed.
- `checkable_claims` and `supported_claims`: count factual assertions and those backed by the cited evidence; leave both blank when unreviewed.

Then run:

```bash
python backend/evaluation/score_results.py backend/evaluation/results_50.csv
```

The report separates HTTP success, human review coverage, answer pass rate,
citation precision, claim factuality and successful-request latency (nearest-rank
p50/p95). Blank review cells do not become zero or a passing grade; each score
shows its denominator. A null rate means there is no reviewed denominator.
Retrieval Recall@k and MRR still need labelled relevant notice IDs and the
actual pre-generation retrieval rankings; final citations alone are not a
retrieval benchmark.

Run the offline answer-routing and evidence regressions with:

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_answer_accuracy_routing.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_evaluation_scores.py' -v
```

These tests use synthetic notices and fake services. They do not establish
production answer accuracy.
