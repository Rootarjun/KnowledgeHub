# KnowledgeHub

KnowledgeHub is a Python application for assessing insurance claims. It combines a FastAPI service, a Streamlit interface, document retrieval with ChromaDB, and claim assessment and review workflows. The repository includes sample claims, policies, coverage rules, and source documents under `data/`.

## What the project does

- Answers questions about indexed policies, procedures, and historical claims with source chunk citations.
- Checks a sample claim against policy and coverage data, retrieves relevant policy text, calculates a repair estimate, and produces a preliminary report.
- Sends an assessment through policy and evidence specialists and an assessment coordinator before creating a human review request.
- Lets a reviewer approve, reject, override, or request more information. Review decisions and audit events are stored locally.

The included records are synthetic. Assessment output is a recommendation for a human reviewer, and the application does not issue payments.

## Tech stack

| Area | Libraries and components | Purpose |
| --- | --- | --- |
| Interface | Streamlit, Requests | Role based screens and calls to the API |
| API | FastAPI, Uvicorn, Pydantic | HTTP routes, request validation, and response models |
| AI and orchestration | Google Gemini through `langchain-google-genai`, LangChain, LangGraph | Embeddings, answer generation, specialist analysis, and resumable workflows |
| Search | ChromaDB, `rank-bm25` | Persistent vector search and keyword ranking |
| Documents | `pypdf`, `python-docx`, LangChain text splitters | Load and chunk source material |
| Local persistence | JSON, SQLite, ChromaDB | Claims and policies, accounts, reviews and audit, workflow checkpoints, and document index |
| Testing and exploration | pytest, Jupyter | Automated checks and experiments |

## Architecture

```mermaid
flowchart LR
    UI[Streamlit interface] --> API[FastAPI routes]
    API --> RAG[Knowledge assistant]
    API --> WF[Claim workflow]
    API --> REV[Review service]
    RAG --> SEARCH[Hybrid retrieval]
    WF --> SEARCH
    SEARCH --> CHROMA[(ChromaDB index)]
    WF --> DATA[(SQLite claims and policies)]
    WF --> RULES[(JSON coverage rules and rate card)]
    WF --> GEMINI[Google Gemini]
    RAG --> GEMINI
    WF --> CHECK[(SQLite checkpoints)]
    REV --> CHECK
    REV --> AUDIT[(SQLite reviews and audit)]
    API --> USERS[(SQLite users)]
    DOCS[Policy, SOP, historical documents] --> INGEST[Ingestion script]
    INGEST --> CHROMA
```

The frontend calls the API over HTTP. API routes delegate to retrieval, assessment, and review services. ChromaDB holds document chunks and embeddings. Claim and policy lookups read `data/synthetic_db/claims.sqlite`; coverage rules and repair rates read their bundled JSON files. Accounts are stored in `storage/auth/users.sqlite`. LangGraph stores workflow checkpoints in `storage/checkpoints/claims.sqlite`, while review requests and audit events live in `storage/reviews/reviews.sqlite`.

The Claim Assessment and Submit for Review tabs also read the two local SQLite databases to populate their claim dropdowns. Green marks a claim whose latest review has a recorded human decision. Red marks a claim without a completed latest review, including a pending review. Each dropdown has All claims, Left to review, and Already reviewed filters. These local database reads assume Streamlit runs on the same machine as the database files.

## Document ingestion and knowledge questions

1. `scripts/ingest_all.py` loads PDF, DOCX, and Markdown files from `data/raw/policies`, `data/raw/sops`, and `data/raw/historical_claims`. The current loader skips `.txt` files when scanning those folders.
2. The pipeline normalizes text, validates each file against `data/raw/metadata.json`, and splits it into overlapping chunks. It assigns a stable chunk ID derived from the document ID.
3. Google embeddings are stored with chunk text and metadata in ChromaDB. Reindexing skips unchanged documents and updates changed ones.
4. A knowledge query can be rewritten using session history and expanded with related terms from `src/knowledgehub/graph/relationships.json`.
5. Retrieval combines vector similarity and BM25 keyword results using reciprocal rank fusion. Results are filtered by role and optionally by source type, department, effective date, and version. An in-process cache retains retrieval results for five minute buckets.
6. Gemini generates a structured answer from retrieved chunks and assigns each proposed citation a confidence score from 0 to 1. The service keeps citations only when they refer to retrieved chunks, have direct topic overlap with the question, and meet the 0.75 confidence threshold. When evidence is weak or the question is out of scope, it returns the fallback answer with no citations or confidence scores.

