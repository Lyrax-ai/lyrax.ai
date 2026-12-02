from datetime import datetime
from typing import Iterable

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from agents.models import Agent, AgentProfile
from database import get_db
from reports.models import VerificationEvidence
from schemas.agent import (
    AgentCreate,
    AgentEvaluationSummary,
    AgentResponse,
    AgentUpdate,
    QualificationResponse,
)


router = APIRouter(prefix="/agents", tags=["Agents"])


def _normalize_query_values(values: list[str] | None) -> set[str]:
    if not values:
        return set()

    normalized = {
        value.strip().lower()
        for value in values
        if isinstance(value, str) and value.strip()
    }
    return normalized


def _values_match(required: set[str], provided: Iterable[str] | None) -> bool:
    if not required:
        return True

    if not provided:
        return False

    normalized = {
        value.strip().lower()
        for value in provided
        if isinstance(value, str) and value.strip()
    }

    return required.issubset(normalized)


def _agent_matches_filters(
    agent: Agent,
    capabilities: set[str],
    protocols: set[str],
    use_cases: set[str],
    marketplace: str | None,
) -> bool:
    if marketplace:
        candidate = agent.marketplace
        if not candidate or candidate.strip().lower() != marketplace:
            return False

    profile = agent.profile

    if profile is None:
        return not (capabilities or protocols or use_cases)

    if not _values_match(capabilities, profile.claimed_capabilities):
        return False

    if not _values_match(protocols, profile.protocols):
        return False

    if not _values_match(use_cases, profile.use_cases):
        return False

    return True


def _determine_status_from_entries(entries: Iterable[dict]) -> str:
    statuses = {
        entry.get("status", "NOT_RUN")
        for entry in entries
        if isinstance(entry, dict)
    }

    if not statuses:
        return "NOT_RUN"

    if "FAIL" in statuses:
        return "FAIL"

    if "UNSUPPORTED" in statuses:
        return "UNSUPPORTED"

    if "NOT_RUN" in statuses:
        return "NOT_RUN"

    return "PASS"


def _capability_entries(capabilities: dict | None) -> list[dict]:
    if not isinstance(capabilities, dict):
        return []

    return [
        value
        for key, value in capabilities.items()
        if key != "test_case_loading" and isinstance(value, dict)
    ]


def _build_status_breakdown(report: dict | None) -> dict[str, str | None]:
    if not isinstance(report, dict):
        return {}

    breakdown = report.get("status_breakdown")

    if isinstance(breakdown, dict):
        return breakdown

    protocol_entries = (
        report.get("protocols") or {}
        if isinstance(report.get("protocols"), dict)
        else {}
    )

    capability_entries = _capability_entries(report.get("capabilities"))
    protocol_status = _determine_status_from_entries(
        protocol_entries.values()
        if protocol_entries
        else []
    )
    capability_status = _determine_status_from_entries(capability_entries)
    overall_status = report.get("status") or protocol_status

    return {
        "existence": "evaluated",
        "protocol_compliance": protocol_status,
        "capability_execution": capability_status,
        "overall": overall_status,
    }


def _parse_evaluated_at(value: str | None) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        return datetime.fromisoformat(value)
    except ValueError:
        iso = value
        if iso.endswith("Z"):
            try:
                return datetime.fromisoformat(iso.replace("Z", "+00:00"))
            except ValueError:
                return None
        return None


def _build_agent_evaluation_summary(
    record: VerificationEvidence | None,
) -> AgentEvaluationSummary:
    if record is None:
        return AgentEvaluationSummary(
            existence="unverified",
        )

    report = record.report or {}
    breakdown = _build_status_breakdown(report)
    evaluated_at = _parse_evaluated_at(report.get("evaluated_at"))

    return AgentEvaluationSummary(
        existence=breakdown.get("existence", "evaluated"),
        protocol_compliance=breakdown.get("protocol_compliance"),
        capability_execution=breakdown.get("capability_execution"),
        overall=breakdown.get("overall") or report.get("status"),
        evaluated_at=evaluated_at,
    )


def _latest_evidence_map(db: Session) -> dict[int, VerificationEvidence]:
    records = (
        db.query(VerificationEvidence)
        .order_by(VerificationEvidence.agent_id, VerificationEvidence.evaluated_at.desc())
        .all()
    )

    latest: dict[int, VerificationEvidence] = {}

    for record in records:
        if record.agent_id not in latest:
            latest[record.agent_id] = record

    return latest


