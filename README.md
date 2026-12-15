# ARTEX V4 — Runnable starter

ARTEX V4 is a real, locally runnable application starter: FastAPI backend, PostgreSQL persistence, JWT bearer authentication, Argon2 password hashing, server-side role checks, dataset ingestion/analysis, and audit events.

## What is included
- PostgreSQL via Docker Compose (persistent named volume).
- FastAPI API and Arabic web dashboard served at `/`.
- Admin bootstrap from environment variables.
- Roles: `admin`, `analyst`, `viewer` (enforced by API dependencies, not only hidden UI).
- CSV and JSON uploads, 20 MB default upload cap, 100,000-row cap.
- Numeric summaries and categorical frequency summaries.
- Audit events for user creation, uploads, analyses, and deletion.
- OpenAPI docs at `/docs`.

## Start locally
1. Install Docker Desktop or Docker Engine with the Compose plugin.
2. Copy `.env.example` to `.env`.
3. Replace `POSTGRES_PASSWORD`, `JWT_SECRET`, and `ADMIN_PASSWORD` with unique strong values. Use a random JWT secret of at least 32 characters. Never commit `.env`.
4. Run: `docker compose up --build -d`
5. Open `http://localhost:8000` and sign in using `ADMIN_USERNAME` and `ADMIN_PASSWORD`.
6. API docs: `http://localhost:8000/docs`.

Stop without deleting database: `docker compose down`
Delete containers AND database data (destructive): `docker compose down -v`

## API outline
- `GET /api/health` — health
- `POST /api/auth/login` — OAuth2 form login; returns bearer token
- `GET /api/auth/me` — current user
- `POST /api/users` — admin only
- `GET /api/users` — admin only
- `POST /api/datasets` — admin/analyst only; multipart field `file`
- `GET /api/datasets` — authenticated
- `GET /api/datasets/{id}` — authenticated, first 1,000 rows
- `GET /api/datasets/{id}/analysis` — authenticated
- `DELETE /api/datasets/{id}` — admin only
- `GET /api/audit` — admin only

## Before public production deployment
This repository is a runnable baseline, not a security-audited production certification. Before exposing it to the public internet:
- Put it behind HTTPS using a maintained reverse proxy / managed ingress.
- Set `CORS_ORIGINS` to the exact trusted frontend origin(s).
- Use a secret manager for database/JWT secrets; rotate them.
- Add rate limiting and login throttling, account lockout/recovery, MFA, and token revocation/refresh strategy.
- Add Alembic migrations, automated backups, restore drills, monitoring, alerting, and structured logs.
- Add tenant/workspace-level authorization if multiple organizations will use the same instance.
- Review upload malware scanning, retention/deletion policy, privacy requirements, and resource limits.
- Run dependency and container vulnerability scans and independent security testing.
- Avoid uploading personal, sensitive, or confidential data until the relevant privacy/security review is complete.

The analysis is descriptive only; it does not identify people, infer sensitive traits, or perform covert surveillance or unauthorized access.

## Free public deployment (Render + Neon)
A `render.yaml` Blueprint and Render-compatible Docker port command are included.
1. Push this folder to a private GitHub repository.
2. Create a free PostgreSQL project on Neon and copy its pooled or direct connection string. Keep the password private.
3. In Render, create a new Blueprint from the GitHub repository and select the free web plan.
4. Set `DATABASE_URL` to the Neon connection string, `ADMIN_PASSWORD` to a strong unique password, and review the generated `JWT_SECRET`.
5. Deploy. Render provides an HTTPS `*.onrender.com` URL.
6. Free Render web services sleep after 15 minutes idle; the first request may take around a minute. Use Neon rather than Render's free Postgres for persistence because Render's free database expires after 30 days.

For a public deployment, change `CORS_ORIGINS` from `*` to the exact deployed origin once the Render URL is known. Do not use real sensitive datasets on a hobby deployment without reviewing security, privacy, backups, and retention.