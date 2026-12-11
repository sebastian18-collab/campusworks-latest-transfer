# Smart Campus Maintenance System

CampusWorks connects students reporting faults, administrators dispatching work, and maintenance staff carrying out repairs. A complaint, its classification, work history, notifications and feedback stay linked throughout the repair. The campus assistant retrieves guidance from administrator-approved documents and shows its sources.

![CampusWorks landing page](docs/landing.png)

For the enhanced workflow, API changes, upgrade behavior and current verification results, see [Maintenance workflow and verification](docs/maintenance-upgrade.md).

## Run the application

Install Docker Engine and Docker Compose v2.24 or later. From the project root run

```sh
docker compose up --build
```

Open **http://localhost:3000**. Register a student through the landing page. The initial database is empty. The API reference is at **/docs**, its machine-readable schema at **/openapi.json**, and health probes at **/health** and **/ready**. Compose creates a random database password in a private volume and applies the Alembic revision before the API starts. Only Nginx publishes a host port.

To populate a development installation, run the following in a second terminal.

```sh
docker compose exec backend sh scripts/manage.sh scripts.seed
```

The seed is explicit, repeatable, and restricted to development. It adds 24 fictional complaints, five accounts, appointment and review histories, feedback, notifications and labeled sample guides. Choose the administrator password at the prompt, or supply CAMPUS_SEED_PASSWORD in the seed process environment. Optional CAMPUS_SEED_STUDENT_PASSWORD and CAMPUS_SEED_STUDENT2_PASSWORD set individual development student passwords on first creation. You can also register a new student. Set permanent staff passwords under People → Set password, or supply CAMPUS_SEED_STAFF_PASSWORD and CAMPUS_SEED_STAFF2_PASSWORD privately on first seed. Each portal verifies its own role. The Staff Portal accepts only Robin and Jordan. Re-running the seed preserves existing accounts.

| Role | Email |
|---|---|
| Administrator | admin@campus.example |
| Student | student@campus.example or student2@campus.example |
| Maintenance staff | staff@campus.example or staff2@campus.example |

For a clean installation, create the initial administrator interactively with `docker compose exec backend sh scripts/manage.sh scripts.admin`. The existing administrator can add students and manage the two staff records through **People**. Use a separate database and data volumes for each environment.

## Architecture

```mermaid
flowchart LR
    Browser[React and React Router] --> Edge[Nginx gateway]
    Edge --> Static[Nginx serving Vite build]
    Edge --> API[FastAPI modular monolith]
    API --> DB[(PostgreSQL)]
    API --> Photos[Private image volume]
    API --> Classifier[Complaint classification]
    API --> RAG[Document retrieval and answers]
    Classifier --> Bedrock[Amazon Bedrock]
    RAG --> Bedrock
    RAG --> Index[(FAISS and chunk metadata)]
    RAG --> Guides[Private uploaded guides]
```

React, Tailwind CSS, Axios, Recharts and Lucide implement the client. FastAPI uses Pydantic for inputs, SQLAlchemy for persistence and Alembic for schema upgrades. The gateway forwards API, documentation and probes to FastAPI and all UI routes to the frontend service. Data, index and key volumes survive container replacement. Docker health checks gate each dependent service.

## Accounts and work

Students submit issues and optional visit preferences, request field-specific corrections, respond to appointments and verify completed work. Staff see their assigned jobs and recorded appointments. Administrators review classification, dispatch staff, approve corrections, manage knowledge documents and make the final closure decision. See the workflow guide for the full set of role actions.

Passwords use Argon2id. Login returns a signed, expiring JWT. The browser holds the token in session storage and sends it as a bearer credential. Each authenticated request reloads the user, including active status and role. Private image requests use the same complaint access check. Auth and AI endpoints have per-process request limits.

```mermaid
stateDiagram-v2
    [*] --> Submitted
    Submitted --> UnderReview: administrator reviews
    UnderReview --> Assigned: administrator assigns active staff
    Assigned --> AppointmentProposed: staff proposes a visit
    AppointmentProposed --> Scheduled: student accepts
    AppointmentProposed --> Assigned: student requests another time
    Scheduled --> InProgress: staff starts task
    InProgress --> AwaitingStudentConfirmation: staff submits evidence and notes
    AwaitingStudentConfirmation --> AwaitingAdminClosure: student confirms
    AwaitingStudentConfirmation --> Reopened: student rejects
    AwaitingAdminClosure --> Closed: administrator approves
    AwaitingAdminClosure --> Reopened: administrator returns work
    Reopened --> Assigned: administrator assigns follow-up
```

Assignment, audit entries and in-app notifications commit in one transaction. PostgreSQL row locks serialize complaint changes and SQLAlchemy checks the version on conflicting writes. Each complaint allows one feedback record. Students can rate closed complaints. Legacy Resolved records still support feedback. The original category and priority predictions survive overrides. A repair is overdue after 1 day for Critical, 2 for High, 5 for Medium or 10 for Low. Resolved and Closed are excluded. These initial service targets are application defaults.