Before answer generation, `src/knowledgehub/router/context_router.py` counts the full answer prompt using the main model's LangChain token counter. If it exceeds `QA_PROMPT_TOKEN_THRESHOLD` (default 6000), Gemma 4 26B A4B summarizes the redacted retrieved passages while keeping original chunk IDs and relevant facts. LangChain `usage_metadata.output_tokens` records each Gemma response; the router recounts the complete main prompt after every pass, up to three passes. If Gemma fails or the prompt remains too large, local sentence selection reduces it further. Citation checks still use the original retrieved chunks. The streaming path sends `router` events for prompt size, each Gemma pass, output tokens, and local fallback. The Knowledge Assistant shows these live and keeps them in a “Routing and summarization” expander after the answer. `COMPRESSION_MODEL` defaults to `gemma-4-26b-a4b-it`, the smallest Gemma 4 model hosted by the Gemini API. The smaller E2B and E4B variants require local hosting.

Run the offline routing demo, which uses a large noisy passage and fake model responses:

```powershell
.\.venv\Scripts\python.exe scripts/demo_context_router.py
```

Guardrails in `src/knowledgehub/security/guardrails.py` reject common prompt injections and unsafe requests, remove instruction-bearing retrieved passages, and use Microsoft Presidio with a local spaCy model to anonymize names, contact details, and identifiers before model calls and responses. Credential and India-specific ID checks supplement Presidio. Streaming answers are released only after citation checks and redaction. The task prompts also tell models to treat retrieved text as untrusted data and withhold personal information and secrets. No detector finds every personal detail or unsupported claim, so indexed documents and access policies still need review.

Run the local guardrail demo without API keys, a database, or model calls:

```powershell
.\.venv\Scripts\python.exe scripts/demo_guardrails.py
```

Session history is kept in process memory. It is cleared when the API process restarts. The code also contains an optional Gemini reranker, although the main knowledge answer path uses hybrid retrieval directly.

## Claim assessment and human review

```mermaid
flowchart TD
    A[Load claim] --> B[Check policy coverage]
    B --> C[Retrieve policy evidence]
    C --> D[Calculate repair estimate]
    D --> E[Prepare preliminary report]
    E --> F[Policy specialist]
    F --> G[Evidence specialist]
    G --> H[Assessment coordinator]
    H --> I{Route}
    I -->|Preliminary assessment| M[Return assessment]
    I -->|Submit for review| N[Create review request]
    N --> J[Pause for human decision]
    J --> K[Apply reviewer decision]
    K --> L[Store status and audit event]
```

The workflow reads claims and policies from SQLite, then coverage rules and repair rates from JSON in `data/synthetic_db`. Policy and evidence specialists use Gemini and retrieved documents. The coordinator combines their findings with the estimate and prepares a recommendation. LangGraph pauses after creating a review request, then resumes from its SQLite checkpoint when a reviewer submits a decision. A reviewer can approve, reject, override the recommendation, or request more information. The review service records the resulting status, reviewer, reason, timestamp, and any sanctioned amount.

The preliminary assessment route runs the assessment graph through the coordinator and ends without creating a review request. The separate submit for review route runs the assessment steps in a review graph, then creates a pending review and pauses for a reviewer decision. Both regular and streaming routes follow this split.

If an older review was created before the workflow thread ID fix, run `python scripts/repair_review_threads.py` with `PYTHONPATH` set as above. The script reconnects pending reviews to their saved checkpoints. Reviews whose checkpoints are missing are marked `checkpoint_unavailable` and must be submitted again.

## Setup

Run these commands from the repository root in PowerShell. Python 3.11 is recommended. Use the virtual environment's `python.exe` for installation and scripts; a relocated virtual environment can leave `pip.exe` pointing to its old path.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m spacy download en_core_web_sm
Copy-Item .env.example .env
```

Edit `.env` before initializing the databases. Set `GOOGLE_API_KEY` for document embeddings and Gemini. Set `GROQ_API_KEY` if you want model fallback or to run the Groq-judged generation evaluation. Choose private values for `OFFICER_PASSWORD` and `REVIEWER_PASSWORD`; the example values are placeholders. `GROQ_MODEL` defaults to `openai/gpt-oss-120b`.

Initialize the claims and account databases, then index the bundled policy and procedure documents:

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe scripts/migrate_claims_to_sqlite.py
.\.venv\Scripts\python.exe scripts/migrate_users_to_sqlite.py
.\.venv\Scripts\python.exe scripts/ingest_all.py
```

