# Module 4 — Conversational retrieval-augmented generation

[Project overview](../../Readme.md) · [Previous: vector indexing](../Module3/Readme.md) · [Reliability history](README_FIXES.md) · [Evaluation](../evaluation/README.md)

## Purpose

Module 4 translates natural-language MAKAUT notice questions into relevant document evidence and answers. It combines deterministic routing, scoped hybrid search, conversational state and model-assisted generation rather than treating an LLM as a source of university facts.

```mermaid
flowchart TD
  A["Question + conversation state"] --> B["Scope and intent"]
  B --> C{"Route"}
  C -->|Casual / unsupported| D["Direct response"]
  C -->|Ordinal / active notice| E["Prior notice records"]
  C -->|Temporal| F["MongoDB chronology"]
  C -->|Topic / semantic| G["Pinecone + MongoDB hybrid"]
  F --> H["Scoped evidence"]
  G --> H
  E --> H
  H --> I{"Supported direct answer?"}
  I -->|Yes| J["Deterministic formatter"]
  I -->|No| K["Groq claim generation"]
  K --> L["Server-side evidence validation"]
  L --> M["Accepted claims or safe fallback"]
  D --> N["Persist conversation turn"]
  J --> N
  M --> N
```

## Code map

| File | Role |
| --- | --- |
| [main.py](main.py) | ask_uniai entry point, routing, formatting, comparisons and response generation |
| [query_understanding.py](query_understanding.py) | Intent contract, deterministic parser, optional LLM classifier, topic switches |
| [conversation_state.py](conversation_state.py) | Active notice, previous ordered lists, answer records, bounded history |
| [../retrieve.py](../retrieve.py) | Temporal, hybrid and flexible retrieval; scope enforcement |
| [../academic_scope.py](../academic_scope.py), [../notice_dates.py](../notice_dates.py) | Academic-session and official-date interpretation |
| [evidence.py](evidence.py) | Evidence bundles, validation, source serialization |
| [document_utils.py](document_utils.py), [fee_utils.py](fee_utils.py) | Specialized direct evidence handling |
| [prompt.py](prompt.py) | Grounded answer prompt |
| [../session_persistence.py](../session_persistence.py) | Durable session persistence at the API boundary |

## Query understanding

The typed intent contract has nine categories: casual_chat, latest_notices, today_notices, yesterday_notices, notice_search, topic_search, notice_followup, ordinal_followup and multi_notice_followup. It also carries standalone query text, retrieval/context flags, temporal scope, count, ordinal, year, topic and requested field.

By default ask_uniai uses the deterministic parser. Set UNIAI_USE_LLM_CLASSIFIER=1 to opt into model classification with deterministic fallback. A newly named topic or academic year can invalidate an active notice; asking about "the second one" selects the prior ordered result instead of searching for unrelated notices.

Pure date requests use official notice dates and Asia/Kolkata calendar interpretation. An academic session such as 2025–26 is not equivalent to every notice mentioning 2026.

## Hybrid retrieval

Temporal queries use chronological MongoDB records. Semantic retrieval searches Pinecone and hydrates candidates with a bulk MongoDB lookup; it also discovers lexical candidates in MongoDB. The vector candidate pool is bounded (30–80 depending on requested top_k). Year-filtered vector search can broaden when hits are scarce, followed by scope checking.

Dense and lexical ranks are combined using reciprocal rank fusion. Conceptually, RRF rewards records ranked highly by either signal:

```text
RRF(record) = sum over rankings of 1 / (k + rank(record))
```

Explicit year, session, issue date, exam topic and admission-round constraints help distinguish similar notices. Flexible retrieval and source-scope enforcement add targeted paths for document, assessment and admission questions. Vector hits are hydrated from current processed records; an explicitly stale indexing flag excludes a dense hit. The answer should not substitute a different academic session merely to produce a result.

## Evidence grounding and direct answers

The engine prefers deterministic answers for fields and lists when suitable. Otherwise it constructs evidence references from selected records and asks Groq for atomic claims. The validator looks up references in server-side evidence rather than trusting model-generated quotations.

Checks include:

- A claim must identify one known notice and valid evidence references belonging to that notice.
- Significant numbers, date months, percentages, currencies and URLs must be supported by the referenced text/record.
- Selected exam-specific terms and negative/absence assertions must be established by evidence.
- Specialized fee, document and eligibility paths distinguish categories and compulsory subjects.

Only accepted claims are rendered through the supported-claim path; insufficient evidence leads to missing-information guidance or a safe fallback. A comparison may combine independently grounded notices. Optional repair generation is controlled by UNIAI_ENABLE_LLM_REPAIRS (off by default).

