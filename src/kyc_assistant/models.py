from typing import Any, Literal
from pydantic import BaseModel, Field


class Requirement(BaseModel):
    requirement_id: str
    statement: str
    categories: list[str] = Field(default_factory=list)
    source: str | None = None
    business_justification: str | None = None
    priority: Literal["must", "should", "could", "wont", "unset"] = "unset"
    dependencies: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    applicable_regulations: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high", "critical", "unset"] = "unset"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    approval_status: Literal["pending", "accepted", "rejected", "edited"] = "pending"


class AuditEvent(BaseModel):
    event_type: str
    session_id: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ProjectState(BaseModel):
    session_id: str
    scenario: str = ""
    clarification_round: int = 0
    missing_items: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    answers: dict[str, str] = Field(default_factory=dict)
    requirements: list[Requirement] = Field(default_factory=list)
    sdlc_factors: dict[str, Any] = Field(default_factory=dict)
    sdlc_ranking: list[dict[str, Any]] = Field(default_factory=list)
    sdlc_approved: bool = False
    srs_path: str | None = None
    audit_events: list[AuditEvent] = Field(default_factory=list)