## Data model

```mermaid
erDiagram
    USERS ||--o{ COMPLAINTS : submits
    USERS o|--o{ COMPLAINTS : assigned_to
    COMPLAINTS ||--o{ COMPLAINT_HISTORY : records
    USERS ||--o{ COMPLAINT_HISTORY : changes
    COMPLAINTS ||--o| FEEDBACK : receives
    USERS ||--o{ FEEDBACK : rates
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ KNOWLEDGE_DOCUMENTS : uploads
    USERS ||--o{ CHAT_HISTORY : asks
```

The initial migration defines the original seven tables, foreign keys, the unique email and complaint reference, one-rating constraint, lookup indexes, and timestamps. Complaint records retain location, classification provenance, current status, image reference, assignee and resolution timestamps. Immutable document index keys point to page-aware chunk metadata and FAISS files. Chat history preserves the sources cited at the time of the answer. The additive maintenance migration introduces appointments, corrections and evidence.

## Classification and retrieval

Bedrock Converse receives the description, permitted categories and priorities, and a JSON response contract. Pydantic validates category, priority, summary and department. Timeout, unavailable model, malformed response or validation failure selects the labeled rule-based fallback. The fallback summary is a shortened description. Administrators make final decisions.

```mermaid
flowchart LR
    Upload[PDF or UTF-8 text] --> Pages[PyMuPDF pages or text]
    Pages --> Chunks[LangChain overlapping chunks]
    Chunks --> Embed[Titan or local embeddings]
    Embed --> Index[Persistent FAISS index per document]
    Question --> Q[Same embedding provider]
    Q --> Search[Cosine similarity search]
    Index --> Search
    Search --> Cutoff{Relevant chunks?}
    Cutoff -->|No| Abstain[Insufficient information response]
    Cutoff -->|Yes| Answer[Select grounded excerpts]
    Answer --> Cite[Answer with document and page]
```

Local mode uses deterministic hashed token vectors and returns an excerpt from the top qualifying passage. It works offline and relies on vocabulary overlap. Titan provides semantic embeddings. Bedrock generation selects directly relevant quotes and the server verifies each quote against its cited chunk. Retrieved text enters the model as untrusted data, and responses have no execution tools. The assistant can still retrieve a misleading or irrelevant passage. Upload authoritative, reviewed documents and calibrate the similarity threshold on campus-specific questions. Text documents cite page 1. Scanned PDFs require OCR before uploading.

When evidence is insufficient, the assistant replies “I couldn’t find sufficient information in the available campus maintenance documents. Please contact the campus administrator.” Changing embedding provider requires re-indexing. Re-indexing publishes new immutable files and updates database pointers together. Deleted documents immediately leave search. Stored answers with unavailable sources are hidden from subsequent history responses.

## Analytics and notifications

Dashboard queries count persisted records at request time. Analytics supports date range, category, building and recommended department filters. Charts cover status, priority, category, monthly volume, buildings, staff open/completed work and resolution duration. Resolution rate uses resolved or closed complaints divided by total, durations use hours, and feedback averages include submitted ratings only. Empty averages display a dash.

![Administrative analytics](docs/analytics.png)

In-app notifications cover submission, assignment, status change, resolution and administrator attention. Users can mark one or all as read. Workflow messages are delivered in the application inbox.

## API directory

Use Swagger for exact fields, validation and interactive authenticated requests. Supply the login access token with **Authorize**.

| Resource | Operations |
|---|---|
| Accounts | POST /api/auth/register, POST /api/auth/login, GET or PUT /api/auth/me |
| Users | GET or POST /api/users, GET or PUT /api/users/{id}, PATCH /api/users/{id}/status |
| Complaints | POST or GET /api/complaints, GET /api/complaints/{id} |
| Photos | POST /api/complaints/with-image with JSON string payload and file, GET /api/complaints/{id}/image |
| Workflow | PATCH /api/complaints/{id}/status, /assign or /priority |
| Audit and feedback | GET /api/complaints/{id}/history, POST /api/complaints/{id}/feedback |
| Dashboard | GET /api/dashboard/student, /admin, /staff or /analytics |
| Classification | POST /api/ai/classify |
| Assistant | POST /api/chatbot/query, GET /api/chatbot/history |
| Knowledge base | GET or POST /api/knowledge/documents, DELETE /api/knowledge/documents/{id}, POST /api/knowledge/reindex |
| Inbox | GET /api/notifications, PATCH /api/notifications/{id}/read or /api/notifications/read-all |

Listing parameters include q, status, category, priority, completed, overdue_only, page, size and sort. Page sizes range from 1 to 100. The server returns items and a total count. Typical errors use 401 for expired credentials, 403 for role violations, 404 for invisible objects, 409 for conflicting updates, 422 for validation and 429 for throttling.

