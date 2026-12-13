# Module 4 — Reliability improvements and regression guide

[Module 4 architecture](README.md) · [Backend](../README.md) · [Live evaluation](../evaluation/README.md)

This is a code-oriented record of current safeguards and how to verify them. It is not a release certification or a claim that every historical failure is eliminated.

| Failure mode | Implemented mitigation | Verification target |
| --- | --- | --- |
| Wrong admission exam or year | Explicit topic/session/date scoping and source enforcement in retrieve.py and academic_scope.py | Correct source or abstention |
| General search incorrectly becomes latest-only | Intent-specific temporal routing in main.py and query_understanding.py | Preserve topic search unless recency is requested |
| Follow-up selects wrong item | Stored ordered list and ordinal resolution | Second/last item remains tied to original list |
| Topic switch reuses old evidence | Explicit topic/year switch clears incompatible active notice | New search does not cite stale hostel/exam/admission record |
| Year interpreted as notice count | Deterministic count/ordinal parsing | Four-digit years remain time scope |
| Slow per-vector record lookups | Bulk MongoDB hydration via $in | Check query counts and measured latency |
| Sparse metadata on older notices | Broad vector fallback and document scope validation | Missing year metadata does not imply unrelated-year answer |
| Unsupported amounts, dates or links | Original evidence reference validation | Unsupported numerical or URL claims rejected |
| Application fee confused with admission fee | Specialized fee evidence and labels | No category substitution |
| Generic document list invented | Specialized required-document evidence | Only source-supported requirements |
| Compulsory subject misinterpreted | Eligibility guard | Preserve mandatory vs optional distinction |
| Incomplete comparison or notice overview | Independent evidence selection; optional LLM repair | Each supported facet and compared source retained |
| Stale source links displayed | API returns per-turn records; frontend uses selected/latest assistant turn | No inherited citations on unrelated answers |
| Concurrent requests or repeated retry | Durable session leases and recent request IDs | No duplicate turn for same request; 409 on conflicting reuse |

## Implementation notes

Semantic retrieval uses a bounded 30–80 vector candidate pool, a MongoDB lexical candidate path and reciprocal rank fusion. Broad fallback is not a guarantee of full historical coverage. The LLM classifier and repair paths are opt-in via UNIAI_USE_LLM_CLASSIFIER and UNIAI_ENABLE_LLM_REPAIRS. The normal answer model uses Groq (openai/gpt-oss-20b by default).

The evidence catalog is assembled from stored notice fields and relevant extracted text. Model-supplied references must resolve to that original catalog. Structural and lexical checks reduce unsupported claims but do not prove semantic entailment. Original PDFs remain authoritative.

## Regression commands

From repository root in a suitable Python environment:

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_release_guard.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_live_50_fixes.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_final_live_batch.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_academic_scope.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_document_evidence.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_fee_evidence.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_high_priority_batch.py' -v
PYTHONPATH=backend python -m unittest discover -s backend/tests -p 'test_remaining_bugs.py' -v
```

See [CI workflows](../../.github/workflows/) for the exact configured gates and [backend tests](../tests/) for test fixtures. Some local imports may require development configuration. Inspect test setup before executing against live credentials.

## Release review

1. Run relevant offline regressions and frontend source/retry tests.
2. Deploy the intended revision; check the /health revision rather than only HTTP 200.
3. Run the four previously problematic source questions Q03, Q17, Q23, Q24 as described in the evaluation guide.
4. Compare returned sources and claims with the original PDFs before expanding to the 50-question run.
5. Record failures, source identity, exact revision and reproduction steps; add a synthetic regression where feasible.

Use UNIAI_DEBUG=1 for development diagnostics. Logs may include question/evidence details; avoid exposing private data or secrets. No test pass counts or live performance scores are asserted in this document.