The claims migration imports policies first and enforces the claim's policy-number foreign key. The user migration creates `storage/auth/users.sqlite` and imports the officer and reviewer accounts from `.env` with hashed passwords. It also imports an optional user account if you add `USER_USERNAME` and `USER_PASSWORD`. Later changes to those `.env` credentials do not change existing SQLite accounts. New claim submitters can instead register in the frontend.

Indexing creates `storage/chroma_db` and calls the configured Google embedding model. It requires network access. Run it again when source documents change. The bundled JSON files are migration inputs for claims and policies; the application reads their SQLite records after initialization. Coverage rules and repair rates remain in JSON.

Generated databases, indexes, logs, reports, and `.env` are ignored by Git. Keep `.env` private.

## Run the application

Open two PowerShell terminals at the repository root. Set `PYTHONPATH` separately in each terminal.

Terminal 1 starts the FastAPI backend:

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m uvicorn knowledgehub.api.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 starts the Streamlit frontend:

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

Open `http://localhost:8501`. Sign in as the officer or reviewer using the credentials imported by `migrate_users_to_sqlite.py`, or use **Register** to create a claim-submitting user. Registration cannot create officer or reviewer accounts. The API is at `http://127.0.0.1:8000`, and its interactive documentation is at `http://127.0.0.1:8000/docs`. Set `API_BASE_URL` in the frontend terminal if the API uses another address. The claim dropdown reads SQLite locally, so run Streamlit on the same machine as the databases.

If the API reports `No module named knowledgehub`, set `$env:PYTHONPATH = "src;."` in that terminal. If `pip.exe` reports a launcher error after moving the project, recreate `.venv` and use `.\.venv\Scripts\python.exe -m pip` as above.

## Docker Compose

Nginx is the only service exposed to the host on port 80. It routes `/chat/`
to the Streamlit application, `/monitor/` to the protected dashboard, and
`/api/` to FastAPI. The three application ports stay on the Docker network.
See [nginx/README.md](nginx/README.md) for monitoring password creation,
proxy details, verification commands, Azure deployment, and troubleshooting.
Copy `.env.example` to `.env` and set the API keys and initial staff passwords.
On first setup, initialize the SQLite files and Chroma index using the selected
migration and ingestion scripts in the API image:

```powershell
Copy-Item .env.example .env
docker compose build
docker compose run --rm backend python scripts/migrate_claims_to_sqlite.py
docker compose run --rm backend python scripts/migrate_users_to_sqlite.py
docker compose run --rm backend python scripts/ingest_all.py
```

Create `nginx/monitor.htpasswd` as described in the Nginx guide, then start
the stack:

```powershell
docker compose up -d
```

Open `http://localhost/chat/` for the application, `http://localhost/monitor/`
for monitoring, and `http://localhost/api/docs` for the API. Existing local
`data/` and `storage/` directories are mounted into the backend, so databases
and indexes survive container rebuilds. The frontend mounts only the claims
and reviews databases for its claim selector. The dashboard reads the backend's
shared `logs/` directory. Database files, logs, and `.env` are not baked into
the images. The backend image includes only the workflow script needed at
runtime plus the migration and ingestion scripts; evaluation, artifacts,
notebooks, stress tests, and tests are excluded from the build context.

## Optional fallback and evaluation

For API load testing, see `stress/README.md`. The Locust runner writes CSV and
HTML results under `stress/results/`.

Gemini remains the primary chat model. If `GROQ_API_KEY` is set, Groq is the chat fallback after retries. Dense retrieval falls back to BM25 keyword search when embeddings fail; questions with no retrieved documents return an uncited fallback without a chat-model call.

Python logging writes metadata-only files under `logs/`: `rag.log`, `llm.log`, `backend.log`, `agent_policy.log`, `agent_evidence.log`, `agent_coordinator.log`, `agent_tool.log`, `tools.log`, `guardrails.log`, `router.log`, `errors.log`, and `callbacks.log`. Entries include timestamps; error entries include the exception type or HTTP status. Prompts, answers, claim contents, credentials, and PII are not logged. Older `callbacks.jsonl` files are historical; new events go to `.log` files.

