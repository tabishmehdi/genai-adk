"""Service layer wrapping the Google ADK Runner for the code pipeline agent."""

import asyncio
import logging
import os
import uuid
from typing import Any, Dict, Optional

from google.adk.runners import InMemoryRunner
from google.genai import types

from app.config import get_settings

logger = logging.getLogger("app.services.agent_service")


class AgentServiceError(Exception):
    """Raised when the agent pipeline fails to produce a usable result."""


class AgentTimeoutError(AgentServiceError):
    """Raised when the agent pipeline exceeds the configured timeout."""


class AgentService:
    """Encapsulates ADK Runner lifecycle and pipeline execution logic.

    A single instance is created at application startup (see app/main.py) and
    reused across requests. The underlying InMemoryRunner keeps sessions
    in-process, so this service is intended for a single-process deployment.
    For multi-process/horizontally scaled deployments, swap the session
    service for a persistent implementation (e.g. DatabaseSessionService).
    """

    def __init__(self) -> None:
        settings = get_settings()

        # Ensure the google-genai client (used internally by ADK) can see the
        # API key even if it was only present in the .env file.
        if settings.google_api_key and not os.environ.get("GOOGLE_API_KEY"):
            os.environ["GOOGLE_API_KEY"] = settings.google_api_key

        # Imported lazily so that missing/invalid credentials surface at
        # service-construction time with a clear error, not at import time.
        from multi_tool_agent.agent import root_agent

        self._settings = settings
        self._root_agent = root_agent
        self._runner = InMemoryRunner(
            agent=self._root_agent,
            app_name=settings.app_name,
        )

    async def close(self) -> None:
        """Releases runner resources (sessions, plugins, etc.)."""
        await self._runner.close()

    async def run_pipeline(
        self,
        *,
        prompt: str,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Runs the code-writer/reviewer/refactorer pipeline for a prompt.

        Args:
            prompt: The user's coding request.
            user_id: Optional caller-supplied user id; generated if omitted.
            session_id: Optional session id to resume; a new session is
                created if omitted or not found.
            timeout_seconds: Overrides the default request timeout.

        Returns:
            A dict with session/user ids and the state produced by the
            pipeline's agents (generated_code, review_comments,
            refactored_code) plus the final textual response.

        Raises:
            AgentTimeoutError: If the pipeline does not complete in time.
            AgentServiceError: If the pipeline fails for any other reason.
        """
        resolved_user_id = user_id or f"anon-{uuid.uuid4().hex[:12]}"
        timeout = timeout_seconds or self._settings.request_timeout_seconds

        session = await self._get_or_create_session(
            user_id=resolved_user_id, session_id=session_id
        )

        content = types.UserContent(parts=[types.Part(text=prompt)])

        try:
            final_text = await asyncio.wait_for(
                self._consume_run(
                    user_id=resolved_user_id,
                    session_id=session.id,
                    content=content,
                ),
                timeout=timeout,
            )
        except asyncio.TimeoutError as exc:
            logger.warning(
                "Pipeline timed out after %.1fs for session=%s user=%s",
                timeout,
                session.id,
                resolved_user_id,
            )
            raise AgentTimeoutError(
                f"Agent pipeline did not complete within {timeout} seconds."
            ) from exc
        except Exception as exc:  # noqa: BLE001 - surface as service error
            logger.exception("Agent pipeline failed: %s", exc)
            raise AgentServiceError(str(exc)) from exc

        refreshed_session = await self._runner.session_service.get_session(
            app_name=self._settings.app_name,
            user_id=resolved_user_id,
            session_id=session.id,
        )
        state = dict(refreshed_session.state) if refreshed_session else {}

        return {
            "session_id": session.id,
            "user_id": resolved_user_id,
            "generated_code": state.get("generated_code"),
            "review_comments": state.get("review_comments"),
            "refactored_code": state.get("refactored_code"),
            "final_response": final_text,
            "raw_state": state,
        }

    async def _get_or_create_session(self, *, user_id: str, session_id: Optional[str]):
        session_service = self._runner.session_service
        if session_id:
            existing = await session_service.get_session(
                app_name=self._settings.app_name,
                user_id=user_id,
                session_id=session_id,
            )
            if existing:
                return existing
        return await session_service.create_session(
            app_name=self._settings.app_name,
            user_id=user_id,
            session_id=session_id,
        )

    async def _consume_run(
        self, *, user_id: str, session_id: str, content: types.Content
    ) -> str:
        # The pipeline is a SequentialAgent, so each sub-agent emits its own
        # "final response" event. We only want the last one (produced by the
        # final sub-agent in the pipeline), not a concatenation of all of them.
        last_final_text = ""
        async for event in self._runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content,
        ):
            if event.is_final_response() and event.content and event.content.parts:
                text = "".join(
                    part.text for part in event.content.parts if part.text
                )
                if text:
                    last_final_text = text
        return last_final_text.strip()


_agent_service_singleton: Optional[AgentService] = None


def get_agent_service() -> AgentService:
    """Returns the process-wide AgentService singleton (lazy-initialized)."""
    global _agent_service_singleton
    if _agent_service_singleton is None:
        _agent_service_singleton = AgentService()
    return _agent_service_singleton


async def shutdown_agent_service() -> None:
    """Closes and clears the AgentService singleton, if it was created."""
    global _agent_service_singleton
    if _agent_service_singleton is not None:
        await _agent_service_singleton.close()
        _agent_service_singleton = None