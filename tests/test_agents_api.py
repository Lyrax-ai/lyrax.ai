import hashlib
import pytest
import httpx

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from database import Base, get_db
from reports.models import VerificationEvidence
from runners import evaluation as evaluation_runner
from runners import evaluation as evaluation_runner


@pytest.fixture
def test_app():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    app.state.testing_session_factory = TestingSessionLocal

    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    yield app

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.mark.asyncio
async def test_agent_registry_crud(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:

        # Register an agent
        payload = {
            "name": "Test Research Agent",
            "provider": "Test Provider",
            "marketplace": "Lyrax",
            "endpoint": "https://example.com/test",
            "version": "1.0",
            "auth_type": "none",
            "description": "Initial discovery agent",
            "profile": {
                "claimed_capabilities": ["web_research", "summarization"],
                "protocols": ["A2A"],
                "input_types": ["text"],
                "output_types": ["text"],
                "use_cases": ["lead-generation"],
            },
        }

        response = await client.post("/agents/", json=payload)

        assert response.status_code == 201

        agent = response.json()
        agent_id = agent["id"]

        assert agent["name"] == "Test Research Agent"
        assert agent["profile"]["claimed_capabilities"] == [
            "web_research",
            "summarization",
        ]

        # Retrieve the agent
        response = await client.get(f"/agents/{agent_id}")

        assert response.status_code == 200
        assert response.json()["provider"] == "Test Provider"

        # Update the agent
        response = await client.put(
            f"/agents/{agent_id}",
            json={
                "name": "Updated Research Agent",
                "profile": {
                    "claimed_capabilities": ["summarization"],
                    "protocols": ["A2A", "MCP"],
                    "input_types": ["text"],
                    "output_types": ["text", "json"],
                    "use_cases": ["lead-generation", "content-creation"],
                },
                "description": "Summary agent",
            },
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Updated Research Agent"
        assert response.json()["profile"]["protocols"] == ["A2A", "MCP"]
        assert response.json()["profile"]["use_cases"] == [
            "lead-generation",
            "content-creation",
        ]

        # List agents
        response = await client.get("/agents/")

        assert response.status_code == 200
        assert len(response.json()) == 1

        # Delete the agent
        response = await client.delete(f"/agents/{agent_id}")

        assert response.status_code == 204

        # Confirm deletion
        response = await client.get(f"/agents/{agent_id}")

        assert response.status_code == 404


@pytest.mark.asyncio
async def test_invalid_agent_registration(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:

        response = await client.post(
            "/agents/",
            json={
                "name": "A",
                "provider": "Test Provider",
            },
        )

        assert response.status_code == 422


@pytest.mark.asyncio
async def test_list_agents_filters(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        discovery_payload = {
            "name": "Discovery Agent",
            "provider": "Team Alpha",
            "marketplace": "Lyrax",
            "endpoint": "https://example.com/discovery",
            "version": "1.2",
            "auth_type": "none",
            "profile": {
                "claimed_capabilities": ["web_research"],
                "protocols": ["A2A"],
                "input_types": ["text"],
                "output_types": ["text"],
                "use_cases": ["lead-generation"],
            },
        }

        analyst_payload = {
            "name": "Analyst Agent",
            "provider": "Team Beta",
            "marketplace": "Lyrax",
            "endpoint": "https://example.com/analyst",
            "version": "2.0",
            "auth_type": "api_key",
            "profile": {
                "claimed_capabilities": ["summarization"],
                "protocols": ["MCP"],
                "input_types": ["text"],
                "output_types": ["text"],
                "use_cases": ["content-creation"],
            },
        }

        unrelated_payload = {
            "name": "Other Agent",
            "provider": "Team Gamma",
            "marketplace": "Open",
            "endpoint": "https://example.com/other",
            "version": "3.0",
            "auth_type": "none",
            "profile": {
                "claimed_capabilities": ["analysis"],
                "protocols": ["A2A", "MCP"],
                "input_types": ["json"],
                "output_types": ["json"],
                "use_cases": ["data-hub"],
            },
        }

        await client.post("/agents/", json=discovery_payload)
        await client.post("/agents/", json=analyst_payload)
        await client.post("/agents/", json=unrelated_payload)

        response = await client.get(
            "/agents/",
            params={
                "capabilities": ["web_research"],
                "protocols": ["A2A"],
                "use_cases": ["lead-generation"],
                "marketplace": "Lyrax",
            },
        )

        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["name"] == "Discovery Agent"

        response = await client.get(
            "/agents/",
            params={"use_cases": ["content-creation"]},
        )

        assert {item["name"] for item in response.json()} == {"Analyst Agent"}


@pytest.mark.asyncio
async def test_agent_evaluation_summary_reflects_evidence(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        payload = {
            "name": "Summarizer",
            "provider": "Test Provider",
            "marketplace": "Lyrax",
            "endpoint": "https://example.com/summarizer",
            "version": "1.0",
            "auth_type": "none",
            "profile": {
                "claimed_capabilities": ["echo"],
                "protocols": ["A2A"],
                "input_types": ["text"],
                "output_types": ["text"],
                "use_cases": ["knowledge"],
            },
        }

        response = await client.post("/agents/", json=payload)
        agent_id = response.json()["id"]

        assert response.json()["evaluation_summary"]["existence"] == "unverified"

        session = test_app.state.testing_session_factory()
        try:
            report = {
                "evaluation_id": "agent-1-sample",
                "agent": {
                    "id": agent_id,
                    "name": "Summarizer",
                    "provider": "Test Provider",
                    "endpoint": "https://example.com/summarizer",
                    "version": "1.0",
                    "claimed_capabilities": ["echo"],
                },
                "evaluated_at": "2026-12-02T07:15:00+00:00",
                "evaluation_type": "protocol_compliance",
                "status": "FAIL",
                "protocols": {
                    "A2A": {"status": "FAIL"},
                },
                "capabilities": {
                    "A2A": {"status": "FAIL"},
                },
                "status_breakdown": {
                    "existence": "evaluated",
                    "protocol_compliance": "FAIL",
                    "capability_execution": "FAIL",
                    "overall": "FAIL",
                },
                "limitations": [],
            }

            record = VerificationEvidence(
                evaluation_id="agent-1-sample",
                agent_id=agent_id,
                evaluated_at=report["evaluated_at"],
                status="FAIL",
                agent_snapshot=report["agent"],
                report=report,
                evaluator_version="0.1",
                test_suite_version="1",
                evidence_hash=hashlib.sha256(b"report").hexdigest(),
            )

            session.add(record)
            session.commit()
        finally:
            session.close()

        response = await client.get(f"/agents/{agent_id}")
        summary = response.json()["evaluation_summary"]

        assert summary["existence"] == "evaluated"
        assert summary["protocol_compliance"] == "FAIL"
        assert summary["capability_execution"] == "FAIL"
        assert summary["overall"] == "FAIL"


def _persist_evidence_report(app, agent_id, report):
    session = app.state.testing_session_factory()
    try:
        record = VerificationEvidence(
            evaluation_id=report["evaluation_id"],
            agent_id=agent_id,
            evaluated_at=report["evaluated_at"],
            status=report["status"],
            agent_snapshot=report["agent"],
            report=report,
            evaluator_version="0.1",
            test_suite_version="1",
            evidence_hash=evaluation_runner.calculate_evidence_hash(report),
        )

        session.add(record)
        session.commit()
    finally:
        session.close()


@pytest.mark.asyncio
async def test_agent_qualification_requires_capability_param(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get("/agents/1/qualification")

        assert response.status_code == 422


@pytest.mark.asyncio
async def test_agent_qualification_unknown_agent(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/agents/999/qualification",
            params={"capabilities": ["echo"]},
        )

        assert response.status_code == 404


@pytest.mark.asyncio
async def test_agent_qualification_missing_evidence(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        payload = {
            "name": "Discovery Agent",
            "provider": "Sample Provider",
            "marketplace": "Lyrax",
            "endpoint": "https://example.com/discovery",
            "version": "1.0",
            "auth_type": "none",
            "profile": {
                "claimed_capabilities": ["web_research"],
                "protocols": ["A2A"],
                "input_types": ["text"],
                "output_types": ["text"],
                "use_cases": ["discovery"],
            },
        }

        response = await client.post("/agents/", json=payload)
        agent_id = response.json()["id"]

        qualification = await client.get(
            f"/agents/{agent_id}/qualification",
            params={"capabilities": ["web_research"]},
        )

        assert qualification.status_code == 200
        result = qualification.json()
        assert result["requested_capabilities"] == ["web_research"]
        finding = result["findings"][0]
        assert finding["declared"] is True
        assert finding["evidence_available"] is False
        assert finding["protocols"][0]["actual_execution_outcome"] == "NO_EVIDENCE"
        assert finding["protocols"][0]["test_cases_run"] == 0
        assert finding["protocols"][0]["test_cases_passed"] == 0
        assert finding["protocols"][0]["performance"] is None
        assert finding["protocols"][0]["reliability"] is None


@pytest.mark.asyncio
async def test_agent_qualification_mixed_protocol_outcomes(test_app):
    transport = httpx.ASGITransport(app=test_app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as client:
        payload = {
            "name": "Qualification Agent",
            "provider": "Test Provider",
            "marketplace": "Lyrax",
            "endpoint": "https://example.com/qualification",
            "version": "2.0",
            "auth_type": "none",
            "profile": {
                "claimed_capabilities": ["echo"],
                "protocols": ["A2A", "MCP"],
                "input_types": ["text"],
                "output_types": ["text"],
                "use_cases": ["testing"],
            },
        }

        response = await client.post("/agents/", json=payload)
        agent_id = response.json()["id"]

        report = {
            "evaluation_id": f"agent-{agent_id}-20261202T073000Z",
            "agent": {
                "id": agent_id,
                "name": "Qualification Agent",
                "provider": "Test Provider",
                "endpoint": "https://example.com/qualification",
                "version": "2.0",
                "claimed_capabilities": ["echo"],
            },
            "evaluated_at": "2026-12-02T07:30:00+00:00",
            "evaluation_type": "protocol_compliance",
            "status": "FAIL",
            "status_breakdown": {
                "existence": "evaluated",
                "protocol_compliance": "FAIL",
                "capability_execution": "FAIL",
                "overall": "FAIL",
            },
            "protocols": {
                "A2A": {
                    "status": "PASS",
                    "qualification": {
                        "status": "PASS",
                        "accuracy": 100.0,
                        "test_cases": [
                            {
                                "test_case_id": "a2a-echo-001",
                                "capability": "echo",
                                "status": "PASS",
                                "accuracy": 100.0,
                            }
                        ],
                        "performance": {
                            "total_calls": 1,
                            "successful_calls": 1,
                            "failed_calls": 0,
                            "call_failure_rate": 0.0,
                            "wrong_answer_rate": 0.0,
                            "median_latency_ms": 10.0,
                            "p95_latency_ms": 20.0,
                        },
                        "reliability": {
                            "consistency": 100.0,
                            "inputs_evaluated": 1,
                            "random_failures": [],
                            "input_specific_failures": [],
                            "evidence": [
                                {
                                    "input_id": "a2a-echo-001",
                                    "outputs": ["hello"],
                                    "consistent": True,
                                    "matches_expected": True,
                                },
                            ],
                        },
                    },
                },
                "MCP": {
                    "status": "FAIL",
                    "qualification": {
                        "status": "FAIL",
                        "accuracy": 0.0,
                        "test_cases": [
                            {
                                "test_case_id": "mcp-analysis-001",
                                "capability": "analysis",
                                "status": "FAIL",
                                "accuracy": 0.0,
                            }
                        ],
                    },
                },
            },
            "capabilities": {
                "A2A": {"status": "PASS"},
                "MCP": {"status": "FAIL"},
                "test_case_loading": {"status": "PASS"},
            },
            "limitations": [],
        }

        _persist_evidence_report(test_app, agent_id, report)

        qualification = await client.get(
            f"/agents/{agent_id}/qualification",
            params={"capabilities": [" echo", "analysis"]},
        )

        assert qualification.status_code == 200
        payload = qualification.json()
        assert payload["requested_capabilities"] == ["echo", "analysis"]

        echo_finding = next(
            item for item in payload["findings"] if item["capability"] == "echo"
        )

        assert echo_finding["declared"] is True
        assert echo_finding["evidence_available"] is True
        a2a_entry = next(
            proto for proto in echo_finding["protocols"] if proto["protocol"] == "A2A"
        )
        mcp_entry = next(
            proto for proto in echo_finding["protocols"] if proto["protocol"] == "MCP"
        )

        assert a2a_entry["actual_execution_outcome"] == "PASS"
        assert a2a_entry["accuracy"] == 100.0
        assert a2a_entry["test_cases_run"] == 1
        assert a2a_entry["test_cases_passed"] == 1
        assert a2a_entry["performance"]["total_calls"] == 1
        assert a2a_entry["reliability"]["consistency"] == 100.0

        assert mcp_entry["actual_execution_outcome"] == "NO_EVIDENCE"
        assert mcp_entry["test_cases_run"] == 0
        assert mcp_entry["test_cases_passed"] == 0
        assert mcp_entry["performance"] is None
        assert mcp_entry["reliability"] is None

        analysis_finding = next(
            item for item in payload["findings"] if item["capability"] == "analysis"
        )

        assert analysis_finding["declared"] is False
        assert analysis_finding["evidence_available"] is True
        analysis_protocol = next(
            proto for proto in analysis_finding["protocols"] if proto["protocol"] == "MCP"
        )

        assert analysis_protocol["actual_execution_outcome"] == "FAIL"
        assert analysis_protocol["accuracy"] == 0.0
        assert analysis_protocol["test_cases_run"] == 1
        assert analysis_protocol["test_cases_passed"] == 0
        assert analysis_protocol["performance"] is None
        assert analysis_protocol["reliability"] is None
