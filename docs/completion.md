# Initial release verification

For the current workflow, tests and operating limits, see [Maintenance workflow upgrade](maintenance-upgrade.md). This document records the original build.

## Delivered

The project contains the React/Vite web client, role-protected FastAPI API, PostgreSQL schema and Alembic migration, complaint workflow and audit history, development seed, private image attachments, in-app notifications, administrator analytics, and optional SMTP and S3 integrations.

The classification service supports Bedrock and a labeled rule-based fallback. The assistant ingests text and PDF files, splits text with LangChain, writes FAISS indexes, and cites source names and page numbers. It supports Titan semantic embeddings and a local lexical provider. The local provider can run without an AWS account.

The repository includes multi-stage image builds, the Compose stack, Nginx configuration, GitHub Actions verification and conditional deployment, and an EC2 operations guide. The README includes five Mermaid diagrams and actual browser screenshots.

## Executed verification

| Check | Observed result |
|---|---|
| Pytest on a freshly migrated SQLite database | 9 passed in 1.67 seconds |
| Same suite on a separate PostgreSQL 16 database | 9 passed in 2.45 seconds |
| Chromium through the Nginx gateway | 3 passed, including all three roles, document upload, source citation, document removal and mobile navigation |
| Concurrent assignment through two HTTP requests | One HTTP 200, one HTTP 409, exactly one assignment in the audit timeline |
| Retrieval from the seeded handbook | Plumbing answer cited the expected document on page 1 |
| PDF source attribution | Automated ingestion test located an answer on page 2 and returned the insufficient-information response for an unrelated question |
| Dashboard and overdue filter | Database metrics checked after resolution and feedback. All returned overdue rows met the deadline condition |
| Backend lint, frontend lint and Vite production build | Passed |
| Docker | Both application images built. PostgreSQL, FastAPI, frontend and gateway reported healthy. Initializer exited successfully |
| API discovery | Gateway served Swagger and the OpenAPI schema with 28 path templates |

The browser lifecycle test registered a new student, submitted a sparking electrical socket, observed the local classification label, reviewed and assigned the complaint as an administrator, recorded progress and resolution as staff, then submitted student feedback and closed the complaint. The API tests also covered private image access, denied access to another student's complaint, duplicate feedback, invalid transitions, expired credentials, account deactivation, invalid model output, fallback behavior and notification reads.

Pytest emitted four dependency deprecation warnings from Starlette's test client and native bindings. Vite emitted a bundle-size advisory for the main JavaScript asset. These checks completed successfully.

## Infrastructure and service boundaries

The running development stack uses PostgreSQL, local classification and local embeddings. The paid cloud deployment path requires an authorized AWS account, instance, instance profile, model access, and a GitHub repository configured with deployment secrets. Live EC2 deployment, Bedrock inference, Titan inference, S3 storage and SMTP delivery were not exercised. Automated provider-contract tests use controlled responses. The hosted GitHub Actions workflow has not run in a connected repository.

The container build used the environment's trusted CA as a temporary BuildKit secret for dependency downloads. Images were built sequentially to fit the workspace disk. The preview exposes the gateway on the environment's assigned port and mounts the downloadable project archive read-only. The standard Compose configuration binds only to loopback.

## Deployment considerations

Local search depends on shared vocabulary and may abstain on paraphrases. Grounded excerpts can still be incomplete or irrelevant. The included documents are fictional. Before campus use, upload reviewed institutional documents, evaluate retrieval on real questions, and set institution-specific service targets. Email delivery is best effort. PostgreSQL and persistent file volumes require coordinated backups.