## Configuration

Copy `.env.example` to `.env` to override Compose defaults. Keep it outside version control.

| Setting | Purpose |
|---|---|
| APP_ENV, JWT_SECRET, JWT_MINUTES | Set production explicitly. Production requires a random JWT secret of at least 32 characters. Development generates a persistent signing key automatically. |
| DATABASE_URL | Override the internal PostgreSQL connection, including an RDS URL with TLS. |
| PORT, BIND_ADDRESS | Host gateway address. Default is 127.0.0.1:3000. |
| CORS_ORIGINS | Comma-separated allowed frontend origins. |
| AI_PROVIDER, BEDROCK_MODEL_ID | local or bedrock, plus a region-supported Converse model or inference profile ID. |
| EMBEDDING_PROVIDER, TITAN_MODEL_ID, AWS_REGION | local or titan. Default Titan model is amazon.titan-embed-text-v2:0. Use the standard AWS role credential chain. |
| CHUNK_SIZE, CHUNK_OVERLAP, TOP_K, MIN_SIMILARITY | Character length, overlap, number of passages and similarity threshold. Overlap must be smaller than chunk size. |
| DATA_DIR, SAMPLE_DOCS | Private storage directory and optional development sample directory. Compose mounts these automatically. |

## Native development and testing

For a quick workstation run, use Python 3.12 and Node 22.12+. SQLite is available for single-process development. Set DATABASE_URL to use PostgreSQL. Run from the repository root.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --port 8100
```

In a second terminal, run `cd frontend && npm ci && npm run dev`. Vite proxies API calls to port 8100. For browser tests use a dedicated disposable stack and export CAMPUS_SEED_PASSWORD before seeding. The browser suite provisions individual staff passwords only on this disposable stack. For tests:

```sh
(cd backend && ruff check . && python -m pytest -q)
(cd frontend && npm ci && npm run lint && npm run build)
docker compose up -d --build --wait
docker compose exec -T -e CAMPUS_SEED_PASSWORD="$CAMPUS_SEED_PASSWORD" backend sh scripts/manage.sh scripts.seed
(cd frontend && npx playwright install chromium && CAMPUS_E2E_DISPOSABLE=yes npm test)
```

Backend tests migrate a temporary SQLite database by default. Set TEST_DATABASE_URL to an **empty disposable PostgreSQL database** to run the same tests on PostgreSQL. Browser tests exercise real HTTP calls and persist fictional test records, so run them on a dedicated development stack. BASE_URL and CHROMIUM_PATH override the browser target and executable. CAPTURE_DOCS=1 refreshes screenshots.

## Delivery and operations

```mermaid
flowchart LR
    Push[Push or pull request] --> Tests[Backend lint and PostgreSQL tests]
    Tests --> UI[Frontend lint and production build]
    UI --> Compose[Build containers and check readiness]
    Compose --> Browser[Chromium workflow tests]
    Browser --> Gate{Authorized main and deployment enabled?}
    Gate -->|Yes| OIDC[GitHub OIDC short-lived AWS role]
    OIDC --> SSM[Systems Manager command on EC2]
    SSM --> Health[Checkout verified SHA and check readiness]
```

See [EC2 deployment and recovery](docs/deployment.md) for IAM, networking, TLS, backups, rollback, cost and cleanup. See [completion report](docs/completion.md) for actual verification and scope.

## Project layout

```text
backend/
  app/             auth, SQLAlchemy models, schemas, complaint workflow,
                   dashboard, classification, document retrieval, FastAPI entry point
  alembic/         migration environment and versioned schema
  scripts/         migration startup, account bootstrap, development seed
  tests/           authentication, lifecycle, upload, classification, RAG tests
frontend/
  src/             routing, shared UI, public pages, role-specific workspace
  public/          campus photograph
  tests/           Playwright integration tests
knowledge_base/    labeled fictional facilities manual and FAQs
nginx/             gateway configuration
ops/               EC2 release script
docs/              deployment, screenshots, verification report
.github/workflows/ CI and conditional deployment
```

## Operating limits and future work

The deployment targets one application host with a modest campus workload. Per-process rate limits, synchronous document ingestion and in-memory analytics aggregation are intended for this footprint. Large collections benefit from background indexing, aggregated database queries and asynchronous document processing. Images are validated and transcoded into private local storage. Set S3_IMAGE_BUCKET to store new photos in a private bucket. The API streams authorized images using its IAM role. Existing local photos continue to resolve. Re-indexing retains old files to protect in-flight readers. Plan periodic offline cleanup and apply the institution’s retention policy to old documents, chat and backups. Password recovery, SSO, OCR and push notifications are potential extensions.

The campus photograph is bundled for offline use. [Photograph on Unsplash](https://images.unsplash.com/photo-1498243691581-b145c3f54a5a).