**Limit:** lexical and structural validation is not semantic entailment. A plausible statement can still misinterpret a table, relationship or OCR error. Source links allow inspection but do not guarantee correctness.

## Conversation state

The default history window is five turns with up to 25 stored turns. State maintains the ordered last notice list, active notice and previously cited records, and can record an explicitly supplied name. It is isolated per conversation at the API layer. The CLI uses its local conversational state; the FastAPI service supports MongoDB-backed leases and request replay.

Example prompts, not verified live outputs:

| Turn | Expected behavior |
| --- | --- |
| Show the latest 3 notices | Return a chronological list |
| Explain the second one | Select item 2 from that list |
| What is its deadline? | Use active notice evidence, or report unknown |
| Now find JELET notices for a different year | Clear incompatible active context and search again |

## Run and configure

Install API requirements in a Python 3.11 environment; configure MongoDB, Pinecone and Groq in the ignored root .env. The answer model is Groq's openai/gpt-oss-20b by default. Unlike Module 2, this module does not select Ollama via LLM_PROVIDER.

```dotenv
MONGO_URI=your_development_mongodb_uri
PINECONE_API_KEY=your_key
GROQ_API_KEY=your_key
GROQ_MODEL=openai/gpt-oss-20b
UNIAI_USE_LLM_CLASSIFIER=0
UNIAI_ENABLE_LLM_REPAIRS=0
UNIAI_GROQ_TIMEOUT=18
UNIAI_CLASSIFIER_TIMEOUT=10
UNIAI_DEBUG=0
```

```bash
python -m pip install -r backend/requirements-api.txt
python backend/Module4/main.py
# Optional diagnostic mode (avoid exposing sensitive logs)
UNIAI_DEBUG=1 python backend/Module4/main.py
```

Commands make real database/search/model calls when used with live services. Use development resources.

## Quality and next steps

Run the offline regression suites documented in the [backend guide](../README.md), followed by the opt-in [live evaluation](../evaluation/README.md). Prioritize exact notice identity, session matching, fee categories, document lists, source correctness, missing information and six-turn conversation consistency.

Future work: labelled retrieval metrics, semantic claim entailment evaluation, adversarial prompt tests, latency/cost baselines and more robust comparison coverage. Do not equate a successful API response or valid citation URL with factual accuracy.


## Student-specific applicability (eligibility reasoning)

`applicability.py` is a separate fast path for questions such as "My friend
is in seventh semester; is she applicable?" It keeps the current notice in
conversation context and removes student-profile semester terms from policy
retrieval. A new named subject still overrides the active notice. If no
policy can be identified, it asks for the scheme/notice rather than
answering from an unrelated document.

The handler distinguishes a matched condition from overall eligibility.
Simple, explicitly stated single-semester restrictions and unqualified
Class XII minimum percentages can be compared against the student's stated
facts. Categorical comparisons use actual saved PDF/OCR text rather than
the generated summary. Disbursement milestones, ambiguous conditions and
missing rules do not establish ineligibility. Unsupported or partially
specified conditions produce conditional guidance, not a fabricated yes/no.

### Reviewed supplementary guidelines

Some university announcements refer to a separate government guideline
which is not present in the linked PDF. `reviewed_guidelines.json` holds
manually reviewed, narrowly scoped document associations with source links,
review dates, and paraphrased conditions. The initial entry connects the
17 December 2026 MAKAUT Bhagini Nivedita Uchchashiksha Britti announcement
to the college-hosted copy of the original West Bengal Gazette notification
222-EH/CG/4C-01/2026. It expressly leaves the later-semester transitional
case unresolved and recommends checking the institution's nodal officer.
Age is evaluated at admission, not current age.

The association is checked against the exact university notice URL, title,
reference and issue date when present. Only the reviewed supplementary
URL may be attached to the API response; it is labeled separately in the
source panel, and the evaluation runner accepts only registered companion
URLs. This is not unrestricted web retrieval or automatic ingestion. Review
and update the association if a notice changes or newer rules are issued.
The companion link is included in the answer so history retains the source
even when persisted notice references are rehydrated from MongoDB.

Run the existing network-free accuracy suite:

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -p test_answer_accuracy_routing.py -v
```

Fixtures cover contextual and standalone questions, explicit and unknown
semester requirements, payment milestones, marks thresholds, age at admission,
and changed notice identity. These tests do not establish a live eligibility
decision or a production accuracy benchmark.
