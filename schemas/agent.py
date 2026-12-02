from __future__ import annotations

from datetime import datetime

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentProfileCreate(BaseModel):
    claimed_capabilities: list[str] = Field(default_factory=list)
    protocols: list[str] = Field(default_factory=list)
    input_types: list[str] = Field(default_factory=list)
    output_types: list[str] = Field(default_factory=list)
    use_cases: list[str] = Field(default_factory=list)


class AgentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    provider: str = Field(min_length=1, max_length=150)
    marketplace: str | None = None
    endpoint: str | None = None
    version: str | None = None
    auth_type: str = "none"
    description: str | None = None
    profile: AgentProfileCreate = Field(default_factory=AgentProfileCreate)


class AgentUpdate(BaseModel):
    name: str | None = None
    provider: str | None = None
    marketplace: str | None = None
    endpoint: str | None = None
    version: str | None = None
    auth_type: str | None = None
    description: str | None = None
    profile: AgentProfileCreate | None = None


class AgentProfileResponse(AgentProfileCreate):
    model_config = ConfigDict(from_attributes=True)


class AgentEvaluationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    existence: Literal["unverified", "evaluated"]
    protocol_compliance: str | None = None
    capability_execution: str | None = None
    overall: str | None = None
    evaluated_at: datetime | None = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    provider: str
    marketplace: str | None
    endpoint: str | None
    version: str | None
    auth_type: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    profile: AgentProfileResponse | None
    evaluation_summary: AgentEvaluationSummary | None = None


class ProtocolQualificationFinding(BaseModel):
    protocol: str
    actual_execution_outcome: Literal[
        "PASS",
        "FAIL",
        "NOT_RUN",
        "NO_EVIDENCE",
    ]
    accuracy: float | None = None
    test_cases_run: int
    test_cases_passed: int
    performance: dict[str, Any] | None = None
    reliability: dict[str, Any] | None = None


class CapabilityQualificationFinding(BaseModel):
    capability: str
    declared: bool
    evidence_available: bool
    protocols: list[ProtocolQualificationFinding]


class QualificationResponse(BaseModel):
    agent_id: int
    agent_name: str
    requested_capabilities: list[str]
    findings: list[CapabilityQualificationFinding]
