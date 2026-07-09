"""Shared pytest fixtures for API tests."""

import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import pytest
from fastapi.testclient import TestClient

# Ensure project root is importable when running `pytest` from repo root.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("GOOGLE_API_KEY", "test-key-not-real")


class StubAgentService:
    """A stub replacement for AgentService used in unit tests.

    Avoids making real network calls to the Gemini API.
    """

    def __init__(self, fail: Optional[Exception] = None):
        self._fail = fail
        self.calls = []

    async def run_pipeline(
        self,
        *,
        prompt: str,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        self.calls.append(prompt)
        if self._fail:
            raise self._fail
        resolved_user_id = user_id or "test-user"
        resolved_session_id = session_id or "test-session"
        return {
            "session_id": resolved_session_id,
            "user_id": resolved_user_id,
            "generated_code": "```python\nprint('hello')\n```",
            "review_comments": "No major issues found.",
            "refactored_code": "```python\nprint('hello')\n```",
            "final_response": "```python\nprint('hello')\n```",
            "raw_state": {
                "generated_code": "```python\nprint('hello')\n```",
                "review_comments": "No major issues found.",
                "refactored_code": "```python\nprint('hello')\n```",
            },
        }

    async def close(self):
        return None


@pytest.fixture
def stub_agent_service(monkeypatch):
    """Patches the pipeline router's agent service accessor with a stub."""
    stub = StubAgentService()

    import app.routers.pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "get_agent_service", lambda: stub)
    return stub


@pytest.fixture
def failing_agent_service(monkeypatch):
    """Patches the pipeline router's agent service accessor to raise errors."""
    from app.services.agent_service import AgentServiceError

    stub = StubAgentService(fail=AgentServiceError("boom"))

    import app.routers.pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "get_agent_service", lambda: stub)
    return stub


@pytest.fixture
def timeout_agent_service(monkeypatch):
    """Patches the pipeline router's agent service accessor to time out."""
    from app.services.agent_service import AgentTimeoutError

    stub = StubAgentService(fail=AgentTimeoutError("timed out"))

    import app.routers.pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "get_agent_service", lambda: stub)
    return stub


@pytest.fixture
def client(monkeypatch):
    """Provides a TestClient with agent-service startup bypassed.

    The app's lifespan eagerly constructs a real AgentService which would
    attempt to import the ADK agent and hit the network. We patch the
    startup/shutdown hooks so tests can run offline and fast.
    """
    import app.main as main_module

    monkeypatch.setattr(main_module, "get_agent_service", lambda: None)

    async def _noop_shutdown():
        return None

    monkeypatch.setattr(main_module, "shutdown_agent_service", _noop_shutdown)

    with TestClient(main_module.app) as test_client:
        yield test_client