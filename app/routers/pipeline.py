"""Endpoints for running the code-writer/reviewer/refactorer agent pipeline."""

import logging

from fastapi import APIRouter, HTTPException, Request, status

from app.schemas import PipelineRequest, PipelineResponse
from app.services.agent_service import (
    AgentServiceError,
    AgentTimeoutError,
    get_agent_service,
)

logger = logging.getLogger("app.routers.pipeline")

router = APIRouter(prefix="/api/v1", tags=["pipeline"])


@router.post(
    "/pipeline/run",
    response_model=PipelineResponse,
    status_code=status.HTTP_200_OK,
    summary="Run the code writer -> reviewer -> refactorer agent pipeline",
    responses={
        504: {"description": "Agent pipeline timed out"},
        502: {"description": "Agent pipeline failed"},
    },
)
async def run_pipeline(payload: PipelineRequest, request: Request) -> PipelineResponse:
    """Runs the sequential ADK agent pipeline for the given prompt.

    The pipeline consists of three sub-agents executed in order:
    1. CodeWriterAgent - generates initial Python code.
    2. CodeReviewerAgent - reviews the generated code.
    3. CodeRefactorerAgent - refactors the code based on the review.
    """
    service = get_agent_service()
    request_id = getattr(request.state, "request_id", None)

    try:
        result = await service.run_pipeline(
            prompt=payload.prompt,
            user_id=payload.user_id,
            session_id=payload.session_id,
        )
    except AgentTimeoutError as exc:
        logger.warning("[%s] Pipeline timeout: %s", request_id, exc)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc)
        ) from exc
    except AgentServiceError as exc:
        logger.error("[%s] Pipeline error: %s", request_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The agent pipeline failed to process the request.",
        ) from exc

    return PipelineResponse(**result)