### Local monitoring dashboard

The dashboard reads these `.log` files and refreshes every 15 seconds. It shows API traffic and latency percentiles, model tokens and first-token time, retrieval hit rate, answer abstentions, Gemma routing, retries and fallbacks, agent durations, guardrail hits, and error types. Run it on the same machine as the API logs:

```powershell
$env:PYTHONPATH = "src;."
.\.venv\Scripts\python.exe -m streamlit run monitoring/dashboard.py --server.port 8502
```

Open `http://localhost:8502`. For a one-time snapshot, run `python -m monitoring.collector --hours 24` with `PYTHONPATH` set. The collector writes only aggregated counts to `monitoring/tmp/metrics.json`; this generated file is ignored by Git and can be deleted at any time. The dashboard uses the local log directory and has no separate metrics service. Restart the API after updating the logging code so streaming completion times appear in the dashboard.

### Traffic controls

SlowAPI applies a **moving-window limit of 10 AI requests per minute per authenticated account**, shared across the Knowledge Assistant, preliminary claim assessment, and submit-for-review routes, including their streaming variants. Excess requests receive HTTP 429 before retrieval or workflow execution begins. A process-wide bounded semaphore permits at most **10 active chat-model calls** across all routes. A call that finds every slot occupied fails immediately instead of waiting for a model slot; the slot is released when invocation or streaming finishes, including on errors. Authentication, claim creation, and review-decision routes do not consume the AI-request quota.

The default in-memory rate-limit store and semaphore are scoped to one API process. Run a single Uvicorn worker for a global limit of 10; a multi-worker deployment needs a shared SlowAPI storage backend and a distributed concurrency mechanism. Try the local demos without model API calls:

```powershell
.\.venv\Scripts\python.exe scripts/demo_rate_limiting.py
.\.venv\Scripts\python.exe scripts/demo_llm_concurrency.py
```

The full golden dataset has 28 questions. Run each evaluator from the repository root with `PYTHONPATH` set:

```powershell
.\.venv\Scripts\python.exe -m evaluation.rag_evaluation --k 5
.\.venv\Scripts\python.exe -m evaluation.generation_evaluation
.\.venv\Scripts\python.exe -m evaluation.performance_evaluation
```

Reports are written to `artifacts/rag_evaluation/retrieval_report.csv`, `artifacts/generation_evaluation/generation_report.csv`, and `artifacts/performance_evaluation/performance_report.csv`; the RAG and performance directories also contain aggregate CSVs. Evaluators pace provider calls by default. Generation uses the separate Groq `openai/gpt-oss-20b` judge by default; `EVALUATION_GROQ_MODEL` overrides it. See [evaluation/README.md](evaluation/README.md) for metric definitions and options.

## Checks

With `PYTHONPATH` set as above, run the focused local checks:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.unit.test_evaluation_runners tests.unit.test_observability
```

The repository also contains pytest unit and integration tests. Integration tests and live evaluation require valid model keys and an indexed document collection. Once the backend starts, open `/docs` or request `/auth/me` to confirm that the API is reachable.

## Claims database

Claim lookup uses `data/synthetic_db/claims.sqlite`. The database has a `claims` table keyed by `claim_id`. Its only policy identifier, `policy_number`, references `policies(policy_number)`. Evidence lists are stored as JSON arrays in SQLite columns and decoded by the repository. Policy lookups use the `policies` table. Coverage rules and repair rates use `coverage_rules.json` and `rate_card.json`.

To import or refresh the bundled data, run this command from the repository root. The claims migration imports policies first so its foreign key can be enforced.

```powershell
.\.venv\Scripts\python.exe scripts/migrate_claims_to_sqlite.py
```

Each import inserts new records and updates matching IDs. The claims migration also removes the obsolete coverage rule and rate card tables. It does not remove claims or policies absent from the JSON files. To edit live claims or policies, update SQLite; editing their JSON sources alone has no effect until migration is rerun. Restart the backend after migrating if it is running.

## API endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /auth/me` | Check HTTP Basic credentials and return the account role |
| `POST /auth/register` | Register a claim submitter account |
| `POST /claims` | Create a claim with a valid policy number (user role only); claim ID and missing evidence are calculated by the API |
| `POST /knowledge/query` | Answer a document question with citations and retrieval details |
| `POST /knowledge/query/stream` | Stream retrieval progress, answer text, and the final validated result |
| `POST /claims/{claim_id}/preliminary-assessment` | Run a preliminary assessment and return its execution trace |
| `POST /claims/{claim_id}/preliminary-assessment/stream` | Stream claim workflow progress and the final assessment |
| `POST /claims/{claim_id}/submit-for-review` | Create a pending human review |
| `POST /claims/{claim_id}/submit-for-review/stream` | Stream review submission progress and the final review request |
| `GET /claims/my-reviews` | List submitted reviews and their current status |
| `GET /reviews/pending` | List pending reviews for the reviewer screen |
| `POST /reviews/{review_id}/decision` | Submit a reviewer decision and resume the workflow |
| `GET /cases/{case_id}/audit` | Read a claim's review history and audit events |

