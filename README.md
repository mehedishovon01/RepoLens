# RepoLens

Minimal Django + DRF backend for a Codebase Research AI Agent.

## Stack

- Python 3.12
- Django + Django REST Framework
- PostgreSQL
- Google Gemini (OpenAI-compatible API) for tool calling
- GitPython for repository cloning
- ripgrep for safe code search
- drf-spectacular for Swagger/OpenAPI docs

## Run With Docker

```bash
cp .env.example .env
# set GEMINI_API_KEY in .env (Google AI Studio / Gemini API key)
docker compose up --build
```
`If you setup the Super Admin credentials on the .env, then the docker up will create a super admin`

You will find the URL below
```text
http://localhost:8000/admin
```


The web service waits for Postgres, runs migrations, collects static files, and starts Gunicorn on `http://localhost:8000`.

Postgres is available from the host at `localhost:5433`. Inside Docker, the app connects to `db:5432`.

## API Docs

Use `localhost` in the browser:

```text
http://localhost:8000/api/v1/schema/swagger-ui/
```

OpenAPI schema:

```text
http://localhost:8000/api/v1/schema/
```

## API

The JSON API does not use session authentication, so you do not need a CSRF token for `curl` or Swagger `Try it out` (omit `X-CSRFTOKEN` and cookies unless you add session auth later).

Create a research session:

```bash
curl -X POST http://localhost:8000/api/v1/research/ \
  -H "Content-Type: application/json" \
  -d '{"repo_url":"https://github.com/django/django.git","question":"Where are URL routes handled?"}'
```

List sessions:

```bash
curl http://localhost:8000/api/v1/sessions/
```

Session detail:

```bash
curl http://localhost:8000/api/v1/sessions/1/
```

## Notes

Repositories are cloned under `/repositories` by default. Set `REPOSITORIES_ROOT` to change this.

Only public repositories are supported by default. Private or inaccessible repositories return a structured `400` response.

The agent does not load a full repository into memory. It uses bounded `rg` searches and limited file reads, and stores sessions, tool calls, and findings in PostgreSQL.
