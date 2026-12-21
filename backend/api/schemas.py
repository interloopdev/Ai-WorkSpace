"""DTOs. C# comparison: request/response records with DataAnnotations validation."""
from typing import Literal

from pydantic import BaseModel, Field

Provider = Literal["local", "openai"]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    provider: Provider | None = None
    thread_id: str | None = None


class ResearchRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    provider: Provider | None = None
    email_to: str | None = None


class CodeReviewRequest(BaseModel):
    repo_path: str = Field(min_length=1, max_length=300)
    provider: Provider | None = None
    generate_tests: bool = True
    run_tests: bool = False


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]