def _normalize_requested_capabilities(
    values: list[str] | None
) -> list[tuple[str, str]]:
    if not values:
        return []

    normalized = []
    seen: set[str] = set()

    for value in values:
        if not isinstance(value, str):
            continue

        clean = value.strip()
        if not clean:
            continue

        key = clean.lower()
        if key in seen:
            continue

        seen.add(key)
        normalized.append((clean, key))

    return normalized


def _protocol_report_map(report: dict | None) -> dict[str, dict]:
    payload = report or {}
    protocols = payload.get("protocols")

    if not isinstance(protocols, dict):
        return {}

    normalized: dict[str, dict] = {}

    for name, content in protocols.items():
        if not isinstance(name, str):
            continue

        normalized[name.upper()] = {
            "name": name,
            "payload": content if isinstance(content, dict) else {},
        }

    return normalized


def _matching_test_cases(
    qualification: dict | None,
    capability_name: str,
) -> list[dict]:
    if not isinstance(qualification, dict):
        return []

    test_cases = qualification.get("test_cases") or []

    if not isinstance(test_cases, list):
        return []

    results: list[dict] = []

    for case in test_cases:
        if not isinstance(case, dict):
            continue

        capability = case.get("capability")

        if not isinstance(capability, str):
            continue

        if capability.strip().lower() == capability_name:
            results.append(case)

    return results


def _average_accuracy(cases: list[dict]) -> float | None:
    accuracies = [
        case["accuracy"]
        for case in cases
        if isinstance(case.get("accuracy"), (int, float))
    ]

    if not accuracies:
        return None

    return round(sum(accuracies) / len(accuracies), 2)


def _derive_execution_outcome(
    matching_cases: list[dict],
    evidence_present: bool,
) -> str:
    if not evidence_present:
        return "NO_EVIDENCE"

    if not matching_cases:
        return "NO_EVIDENCE"

    statuses = {
        case.get("status") for case in matching_cases
        if isinstance(case.get("status"), str)
    }

    if "FAIL" in statuses:
        return "FAIL"

    if "PASS" in statuses:
        return "PASS"

    if statuses == {"NOT_RUN"}:
        return "NOT_RUN"

    return "NOT_RUN"


def _build_protocol_candidates(agent: Agent, reports: dict[str, dict]) -> list[str]:
    declared = {
        protocol.strip().upper()
        for protocol in (
            agent.profile.protocols
            if agent.profile and isinstance(agent.profile.protocols, list)
            else []
        )
        if isinstance(protocol, str) and protocol.strip()
    }

    candidates = set(declared)
    candidates.update(reports.keys())

    return sorted(candidates)


def _build_protocol_qualification(
    protocol_key: str,
    context: dict | None,
    capability_norm: str,
    evidence_present: bool,
) -> dict:
    display = context["name"] if context else protocol_key
    payload = context["payload"] if context else {}
    qualification = payload.get("qualification")
    if not isinstance(qualification, dict):
        qualification = {}

    matching_cases = _matching_test_cases(
        qualification,
        capability_norm,
    )

    runs = sum(
        1
        for case in matching_cases
        if case.get("status") in {"PASS", "FAIL"}
    )
    passed = sum(
        1
        for case in matching_cases
        if case.get("status") == "PASS"
    )

    return {
        "protocol": display,
        "actual_execution_outcome": _derive_execution_outcome(
            matching_cases,
            evidence_present,
        ),
        "accuracy": _average_accuracy(matching_cases),
        "test_cases_run": runs,
        "test_cases_passed": passed,
        "performance": qualification.get("performance"),
        "reliability": qualification.get("reliability"),
    }


@router.post("/", response_model=AgentResponse, status_code=201)
def register_agent(payload: AgentCreate, db: Session = Depends(get_db)):
    data = payload.model_dump()
    profile_data = data.pop("profile")

    agent = Agent(**data)
    agent.profile = AgentProfile(**profile_data)

    db.add(agent)
    db.commit()
    db.refresh(agent)

    agent.evaluation_summary = _build_agent_evaluation_summary(None)

    return agent


