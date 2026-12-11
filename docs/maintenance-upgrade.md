# CampusWorks maintenance workflow upgrade

## Getting started

Run the project with Docker Compose as described in the README. For native development use the README’s Python, Alembic, Uvicorn and Vite commands. Existing installations apply revision d9b7b3251e82 with alembic upgrade head. Compose runs this migration before the API starts. Local classification and embeddings work offline after dependencies are installed.

Students register or sign in through the Student Portal. The Admin Portal accepts the existing administrator. Robin and Jordan sign in through the Staff Portal with permanent passwords managed under **People → Set password**. Deactivation retains the account's history and invalidates sessions.

## Architecture and implemented workflow

The application retains the React/Vite client, Axios API client, FastAPI modular backend, SQLAlchemy, PostgreSQL, Alembic, JWT authentication and the existing Docker Compose gateway. The original classifier in app/ai.py remains advisory. Category and priority overrides remain separate from the student’s report.

1. A student submits the issue, optional initial photo, preferred date/window, availability and access instructions.
2. An administrator reviews the report and AI recommendation. The staff schedule shows department, open workload, proposals and confirmed visits. Assignment and reassignment are manual. Reassignment cancels the previous active slot and records the change.
3. Staff propose a timed visit. The form prefills a structured preferred window when available. The student can confirm the interval or request a different time. A new proposal supersedes the prior one. A changed confirmed visit requires a new student acceptance.
4. Assigned staff start the scheduled job, add notes or delays, and submit mandatory resolution notes with up to four optional completion photos. A work submission creates a dated history entry and attaches photos to that specific attempt.
5. The student reviews the evidence. Confirmation requests administrator closure. Rejection requires a reason and reopens the complaint. The administrator can close with notes or reopen with a reason. Reopened work returns to review or assignment. New complaints accept feedback after closure. There is no automatic timeout closure or emergency bypass.
6. Timeline entries include actor identity, role, date/time, action details and previous/resulting status. Workflow changes notify the relevant accounts in their in-app inboxes.

### Corrections and permissions

Direct PUT updates to submitted reports are refused. A student requests a field, value and reason. Administrator approval authorizes that one value. The student applies it separately. The backend checks complaint ownership, approval state, the current original value and the proposed value. The approval is consumed once. Rejections require a reason. Applied corrections retain the before/after values and original submission baseline. Location, access and preference changes on assigned work pause scheduling, acceptance, starting and completion until the assigned staff acknowledges them. Recording a progress note remains available during a pause.

Staff can open only their own assigned tasks, appointments, workflow records and evidence. The photo endpoints perform the complaint access check before serving data. Uploaded JPEG, PNG or WebP images are decoded, checked against the existing 5 MB and 12 megapixel limits, and stored as JPEG through the shared private image service.

### Calendar behavior

The schedule uses UTC. Proposals and confirmations reserve recorded time intervals for the staff member. A scheduling transaction serializes updates on the staff record and checks for intervals that overlap, including when two different complaints target the same technician. Back-to-back intervals are allowed. The system does not integrate with personal calendars, leave records, travel time or campus access-control systems. It records the student’s stated availability and the visits managed in CampusWorks.

### Knowledge and live data

Document access is Public, Staff-only or Admin-only. Approval is a separate flag. The backend filters documents by the current role before loading their FAISS indexes. Approval is required for Staff and Student queries. Retrieval still supports text/PDF ingestion, page-aware chunks, Titan or local embeddings, Bedrock quotation selection, and source citations. Staff can use the assistant. An administrator can rename, reclassify, approve, replace, remove or re-index documents. Replacing content clears its approval until reviewed. Previously stored chat responses are checked against current source permissions when displayed.

The assistant’s live complaint lookup uses the authorized complaint API. Complaint records and evidence are outside the shared document index. The assistant directs recognized hazards to approved procedures and qualified personnel. Hazard detection uses rules, and approved manuals still require human safety review.

## Data and compatibility

The additive Alembic migration adds three tables: **corrections**, **appointments** and **completion_evidence**. It extends users with setup/credential and scheduling fields, complaints with visit preferences and an acknowledgement flag, history with actor snapshots, and knowledge documents with access and approval. Existing user IDs, complaint IDs, assignments, files and historical statuses are retained. Historical actor names and roles are backfilled from the associated current accounts. Earlier changes can only be reconstructed to the extent recorded by the original application.

Legacy **Resolved** complaints can enter student verification. Existing **In Progress** jobs can submit work without a fabricated past appointment. Previously Closed complaints remain closed. Existing guides initially become administrator-only drafts for review in **Knowledge base → Manage**. For older single-source citations, history checks the original name, upload date, page and full quotation. Unverifiable citations are withheld. Their database records are preserved. The two existing staff identities use individual permanent passwords. Existing administrator and student credentials remain valid.

For an existing development installation with an administrator, add only the missing labeled sample guides using:

```sh
docker compose exec backend sh scripts/manage.sh scripts.seed --guides-only
```

## API changes

