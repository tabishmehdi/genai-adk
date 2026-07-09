# Code Pipeline Agent API

A production-ready FastAPI service exposing the Google ADK `SequentialAgent`
pipeline defined in `multi_tool_agent/agent.py` (CodeWriterAgent →
CodeReviewerAgent → CodeRefactorerAgent).

## Features

- **FastAPI** app with an application factory (`app/main.py`)
- **Pydantic v2** request/response validation (`app/schemas.py`)
- **Settings via environment variables** (`app/config.py`, using
  `pydantic-settings`), reading `multi_tool_agent/.env` or `.env`
- **Service layer** wrapping the ADK `InMemoryRunner` (`app/services/agent_service.py`)
- Health/readiness probes: `GET /healthz`, `GET /readyz`
- Structured error handling (422 validation errors, 502 agent failures, 504
  timeouts, 500 fallback) with a request-id attached to every response
- CORS middleware, request-id middleware, and a simple in-memory rate limiter
- Auto-generated OpenAPI docs at `/docs` and `/redoc`
- Dockerfile for containerized deployment (runs as non-root user, includes a
  `HEALTHCHECK`)
- Test suite (`tests/`) using `pytest` + `fastapi.testclient.TestClient` with
  the agent service stubbed out (no live network calls required)

## Project layout

```
app/
  main.py             # FastAPI app factory + lifespan + exception handlers
  config.py            # Settings (env vars / .env)
  schemas.py           # Pydantic request/response models
  middleware.py        # Request-ID + rate limit middleware
  routers/
    health.py          # /healthz, /readyz
    pipeline.py         # /api/v1/pipeline/run
  services/
    agent_service.py    # Wraps google.adk.runners.InMemoryRunner
multi_tool_agent/
  agent.py              # Existing ADK SequentialAgent pipeline (unchanged)
tests/
  conftest.py           # Fixtures: TestClient + stubbed AgentService
  test_health.py
  test_pipeline.py
Dockerfile
requirements.txt
```

## Setup

```bash
python -m venv venv
venv\Scripts\activate            # Windows
pip install -r requirements.txt
```

Set your Gemini API key in `multi_tool_agent/.env` (already present in this
repo) or in a root `.env`:

```
GOOGLE_API_KEY="your-api-key"
```

## Running locally

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Then open http://localhost:8000/docs for interactive API docs.

## API

### `GET /healthz`
Liveness probe. Returns `{"status": "ok", ...}`.

### `GET /readyz`
Readiness probe.

### `POST /api/v1/pipeline/run`

Request body:

```json
{
  "prompt": "Write a function that checks if a number is prime.",
  "user_id": "optional-user-id",
  "session_id": "optional-session-id"
}
```

Response body:

```json
{
  "session_id": "…",
  "user_id": "…",
  "generated_code": "```python\n...\n```",
  "review_comments": "…",
  "refactored_code": "```python\n...\n```",
  "final_response": "…",
  "raw_state": { "...": "..." }
}
```

Example:

```bash
curl -X POST http://localhost:8000/api/v1/pipeline/run \
  -H "Content-Type: application/json" \
  -d "{\"prompt\": \"Write a function that checks if a number is prime.\"}"
```

## Running tests

```bash
pytest -v
```

All endpoint tests stub out the ADK agent service, so they run fully offline
and do not call the Gemini API.

## Docker

```bash
docker build -t code-pipeline-agent-api .
docker run -p 8000:8000 --env-file multi_tool_agent/.env code-pipeline-agent-api
```

## Production notes

- The default session/artifact/memory services are **in-memory** (via
  `InMemoryRunner`), which is fine for a single-process deployment or demo.
  For horizontally-scaled deployments, replace the session service with a
  persistent implementation (e.g. `DatabaseSessionService`) and back the rate
  limiter with a shared store (e.g. Redis) instead of the in-process
  dictionary in `app/middleware.py`.
- Configure `CORS_ALLOW_ORIGINS`, `RATE_LIMIT_PER_MINUTE`, and
  `REQUEST_TIMEOUT_SECONDS` via environment variables to match your
  deployment requirements.
- Run behind a reverse proxy/ingress that terminates TLS; the container
  itself serves plain HTTP on port 8000.