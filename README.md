# RepoLens

Minimal Django + DRF backend for a Codebase Research AI Agent.

Django + DRF API that clones a GitHub repo, runs a Gemini tool-calling agent over the codebase, and stores sessions and traces in PostgreSQL.

## Stack

- Python 3.12
- Django + Django REST Framework
- PostgreSQL
- Google Gemini (OpenAI-compatible API) for tool calling
- GitPython for repository cloning
- ripgrep for safe code search
- drf-spectacular for Swagger/OpenAPI docs

## What you need

- Docker and Docker Compose, **or** Python 3.12 + PostgreSQL + `git` + `rg` (ripgrep)
- A **Gemini API key** (`GEMINI_API_KEY`)

## Run with Docker (recommended)

```bash
cp .env.example .env
```

Edit `.env` at minimum:

| Variable | Purpose |
|----------|---------|
| `GEMINI_API_KEY` | Required for research |
| `DATABASE_URL` | e.g. `postgres://postgres:postgres@db:5432/repolens` for Compose |
| `DJANGO_SECRET_KEY` | Any random string for dev |

Optional admin user (creates/updates on container start if username is set):

| Variable | Purpose |
|----------|---------|
| `DJANGO_SUPERUSER_USERNAME` | Admin login |
| `DJANGO_SUPERUSER_EMAIL` | Admin email |
| `DJANGO_SUPERUSER_PASSWORD` | Admin password |

```bash
docker compose up --build
```

On start, the web container **runs migrations**, **collectstatic**, then Gunicorn.

- App: http://localhost:8000
- Swagger: http://localhost:8000/api/v1/schema/swagger-ui/
- Admin (if superuser env is set): http://localhost:8000/admin/

Postgres from your machine: localhost:5433 → container port `5432`.

## Database migrations

**Docker:** handled automatically in `docker-entrypoint.sh` (`migrate --noinput`).

## API (quick test)

No CSRF header needed for these JSON endpoints.

```bash
curl -s -X POST http://localhost:8000/api/v1/research/ \
  -H "Content-Type: application/json" \
  -d '{"repo_url":"https://github.com/owner/public-repo.git","question":"How is routing set up?"}'

curl -s http://localhost:8000/api/v1/sessions/
curl -s http://localhost:8000/api/v1/sessions/1/
```

Use **`localhost`** in the browser, not `0.0.0.0`.

## Notes

- Repos clone under `/repositories` in Docker (override with `REPOSITORIES_ROOT`).
- Public repos work out of the box; private repos need credentials (not wired in this minimal setup).
- Agent uses bounded search and file reads; tool calls and findings are stored in the DB.