The following paths use the /api prefix. Swagger at /docs contains the request schemas. The authorized complaint status and assignment endpoints now enforce the enhanced lifecycle.

| Operation | Method and path |
|---|---|
| Set a permanent staff password (administrator only) | PUT /users/{id}/password |
| Read original values, requests, visits and evidence metadata | GET /complaints/{id}/workflow |
| Submit, decide and apply a correction | POST /complaints/{id}/corrections, POST /complaints/{id}/corrections/{rid}/decision, POST /complaints/{id}/corrections/{rid}/apply |
| Acknowledge location/access changes | POST /complaints/{id}/acknowledge |
| View recorded calendars and personal task board | GET /schedule, GET /staff/tasks |
| Assign or reassign staff | PATCH /complaints/{id}/assign |
| Propose and respond to a timed visit | POST /complaints/{id}/appointments, POST /complaints/{id}/appointments/{aid}/decision |
| Review, start, verify, reopen or close | PATCH /complaints/{id}/status |
| Add progress, submit completed work, read a protected photo | POST /complaints/{id}/progress, POST /complaints/{id}/completion (multipart), GET /complaints/{id}/evidence/{eid} |
| Manage a guide or replace its contents | PATCH /knowledge/documents/{id}, PUT /knowledge/documents/{id}/content (multipart) |

The history, listing, dashboard, feedback, notifications, existing attachment, classification, document query and chat-history APIs remain available. Role, ownership, workflow preconditions and single-use approvals are checked on the backend.

## Changed files

| Area | Files and changes |
|---|---|
| Backend workflow | New backend/app/workflow.py; updates to complaints.py, images.py, dashboard.py and main.py for workflow operations, secure evidence, assignment calendars, notifications and routing |
| Data and authentication | backend/app/db.py, schemas.py, auth.py; new backend/alembic/versions/d9b7b3251e82_maintenance_scheduling_verification_and_.py |
| Knowledge and development data | backend/app/rag.py, backend/scripts/seed.py; new labeled Appointment guide, Staff checklist and Administrator guide in knowledge_base/ |
| Frontend | New frontend/src/Maintenance.jsx; updates to Complaints.jsx, Public.jsx, Workspace.jsx, main.jsx, shared.jsx and style.css for role portals, activation, queues, workflow forms, private photos, timeline, people and knowledge administration |
| Verification and configuration | backend/tests/test_system.py, frontend/tests/workflows.spec.js, .github/workflows/ci-cd.yml, nginx/default.conf, .env.example |
| Documentation | README.md, docs/completion.md, this report, refreshed docs/landing.png and docs/analytics.png |

## Executed checks

| Check | Recorded result |
|---|---|
| Pytest on SQLite | 12 passed, 4 dependency deprecation warnings |
| Same suite on disposable PostgreSQL 16 | 12 passed, 4 dependency deprecation warnings |
| Chromium through a separate local Nginx test gateway | 4 passed in 29.1 seconds |
| Backend Ruff, frontend ESLint and Vite production bundle | Passed; Vite reported a bundle-size advisory |
| Migration rehearsal on a restored copy of the development database | Original-column checksums matched across all seven existing tables |
| Local preview upgrade | Revision d9b7b3251e82 applied. The checksums also matched in the actual database immediately after migration. All four long-running Compose services reported healthy. |

The preservation check covered **8 users, 28 complaints, 109 history entries, 2 original documents, 10 feedback records, 5 chat messages and 67 notifications**. Three new labeled sample guides were added separately after this comparison. The existing PostgreSQL, key and application-data volumes were retained.

The automated scenarios cover staff setup and sign-in, all three role workspaces, private complaint access, direct-edit denial, correction approval/rejection/application, acknowledgement, assignment and reassignment, proposed and conflicting appointments, acceptance and requests for another time, staff progress, completion photos, repeated repair attempts, student verification, administrator closure, feedback, analytics and knowledge visibility. The browser test exercised the full successful repair through the UI. Backend tests exercised rejection and repeated repair cycles.

The first browser run exposed a test timing issue when recording progress immediately after starting work. The test now waits for the recorded In Progress state before entering notes. **Final failing tests: 0.**

## Manual verification and limitations

- Staff use their respective permanent credentials in the Staff Portal. Browser tests used disposable accounts with the same names and login IDs. No personal production passwords were set on their behalf.
- Review previously uploaded guides, approve appropriate audiences, and test campus-specific questions and safety guidance against the actual manuals.
- Check visit windows, UTC display, access instructions and evidence photos with real staff and students, including mobile camera uploads. Device calendars and physical availability are outside this implementation.
- The local preview used the existing container runtime and locally built frontend assets. Hosted GitHub Actions, AWS deployment, live Bedrock/Titan and S3 operations were not exercised. Notifications use the in-app inbox.


### Assistant access

Admin can search and download every guide, including drafts. Draft citations are labeled. Staff can use approved Public and Staff-only guides. Students can use approved Public guides. Citation downloads recheck both audience and file version. The Admin assistant answers active staff counts using a fixed account-count query shared with GET /api/assistant/staff-count. This count describes active accounts; the system does not track who is on duty.
