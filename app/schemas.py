"""Pydantic request/response models for the API."""

import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class PipelineRequest(BaseModel):
    """Request body for running the code pipeline agent."""

    prompt: str = Field(
        ...,
        min_length=1,
        max_length=8000,
        description="The coding task/specification for the agent pipeline to work on.",
        examples=["Write a function that checks if a number is prime."],
    )
    user_id: Optional[str] = Field(
        default=None,
        max_length=128,
        description="Optional caller-supplied user identifier for session tracking.",
    )
    session_id: Optional[str] = Field(
        default=None,
        max_length=128,
        description="Optional session identifier to continue an existing conversation.",
    )

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("prompt must not be empty or whitespace only.")
        if _CONTROL_CHARS_RE.search(value):
            raise ValueError("prompt contains invalid control characters.")
        return value

    @field_validator("user_id", "session_id")
    @classmethod
    def validate_ids(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,128}", value):
            raise ValueError(
                "id must be alphanumeric with optional '_' or '-', max 128 chars."
            )
        return value


class PipelineResponse(BaseModel):
    """Response body returned after running the code pipeline agent."""

    session_id: str
    user_id: str
    generated_code: Optional[str] = None
    review_comments: Optional[str] = None
    refactored_code: Optional[str] = None
    final_response: Optional[str] = None
    raw_state: Dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    app_name: str
    version: str


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    error: str
    detail: Optional[str] = None
    request_id: Optional[str] = None