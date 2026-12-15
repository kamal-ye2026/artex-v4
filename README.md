# ARTEX V4 — FastAPI + PostgreSQL

ARTEX V4 is a locally runnable application: FastAPI backend, PostgreSQL persistence, JWT bearer authentication, Argon2 password hashing, server-side roles, CSV/JSON ingestion and descriptive analysis, and audit events.

## Included
- Dockerized FastAPI API and Arabic dashboard at `/`.
- PostgreSQL persistence.
- Roles: `admin`, `analyst`, `viewer`, enforced by API dependencies.
- CSV and JSON uploads (20 MB default; 100,000 rows maximum).
- Numeric summaries and categorical frequency summaries.
- Audit events for account creation, uploads, analysis, and deletion.
- OpenAPI docs at `/docs`.

## Run locally
1. Install Docker Desktop/Engine with Docker Compose.
2. Copy `.env.example` to `.env`.
3. Set unique strong values for `POSTGRES_PASSWORD`, `JWT_SECRET` (at least 32 characters), and `ADMIN_PASSWORD`. Never commit `.env`.
4. Run `docker compose up --build -d`.
5. Open `http://localhost:8000` and sign in using `ADMIN_USERNAME` and `ADMIN_PASSWORD`.

Stop: `docker compose down`. Delete database data too: `docker compose down -v` (destructive).

## Deploy to Koyeb from this GitHub repository

The repository includes a manual GitHub Actions workflow at `.github/workflows/deploy-koyeb.yml`. It builds from the root `Dockerfile`, deploys the `main` branch, exposes HTTP port 8000, and checks `/api/health`.

### One-time setup
1. Create/sign in to your Koyeb account: https://app.koyeb.com/
2. Create a PostgreSQL database. For a persistent always-available hobby database, an external managed Postgres free tier such as Neon is generally a better fit than Koyeb's free database allowance: Koyeb currently documents only 5 hours of free database compute per month and 1 GB storage. If using Koyeb Postgres, monitor the usage limits and billing.
3. Copy the PostgreSQL connection string. It must be reachable from the Koyeb web service. Keep it private.
4. In GitHub, open this repository → Settings → Secrets and variables → Actions → New repository secret. Add:
   - `KOYEB_API_TOKEN`: create an API token in Koyeb account settings.
   - `ARTEX_DATABASE_URL`: your PostgreSQL connection URL (including SSL requirement if your provider requires it).
   - `ARTEX_JWT_SECRET`: a random secret of at least 32 characters.
   - `ARTEX_ADMIN_PASSWORD`: a strong unique administrator password.
   Do not paste these secrets into source files, issues, or chat messages.
5. In GitHub, open Actions → `Deploy ARTEX V4 to Koyeb` → Run workflow → Run workflow.
6. Wait for the Koyeb deployment to finish. Koyeb will provide an HTTPS `*.koyeb.app` URL. Check that `/api/health` returns `{"status":"ok"}`.

### Koyeb free-tier notes
- Koyeb currently includes one free web instance per organization (512 MB RAM, 0.1 vCPU, 2 GB SSD), restricted to Frankfurt or Washington, D.C. and scaled to zero after one hour without traffic. It is intended for previews and hobby projects, not production.
- Koyeb's free PostgreSQL database is limited to 5 hours of active compute per month and 1 GB storage. It may not suit a continuously used application.
- Keep database data in PostgreSQL, not in the container filesystem. The free web instance does not support persistent volumes.

## API outline
- `GET /api/health` — health
- `POST /api/auth/login` — OAuth2 form login
- `GET /api/auth/me` — current user
- `POST /api/users` — admin only
- `GET /api/users` — admin only
- `POST /api/datasets` — admin/analyst only; multipart field `file`
- `GET /api/datasets` — authenticated
- `GET /api/datasets/{id}` — authenticated, first 1,000 rows
- `GET /api/datasets/{id}/analysis` — authenticated
- `DELETE /api/datasets/{id}` — admin only
- `GET /api/audit` — admin only

## Security before real production use
This is a runnable baseline, not a security-audited production certification. Add rate limiting, login throttling, MFA, token revocation/refresh, database migrations, backups and restore drills, monitoring, upload malware scanning, data retention controls, and independent security testing. Restrict CORS to the exact deployed origin after deployment. Do not upload sensitive or confidential data until security and privacy controls have been reviewed.

The analysis is descriptive only; it does not identify people, infer sensitive traits, or perform covert surveillance or unauthorized access.
