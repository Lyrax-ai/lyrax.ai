import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base
from agents.models import Agent, AgentProfile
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
def registered_agent(db_session):
    agent = Agent(
        name="Test Evaluation Agent",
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


def test_determine_status():
    assert evaluation.determine_status([
        {"status": "PASS"},
        {"status": "PASS"},
    ]) == "PASS"

    assert evaluation.determine_status([
        {"status": "PASS"},
        {"status": "FAIL"},
    ]) == "FAIL"

    assert evaluation.determine_status([
        {"status": "PASS"},
        {"status": "NOT_RUN"},
    ]) == "NOT_RUN"


def test_build_evaluation_report(registered_agent):
    report = evaluation.build_evaluation_report(
        registered_agent,
        {
            "A2A": {"status": "PASS"},
            "MCP": {"status": "PASS"},
        },
    )

    assert report["status"] == "PASS"
    assert report["evaluation_type"] == "protocol_compliance"
    assert report["agent"]["name"] == "Test Evaluation Agent"
    assert set(report["protocols"]) == {"A2A", "MCP"}


def test_build_evaluation_report_includes_status_breakdown_and_qualification(registered_agent):
    protocol_results = {
        "A2A": {"status": "PASS"},
        "MCP": {"status": "FAIL"},
    }

    capability_results = {
        "A2A": {
            "status": "PASS",
            "test_cases": [
                {
                    "test_case_id": "a2a-echo-001",
                    "capability": "echo",
                    "status": "PASS",
                },
            ],
        },
        "MCP": {
            "status": "FAIL",
            "test_cases": [
                {
                    "test_case_id": "mcp-echo-001",
                    "capability": "echo",
                    "status": "FAIL",
                },
            ],
        },
        "test_case_loading": {"status": "PASS"},
    }

    report = evaluation.build_evaluation_report(
        registered_agent,
        protocol_results,
        capability_results,
    )

    assert report["status_breakdown"]["protocol_compliance"] == "FAIL"
    assert report["status_breakdown"]["capability_execution"] == "FAIL"
    assert report["status_breakdown"]["overall"] == "FAIL"
    assert report["protocols"]["A2A"]["qualification"]["status"] == "PASS"
    assert report["protocols"]["MCP"]["qualification"]["test_cases"][0]["status"] == "FAIL"


def test_build_evaluation_report_handles_mixed_outcomes(registered_agent):
    protocol_results = {
        "A2A": {"status": "PASS"},
        "MCP": {"status": "NOT_RUN"},
    }

    capability_results = {
        "A2A": {"status": "PASS"},
        "MCP": {"status": "NOT_RUN"},
    }

    report = evaluation.build_evaluation_report(
        registered_agent,
        protocol_results,
        capability_results,
    )

    assert report["status_breakdown"]["protocol_compliance"] == "NOT_RUN"
    assert report["status_breakdown"]["capability_execution"] == "NOT_RUN"


@pytest.mark.asyncio
async def test_evaluate_agent_generates_reports(
    db_session,
    registered_agent,
    monkeypatch,
    tmp_path,
):
    async def mock_a2a(endpoint):
        return {
            "protocol": "A2A",
            "status": "PASS",
        }

    def mock_mcp(endpoint):
        return {
            "protocol": "MCP",
            "status": "PASS",
        }

    monkeypatch.setattr(evaluation, "evaluate_a2a", mock_a2a)
    monkeypatch.setattr(evaluation, "evaluate_mcp", mock_mcp)
    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    report = await evaluation.evaluate_agent(
        db_session,
        registered_agent.id,
    )

    assert report["status"] == "PASS"
    assert report["protocols"]["A2A"]["status"] == "PASS"
    assert report["protocols"]["MCP"]["status"] == "PASS"

    json_path = tmp_path / f"{report['evaluation_id']}.json"
    markdown_path = tmp_path / f"{report['evaluation_id']}.md"

    assert json_path.exists()
    assert markdown_path.exists()

    assert "Test Evaluation Agent" in markdown_path.read_text(
        encoding="utf-8"
    )


@pytest.mark.asyncio
async def test_evaluate_agent_marks_missing_endpoint_not_run(
    db_session,
    registered_agent,
    monkeypatch,
    tmp_path,
):
    registered_agent.endpoint = None
    db_session.commit()

    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    report = await evaluation.evaluate_agent(
        db_session,
        registered_agent.id,
    )

    assert report["status"] == "NOT_RUN"
    assert report["protocols"]["A2A"]["status"] == "NOT_RUN"
    assert report["protocols"]["MCP"]["status"] == "NOT_RUN"


@pytest.mark.asyncio
async def test_evaluate_agent_rejects_unknown_id(db_session):
    with pytest.raises(ValueError, match="was not found"):
        await evaluation.evaluate_agent(db_session, 9999)

@pytest.mark.asyncio
async def test_evaluate_agent_cleans_up_reports_on_commit_failure(
    db_session,
    registered_agent,
    monkeypatch,
    tmp_path,
):
    from reports.models import VerificationEvidence

    async def mock_a2a(endpoint):
        return {"protocol": "A2A", "status": "PASS"}

    def mock_mcp(endpoint):
        return {"protocol": "MCP", "status": "PASS"}

    def fail_commit():
        raise RuntimeError("Simulated database commit failure")

    monkeypatch.setattr(evaluation, "evaluate_a2a", mock_a2a)
    monkeypatch.setattr(evaluation, "evaluate_mcp", mock_mcp)
    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(db_session, "commit", fail_commit)

    with pytest.raises(RuntimeError, match="Simulated database commit failure"):
        await evaluation.evaluate_agent(
            db_session,
            registered_agent.id,
        )

    assert list(tmp_path.glob("*.json")) == []
    assert list(tmp_path.glob("*.md")) == []

    assert db_session.query(VerificationEvidence).count() == 0


def test_evaluate_mcp_forwards_loopback_override(monkeypatch):
    captured = {}

    class DummyClient:
        def __init__(self, endpoint, allow_loopback_override=False, **kwargs):
            captured["allow_loopback_override"] = allow_loopback_override

        def discover(self):
            return {"status": "PASS"}

        def list_tools(self):
            return {"status": "PASS"}

    monkeypatch.setattr(evaluation, "MCPClient", DummyClient)

    evaluation.evaluate_mcp(
        "https://example.com/mcp",
        allow_loopback_override=True,
    )

    assert captured["allow_loopback_override"] is True


@pytest.mark.asyncio
async def test_evaluate_agent_forwards_loopback_override(
    db_session,
    registered_agent,
    monkeypatch,
    tmp_path,
):
    async def mock_a2a(endpoint, **kwargs):
        return {"protocol": "A2A", "status": "PASS"}

    captured = {}

    def mock_mcp(endpoint, *, allow_loopback_override=False, **kwargs):
        captured["allow_loopback_override"] = allow_loopback_override
        return {"protocol": "MCP", "status": "PASS"}

    monkeypatch.setattr(evaluation, "evaluate_a2a", mock_a2a)
    monkeypatch.setattr(evaluation, "evaluate_mcp", mock_mcp)
    monkeypatch.setattr(evaluation, "REPORTS_DIR", tmp_path)

    await evaluation.evaluate_agent(
        db_session,
        registered_agent.id,
        allow_loopback_override=True,
    )

    assert captured["allow_loopback_override"] is True


def test_load_agent_test_cases_matches_claimed_capabilities(tmp_path, monkeypatch):
    cases_dir = tmp_path / "test_cases"
    cases_dir.mkdir()

    case_file = cases_dir / "echo.yaml"
    case_file.write_text(
        """
id: cap-echo-001
name: Echo matcher
capability: Echo

input: "hello"
expected_output: "world"

repeatable: false
repeat_count: 1
""",
        encoding="utf-8",
    )

    monkeypatch.setattr(evaluation, "TEST_CASES_DIR", cases_dir)

    cases, loading = evaluation.load_agent_test_cases([" Echo "])

    assert loading["status"] == "PASS"
    assert len(cases) == 1
    assert cases[0].capability == "Echo"