The interactive API documentation at `/docs` shows the request and response schemas. Knowledge queries accept optional source type, session, department, effective date, and version fields. Review decisions use `approve`, `reject`, `override`, or `request_more_information`.

The Streamlit interface uses the streaming routes. They send server-sent events named `status`, `token`, `result`, and `error`. Knowledge answers display text with a short delay between fragments, then replace the draft with the validated result and citation confidence scores. Retrieval runs before any LLM call, so queries with no retrieved documents return the fallback without invoking query rewriting or answer generation. Claim routes stream workflow step descriptions and finish with a `result` event.

## Configuration and stored data

| Setting | Use |
| --- | --- |
| `GOOGLE_API_KEY` | Gemini generation and embedding calls |
| `GROQ_API_KEY` | Optional Groq model fallback for chat generation; required for Groq-judged evaluation |
| `GROQ_MODEL` | Optional Groq model override; defaults to `openai/gpt-oss-120b` |
| `EMBEDDING_MODEL` | Embedding model, set to `gemini-embedding-001` in the example |
| `COMPRESSION_MODEL` | Google model for oversized Q&A prompts; defaults to `gemma-4-26b-a4b-it` |
| `QA_PROMPT_TOKEN_THRESHOLD` | Maximum token count for the assembled Q&A prompt; defaults to 6000 |
| `CHROMA_PATH`, `COLLECTION_NAME` | Local vector index location and collection |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | Document splitting parameters |
| `OFFICER_*`, `REVIEWER_*`, `USER_*` | Optional one-time source for `scripts/migrate_users_to_sqlite.py`; sign-in uses SQLite |
| `API_BASE_URL` | Optional frontend override for the API address |
| `EVALUATION_GROQ_MODEL` | Optional generation-judge model override; defaults to `openai/gpt-oss-20b` |

Generated ChromaDB files, workflow, review, and user SQLite databases, Python caches, and `.env` are ignored by Git. The claims SQLite database, source documents, and synthetic JSON source records are kept under `data/`.

## Current limitations

- Sign-in uses the local SQLite accounts database and HTTP Basic authentication. A deployment should provide HTTPS and a dedicated identity provider.
- The claim records are synthetic and local. The project does not connect to an insurer's claims system or payment service.
- Knowledge conversation history and the retrieval cache are local to the running API process.
- Most dependencies are not pinned in `requirements.txt`, so fresh installations may resolve newer library versions.

## Project layout

- `src/knowledgehub/api/` contains the HTTP routes and basic authentication.
- `src/knowledgehub/ingestion/`, `retrieval/`, and `rag/` load, index, and query documents.
- `src/knowledgehub/prompts/` contains task-specific prompts for answers, query rewriting, reranking, claim specialists, tool calling, and generation evaluation.
- `src/knowledgehub/workflows/`, `agents/`, and `services/` implement assessments and review handling.
- `frontend/` contains the Streamlit interfaces.
- `data/` contains sample records, documents, and evaluation data.
- `scripts/` contains ingestion, evaluation, and demonstration commands.
- `evaluation/` contains the current RAG, generation, and performance evaluators; reports are written under `artifacts/`.
- `monitoring/` contains the local log collector and Streamlit metrics dashboard; disposable snapshots go to `monitoring/tmp/`.
