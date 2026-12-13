# UniAI frontend — Conversational academic workspace

[Web app](https://uniai.imfarhan-kol.workers.dev/) · [Project overview](../Readme.md) · [Backend API](../backend/README.md)

![UniAI web interface](../assets/frontend-preview.png)

## Purpose

The React application gives students a chat interface for official notice questions and direct access to supporting PDFs. It is a presentation and interaction layer: university facts and evidence checks are produced by the backend, not by the browser.

## Architecture

```mermaid
flowchart LR
  U["Student"] --> C["Composer / Chat"]
  C --> A["App state and request IDs"]
  A --> B["API client"]
  B -->|POST /api/chat| F["FastAPI"]
  F -->|answer + sources| A
  A --> M["FormattedMessage / SourcePanel"]
  A <--> L[("Browser localStorage")]
```

| File | Responsibility |
| --- | --- |
| [src/App.jsx](src/App.jsx) | Navigation, conversation state, send/retry orchestration |
| [src/pages/Chat.jsx](src/pages/Chat.jsx) | Message display, source chips, progress feedback and retry UI |
| [src/components/FormattedMessage.jsx](src/components/FormattedMessage.jsx) | Markdown-like formatting, safe URL normalization, PDF badges, list numbering |
| [src/components/SourcePanel.jsx](src/components/SourcePanel.jsx) | Source drawer |
| [src/components/Composer.jsx](src/components/Composer.jsx) | Text input and send interaction |
| [src/components/Sidebar.jsx](src/components/Sidebar.jsx) | Navigation and chat list |
| [src/pages/Home.jsx](src/pages/Home.jsx), [src/pages/History.jsx](src/pages/History.jsx), [src/pages/Settings.jsx](src/pages/Settings.jsx) | Home prompts, history and preferences |
| [src/lib/api.js](src/lib/api.js) | API base configuration, request, timeout and response checks |
| [src/lib/retry.js](src/lib/retry.js), [src/lib/sources.js](src/lib/sources.js) | Retry eligibility and per-message source selection |
| [src/lib/storage.js](src/lib/storage.js) | Browser storage, theme and ID generation |

## User experience and reliability

The interface provides selectable conversations, locally stored history, light/dark theme, prompt starters, formatted answers and links to university resources. Citation chips and the source drawer render the sources associated with a particular assistant turn. They do not inherit older citations when a new answer has no sources.

The client uses a **120-second timeout**, allowing time for cloud cold starts and inference. Progress labels and elapsed time are client-side feedback, not live telemetry of actual backend execution stages. A request is ordinary JSON REST, not a streaming token response.

Retry is permitted only for the latest unanswered matching user message and reuses its message ID as request ID. The backend can replay an identical request without appending a duplicate turn. Secure browser random IDs are preferred; the legacy fallback is not appropriate as strong authentication.

## Setup

Use Node.js 22 (the version used by CI), npm and the backend configured according to its guide.

```bash
# From repository root
cd frontend
npm ci
cp .env.example .env
```

Set in frontend/.env:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
```

```bash
npm run dev
```

Open http://localhost:5173. The dev server binds to 0.0.0.0; LAN usage also requires a reachable backend and appropriate CORS settings.

If the API base is empty, the UI explicitly enters frontend-only demo mode, which returns explanatory sample text and the notice-board link. A configured but unreachable API is an error, not an automatic fallback to fake answers.

## API exchange

POST /api/chat sends question, conversation_id and optionally request_id. The response contains answer, sources and conversation_id. The client checks the answer type, normalizes valid source URLs and handles network errors.

Illustrative request:

```json
{
  "question": "Show the latest 3 notices",
  "conversation_id": "a4a69790-03bc-442a-9063-81108537dbd0",
  "request_id": "request-1"
}
```

Source objects contain title, url and date when known. The actual content depends on ingested notices; no fabricated example deadline is included. See the [backend API contract](../backend/README.md) for status codes and session behavior.

## Build and deployment

```bash
npm run build
npm run preview
```

The build produces dist/. [wrangler.jsonc](wrangler.jsonc) configures Cloudflare Workers static assets with single-page-application fallback. Set VITE_API_BASE_URL to the correct public backend URL at build time; configure the backend's allowed origins for the deployed frontend. The API itself is separate from the static asset configuration.

## Security and privacy boundaries

The frontend accepts HTTP(S) links and rejects unsafe link schemes in the formatter. External links use noopener/noreferrer. These are useful safeguards, not a complete XSS audit. Never put MongoDB, Pinecone or Groq credentials in VITE_ variables because browser bundles expose them.

Conversation history and theme are stored in localStorage. Local deletion is not a server-side erasure request; backend sessions have their own TTL. Avoid putting sensitive personal information in shared-browser chats. Session IDs are bearer identifiers rather than authenticated accounts.

## Verification

```bash
node --test tests/retry.test.mjs tests/sources.test.mjs
npm run build
```

Review [frontend security CI](../.github/workflows/frontend_security.yml) and [remaining reliability CI](../.github/workflows/remaining_reliability_tests.yml). Manually check mobile/desktop layout, source selection, unsafe link handling, retry behavior, theme/history and empty API demo mode.

Future improvements: accessibility testing, stronger authentication/privacy controls, real backend progress telemetry, and measured frontend/API performance. No browser compatibility or security certification is claimed.
