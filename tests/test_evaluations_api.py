import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from agents.models import Agent, AgentProfile
from database import Base, get_db
from main import app
import api.evaluations as evaluations_api
import runners.evaluation as evaluation


@pytest.fixture
def db_session():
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

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    yield db

    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def registered_agent(db_session):
    agent = Agent(
        name="API Evaluation Agent",
        provider="Test Provider",
        endpoint="https://example.com/agent",
        version="1.0",
        auth_type="none",
        profile=AgentProfile(
            claimed_capabilities=["echo"],
            protocols=["A2A", "MCP"],
            input_types=["text"],
            output_types=["text"],
        ),
    )

    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)

    return agent


@pytest.fixture
def mock_protocol_checks(monkeypatch):
    def _capability_execution(protocol):
        return {
            "status": "PASS",
            "total": 1,
            "executed": 1,
            "passed": 1,
            "failed": 0,
            "not_run": 0,
            "accuracy": 100.0,
            "test_cases": [
                {
                    "test_case_id": f"{protocol.lower()}-echo-001",
                    "name": "Echo verification",
                    "capability": "echo",
                    "status": "PASS",
                },
            ],
        }

    async def mock_a2a(endpoint):
        return {
            "protocol": "A2A",
            "status": "PASS",
            "capability_execution": _capability_execution("A2A"),
        }

    def mock_mcp(endpoint):
        return {
            "protocol": "MCP",
            "status": "PASS",
            "capability_execution": _capability_execution("MCP"),
        }

    monkeypatch.setattr(evaluation, "evaluate_a2a", mock_a2a)
    monkeypatch.setattr(evaluation, "evaluate_mcp", mock_mcp)


def test_run_agent_evaluation(
    client,
    registered_agent,
    mock_protocol_checks,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    response = client.post(
        f"/evaluations/{registered_agent.id}"
    )

    assert response.status_code == 200

    report = response.json()

    assert report["status"] == "PASS"
    assert report["agent"]["name"] == "API Evaluation Agent"
    assert report["protocols"]["A2A"]["status"] == "PASS"
    assert report["protocols"]["MCP"]["status"] == "PASS"
    assert report["status_breakdown"]["protocol_compliance"] == "PASS"
    assert report["status_breakdown"]["capability_execution"] == "PASS"
    assert report["protocols"]["A2A"]["qualification"]["status"] == "PASS"
    assert report["protocols"]["A2A"]["qualification"]["test_cases"][0]["capability"] == "echo"
    assert report["protocols"]["MCP"]["qualification"]["status"] == "PASS"
    assert report["evaluation_id"]


def test_run_evaluation_for_unknown_agent(client):
    response = client.post("/evaluations/9999")

    assert response.status_code == 404


def test_get_evaluation_report(
    client,
    registered_agent,
    mock_protocol_checks,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    create_response = client.post(
        f"/evaluations/{registered_agent.id}"
    )

    evaluation_id = create_response.json()["evaluation_id"]

    response = client.get(
        f"/evaluations/{evaluation_id}"
    )

    assert response.status_code == 200
    assert response.json()["evaluation_id"] == evaluation_id


def test_get_unknown_evaluation_report(client):
    response = client.get(
        "/evaluations/agent-1-20260101T120000Z"
    )

    assert response.status_code == 404


def test_get_evaluation_rejects_invalid_id(client):
    response = client.get(
        "/evaluations/../../some-file"
    )

    assert response.status_code in (400, 404)


def test_list_agent_evaluations(
    client,
    registered_agent,
    mock_protocol_checks,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    client.post(f"/evaluations/{registered_agent.id}")
    client.post(f"/evaluations/{registered_agent.id}")

    response = client.get(
        f"/evaluations/agent/{registered_agent.id}"
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_list_evaluations_for_unknown_agent(client):
    response = client.get("/evaluations/agent/9999")

    assert response.status_code == 404

def test_evidence_integrity_detects_tampering(
    client, db_session, registered_agent,
    mock_protocol_checks, monkeypatch, tmp_path,
):
    from reports.models import VerificationEvidence

    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    response = client.post(f"/evaluations/{registered_agent.id}")
    assert response.status_code == 200
    evaluation_id = response.json()["evaluation_id"]

    integrity = client.get(f"/evaluations/integrity/{evaluation_id}")
    assert integrity.status_code == 200
    assert integrity.json()["valid"] is True

    record = db_session.query(VerificationEvidence).filter_by(
        evaluation_id=evaluation_id
    ).one()

    modified = dict(record.report)
    modified["status"] = "TAMPERED"
    record.report = modified
    db_session.commit()

    integrity = client.get(f"/evaluations/integrity/{evaluation_id}")
    assert integrity.status_code == 200
    assert integrity.json()["valid"] is False


def test_evidence_survives_agent_deletion(
    client, db_session, registered_agent,
    mock_protocol_checks, monkeypatch, tmp_path,
):
    from reports.models import VerificationEvidence

    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    response = client.post(f"/evaluations/{registered_agent.id}")
    assert response.status_code == 200
    evaluation_id = response.json()["evaluation_id"]

    db_session.delete(registered_agent)
    db_session.commit()

    persisted = db_session.query(VerificationEvidence).filter_by(
        evaluation_id=evaluation_id
    ).one_or_none()

    assert persisted is not None
    assert persisted.agent_snapshot["name"] == "API Evaluation Agent"

    report_response = client.get(f"/evaluations/{evaluation_id}")
    assert report_response.status_code == 200
    assert report_response.json()["evaluation_id"] == evaluation_id