@router.get("/", response_model=list[AgentResponse])
def list_agents(
    capabilities: list[str] | None = Query(None),
    protocols: list[str] | None = Query(None),
    use_cases: list[str] | None = Query(None),
    marketplace: str | None = None,
    db: Session = Depends(get_db),
):
    marketplace_filter = (
        marketplace.strip().lower()
        if isinstance(marketplace, str) and marketplace.strip()
        else None
    )

    capability_filter = _normalize_query_values(capabilities)
    protocol_filter = _normalize_query_values(protocols)
    use_case_filter = _normalize_query_values(use_cases)

    agents = (
        db.query(Agent)
        .options(joinedload(Agent.profile))
        .order_by(Agent.id)
        .all()
    )

    latest_evidence = _latest_evidence_map(db)

    filtered_agents = [
        agent
        for agent in agents
        if _agent_matches_filters(
            agent,
            capability_filter,
            protocol_filter,
            use_case_filter,
            marketplace_filter,
        )
    ]

    for agent in filtered_agents:
        agent.evaluation_summary = _build_agent_evaluation_summary(
            latest_evidence.get(agent.id)
        )

    return filtered_agents


@router.get("/{agent_id}", response_model=AgentResponse)
def get_agent(agent_id: int, db: Session = Depends(get_db)):
    agent = (
        db.query(Agent)
        .options(joinedload(Agent.profile))
        .filter(Agent.id == agent_id)
        .first()
    )

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    record = (
        db.query(VerificationEvidence)
        .filter(VerificationEvidence.agent_id == agent.id)
        .order_by(VerificationEvidence.evaluated_at.desc())
        .first()
    )

    agent.evaluation_summary = _build_agent_evaluation_summary(record)

    return agent


@router.get("/{agent_id}/qualification", response_model=QualificationResponse)
def get_agent_qualification(
    agent_id: int,
    capabilities: list[str] | None = Query(None),
    db: Session = Depends(get_db),
):
    requested = _normalize_requested_capabilities(capabilities)

    if not requested:
        raise HTTPException(
            status_code=422,
            detail="At least one capability must be requested.",
        )

    agent = (
        db.query(Agent)
        .options(joinedload(Agent.profile))
        .filter(Agent.id == agent_id)
        .first()
    )

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    record = (
        db.query(VerificationEvidence)
        .filter(VerificationEvidence.agent_id == agent.id)
        .order_by(VerificationEvidence.evaluated_at.desc())
        .first()
    )

    evidence_present = record is not None
    protocol_reports = _protocol_report_map(record.report if record else None)
    protocol_candidates = _build_protocol_candidates(agent, protocol_reports)
    declared_claims = _normalize_query_values(
        agent.profile.claimed_capabilities if agent.profile else None
    )

    findings = []

    for display, normalized in requested:
        protocols = [
            _build_protocol_qualification(
                protocol_key,
                protocol_reports.get(protocol_key),
                normalized,
                evidence_present,
            )
            for protocol_key in protocol_candidates
        ]

        findings.append({
            "capability": display,
            "declared": normalized in declared_claims,
            "evidence_available": evidence_present,
            "protocols": protocols,
        })

    return QualificationResponse(
        agent_id=agent.id,
        agent_name=agent.name,
        requested_capabilities=[display for display, _ in requested],
        findings=findings,
    )


@router.put("/{agent_id}", response_model=AgentResponse)
def update_agent(
    agent_id: int,
    payload: AgentUpdate,
    db: Session = Depends(get_db),
):
    agent = (
        db.query(Agent)
        .options(joinedload(Agent.profile))
        .filter(Agent.id == agent_id)
        .first()
    )

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    data = payload.model_dump(exclude_unset=True)
    profile_data = data.pop("profile", None)

    for key, value in data.items():
        setattr(agent, key, value)

    if profile_data is not None:
        if agent.profile is None:
            agent.profile = AgentProfile(**profile_data)
        else:
            for key, value in profile_data.items():
                setattr(agent.profile, key, value)

    db.commit()
    db.refresh(agent)

    record = (
        db.query(VerificationEvidence)
        .filter(VerificationEvidence.agent_id == agent.id)
        .order_by(VerificationEvidence.evaluated_at.desc())
        .first()
    )

    agent.evaluation_summary = _build_agent_evaluation_summary(record)

    return agent


@router.delete("/{agent_id}", status_code=204)
def delete_agent(agent_id: int, db: Session = Depends(get_db)):
    agent = db.query(Agent).filter(Agent.id == agent_id).first()

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    db.delete(agent)
    db.commit()
