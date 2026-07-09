"""Tests for the /api/v1/pipeline/run endpoint."""


def test_pipeline_success(client, stub_agent_service):
    resp = client.post(
        "/api/v1/pipeline/run",
        json={"prompt": "Write a function that checks if a number is prime."},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["generated_code"]
    assert body["review_comments"]
    assert body["refactored_code"]
    assert body["session_id"]
    assert body["user_id"]
    assert stub_agent_service.calls == [
        "Write a function that checks if a number is prime."
    ]


def test_pipeline_with_user_and_session_id(client, stub_agent_service):
    resp = client.post(
        "/api/v1/pipeline/run",
        json={
            "prompt": "Add two numbers.",
            "user_id": "alice",
            "session_id": "session-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["user_id"] == "alice"
    assert body["session_id"] == "session-1"


def test_pipeline_empty_prompt_rejected(client, stub_agent_service):
    resp = client.post("/api/v1/pipeline/run", json={"prompt": "   "})
    assert resp.status_code == 422


def test_pipeline_missing_prompt_rejected(client, stub_agent_service):
    resp = client.post("/api/v1/pipeline/run", json={})
    assert resp.status_code == 422


def test_pipeline_prompt_too_long_rejected(client, stub_agent_service):
    resp = client.post(
        "/api/v1/pipeline/run", json={"prompt": "a" * 9000}
    )
    assert resp.status_code == 422


def test_pipeline_invalid_user_id_rejected(client, stub_agent_service):
    resp = client.post(
        "/api/v1/pipeline/run",
        json={"prompt": "hi", "user_id": "invalid id with spaces!"},
    )
    assert resp.status_code == 422


def test_pipeline_service_error_returns_502(client, failing_agent_service):
    resp = client.post("/api/v1/pipeline/run", json={"prompt": "hi"})
    assert resp.status_code == 502
    body = resp.json()
    assert body["detail"]


def test_pipeline_timeout_returns_504(client, timeout_agent_service):
    resp = client.post("/api/v1/pipeline/run", json={"prompt": "hi"})
    assert resp.status_code == 504