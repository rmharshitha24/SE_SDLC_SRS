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
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    applicable_regulations: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high", "critical", "unset"] = "unset"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    approval_status: Literal["pending", "accepted", "rejected", "edited"] = "pending"
    review_note: str | None = None
    quality_flags: list[str] = Field(default_factory=list)


class AuditEvent(BaseModel):
    event_type: str
    session_id: str
    payload: dict[str, Any] = Field(default_factory=dict)


class OpenIssue(BaseModel):
    issue_id: str
    topic: str
    description: str
    suggested_owner: str = "Product owner"
    target_gate: str = "Before pilot"



class ProjectState(BaseModel):
    session_id: str
    domain: str = "General banking project"
    scenario: str = ""
    clarification_round: int = 0
    clarification_history: list[dict[str, Any]] = Field(default_factory=list)
    clarification_topics_asked: list[str] = Field(default_factory=list)
    stage: str = "brief"
    missing_items: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    answers: dict[str, str] = Field(default_factory=dict)
    requirements: list[Requirement] = Field(default_factory=list)
    sdlc_factors: dict[str, Any] = Field(default_factory=dict)
    sdlc_factor_sources: dict[str, str] = Field(default_factory=dict)
    sdlc_ranking: list[dict[str, Any]] = Field(default_factory=list)
    sdlc_explanation: dict[str, Any] = Field(default_factory=dict)
    sdlc_approved: bool = False
    srs_path: str | None = None
    srs_validation: dict[str, Any] = Field(default_factory=dict)
    srs_approved: bool = False
    audit_events: list[AuditEvent] = Field(default_factory=list)
    generation_error: str | None = None
    retry_action: str | None = None
    warnings: list[str] = Field(default_factory=list)
    input_notices: list[str] = Field(default_factory=list)
    open_issues: list[OpenIssue] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    answers_by_topic: dict[str, str] = Field(default_factory=dict)
    question_topics: dict[str, str] = Field(default_factory=dict)
    topic_attempts: dict[str, int] = Field(default_factory=dict)
