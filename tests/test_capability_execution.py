import json
import pytest

from schemas.test_case import TestCase as EvaluationTestCase
from evaluators import capability_execution as execution


def make_case():
    return EvaluationTestCase(
        id="a2a-001",
        name="Extract answer",
        capability="structured_data_extraction",
        input={"question": "What is the answer?"},
        expected_output={"answer": 42},
    )


def test_serialize_message_input_plain_string():
    assert execution._serialize_message_input("racecar") == "racecar"


def test_serialize_message_input_structured():
    payload = {"question": "What is the result?"}
    expected = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )
    assert execution._serialize_message_input(payload) == expected


@pytest.mark.asyncio
async def test_a2a_polls_until_task_completes(monkeypatch):
    async def fake_send_message(*args, **kwargs):
        return {
            "status": "PASS",
            "response": {
                "result": {
                    "task": {
                        "id": "task-1",
                        "status": {"state": "TASK_STATE_SUBMITTED"},
                    }
                }
            },
        }

    async def fake_get_task(*args, **kwargs):
        return {
            "status": "PASS",
            "task_state": "TASK_STATE_COMPLETED",
            "task": {
                "id": "task-1",
                "status": {"state": "TASK_STATE_COMPLETED"},
                "artifacts": [
                    {"parts": [{"data": {"answer": 42}}]}
                ],
            },
        }

    async def fake_sleep(*args):
        pass

    monkeypatch.setattr(execution, "send_message", fake_send_message)
    monkeypatch.setattr(execution, "get_task", fake_get_task)
    monkeypatch.setattr(execution.asyncio, "sleep", fake_sleep)

    result = await execution.execute_a2a_test_cases(
        None, "https://example.com", [make_case()]
    )

    assert result["status"] == "PASS"
    assert result["passed"] == 1
    assert result["test_cases"][0]["accuracy"] == 100
    assert result["test_cases"][0]["latency_ms"] >= 0
    assert result["performance"]["successful_calls"] == 1
    assert result["test_cases"][0]["latency_ms"] >= 0
    assert result["performance"]["successful_calls"] == 1
    assert result["performance"]["wrong_answer_rate"] == 0.0


@pytest.mark.asyncio
async def test_a2a_polling_timeout_returns_not_run(monkeypatch):
    async def fake_send_message(*args, **kwargs):
        return {
            "status": "PASS",
            "response": {
                "result": {
                    "task": {
                        "id": "task-1",
                        "status": {"state": "TASK_STATE_WORKING"},
                    }
                }
            },
        }

    async def fake_get_task(*args, **kwargs):
        return {
            "status": "PASS",
            "task_state": "TASK_STATE_WORKING",
            "task": {
                "id": "task-1",
                "status": {"state": "TASK_STATE_WORKING"},
            },
        }

    async def fake_sleep(*args):
        pass

    monkeypatch.setattr(execution, "send_message", fake_send_message)
    monkeypatch.setattr(execution, "get_task", fake_get_task)
    monkeypatch.setattr(execution.asyncio, "sleep", fake_sleep)

    result = await execution.execute_a2a_test_cases(
        None, "https://example.com", [make_case()]
    )

    assert result["status"] == "NOT_RUN"
    assert result["not_run"] == 1
    assert "timed out" in result["test_cases"][0]["reason"]


@pytest.mark.asyncio
async def test_a2a_input_required_returns_not_run(monkeypatch):
    async def fake_send_message(*args, **kwargs):
        return {
            "status": "PASS",
            "response": {
                "result": {
                    "task": {
                        "id": "task-1",
                        "status": {"state": "TASK_STATE_INPUT_REQUIRED"},
                    }
                }
            },
        }

    monkeypatch.setattr(execution, "send_message", fake_send_message)

    result = await execution.execute_a2a_test_cases(
        None, "https://example.com", [make_case()]
    )

    assert result["status"] == "NOT_RUN"
    assert "additional interaction" in result["test_cases"][0]["reason"]


def make_mcp_case():
    return EvaluationTestCase(
        id="mcp-001",
        name="Extract answer",
        capability="structured_data_extraction",
        input={"question": "What is the answer?"},
        expected_output={"answer": 42},
        tool_name="answer",
    )


class FakeMCPClient:
    def __init__(self, initial_task, polled_tasks):
        self.initial_task = initial_task
        self.polled_tasks = list(polled_tasks)
        self.poll_count = 0

    def call_tool(self, *args, **kwargs):
        task = self.initial_task
        return {
            "status": "PASS",
            "evidence": {
                "response": {
                    "result": {
                        "resultType": "task",
                        "task": task,
                    }
                },
                "task": task,
            },
        }

    def get_task(self, task_id):
        self.poll_count += 1
        task = (
            self.polled_tasks.pop(0)
            if self.polled_tasks
            else {
                "taskId": task_id,
                "status": "working",
                "pollIntervalMs": 100,
            }
        )
        return {
            "status": "PASS",
            "evidence": {"task": task},
        }


def test_mcp_task_completes_successfully(monkeypatch):
    monkeypatch.setattr(execution.time, "sleep", lambda *_: None)

    client = FakeMCPClient(
        {
            "taskId": "task-1",
            "status": "working",
            "pollIntervalMs": 100,
        },
        [
            {
                "taskId": "task-1",
                "status": "completed",
                "result": {
                    "structuredContent": {"answer": 42},
                },
            }
        ],
    )

    result = execution.execute_mcp_test_cases(
        client, [make_mcp_case()]
    )

    assert result["status"] == "PASS"
    assert result["passed"] == 1
    assert result["test_cases"][0]["accuracy"] == 100
    assert client.poll_count == 1


def test_mcp_task_failure_returns_not_run(monkeypatch):
    monkeypatch.setattr(execution.time, "sleep", lambda *_: None)

    client = FakeMCPClient(
        {
            "taskId": "task-2",
            "status": "working",
        },
        [
            {
                "taskId": "task-2",
                "status": "failed",
            }
        ],
    )

    result = execution.execute_mcp_test_cases(
        client, [make_mcp_case()]
    )

    assert result["status"] == "NOT_RUN"
    assert "unsuccessfully" in result["test_cases"][0]["reason"]


def test_mcp_task_timeout_returns_not_run(monkeypatch):
    monkeypatch.setattr(execution.time, "sleep", lambda *_: None)

    client = FakeMCPClient(
        {
            "taskId": "task-3",
            "status": "working",
            "pollIntervalMs": 100,
        },
        [],
    )

    result = execution.execute_mcp_test_cases(
        client, [make_mcp_case()]
    )

    assert result["status"] == "NOT_RUN"
    assert "timed out" in result["test_cases"][0]["reason"]
    assert client.poll_count == execution.MAX_MCP_TASK_POLLS - 1


def test_mcp_task_input_required_returns_not_run(monkeypatch):
    monkeypatch.setattr(execution.time, "sleep", lambda *_: None)

    client = FakeMCPClient(
        {
            "taskId": "task-4",
            "status": "working",
        },
        [
            {
                "taskId": "task-4",
                "status": "input_required",
            }
        ],
    )

    result = execution.execute_mcp_test_cases(
        client, [make_mcp_case()]
    )

    assert result["status"] == "NOT_RUN"
    assert "additional input" in result["test_cases"][0]["reason"]



def make_repeatable_case(base_case, repeat_count=3):
    data = base_case.model_dump()
    data["repeatable"] = True
    data["repeat_count"] = repeat_count
    return EvaluationTestCase(**data)


@pytest.mark.asyncio
async def test_a2a_repeatable_case_runs_requested_number_of_times(monkeypatch):
    outputs = iter([
        {"answer": 42},
        {"answer": 42},
        {"answer": 42},
    ])
    calls = []

    async def fake_execute(*args, **kwargs):
        calls.append(1)
        actual = next(outputs)
        return {
            "status": "PASS",
            "actual_output": actual,
            "accuracy": 100,
        }

    monkeypatch.setattr(execution, "_execute_a2a_case", fake_execute)

    case = make_repeatable_case(make_case(), 3)
    result, _ = await execution._execute_repeated_a2a_case(
        None, "https://example.com", case
    )

    assert len(calls) == 3
    assert result["status"] == "PASS"
    assert len(result["repeat_runs"]) == 3
    assert result["reliability"]["evidence"][0]["consistent"] is True
    assert result["reliability"]["random_failures"] == []


@pytest.mark.asyncio
async def test_a2a_repeatable_case_detects_inconsistent_outputs(monkeypatch):
    outputs = iter([
        {"answer": 42},
        {"answer": 43},
        {"answer": 42},
    ])

    async def fake_execute(*args, **kwargs):
        return {
            "status": "PASS",
            "actual_output": next(outputs),
            "accuracy": 100,
        }

    monkeypatch.setattr(execution, "_execute_a2a_case", fake_execute)

    case = make_repeatable_case(make_case(), 3)
    result, _ = await execution._execute_repeated_a2a_case(
        None, "https://example.com", case
    )

    assert result["reliability"]["evidence"][0]["consistent"] is False
    assert result["reliability"]["random_failures"] == ["a2a-001"]


@pytest.mark.asyncio
async def test_a2a_repeatable_performance_balances_all_executions(monkeypatch):
    executions = iter([
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
    ])

    async def fake_execute(*args, **kwargs):
        return next(executions)

    monkeypatch.setattr(execution, "_execute_a2a_case", fake_execute)

    case = make_repeatable_case(make_case(), 3)
    result = await execution.execute_a2a_test_cases(
        None,
        "https://example.com",
        [case],
    )

    assert result["performance"]["total_calls"] == 3
    assert result["performance"]["successful_calls"] == 3
    assert result["performance"]["wrong_answer_rate"] == 0.0


@pytest.mark.asyncio
async def test_a2a_repeatable_performance_handles_intermediate_failure(monkeypatch):
    executions = iter([
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
        {"status": "FAIL", "actual_output": {"answer": 40}, "accuracy": 0},
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
    ])

    async def fake_execute(*args, **kwargs):
        return next(executions)

    monkeypatch.setattr(execution, "_execute_a2a_case", fake_execute)

    case = make_repeatable_case(make_case(), 3)
    result = await execution.execute_a2a_test_cases(
        None,
        "https://example.com",
        [case],
    )

    assert result["performance"]["total_calls"] == 3
    assert result["performance"]["successful_calls"] == 3
    assert result["performance"]["wrong_answer_rate"] == round(1 / 3 * 100, 2)


@pytest.mark.asyncio
async def test_a2a_non_repeatable_case_executes_once(monkeypatch):
    calls = []

    async def fake_execute(*args, **kwargs):
        calls.append(1)
        return {
            "status": "PASS",
            "actual_output": {"answer": 42},
            "accuracy": 100,
        }

    monkeypatch.setattr(execution, "_execute_a2a_case", fake_execute)

    result, _ = await execution._execute_repeated_a2a_case(
        None, "https://example.com", make_case()
    )

    assert len(calls) == 1
    assert "reliability" not in result
    assert "repeat_runs" not in result


def test_mcp_repeatable_case_runs_requested_number_of_times(monkeypatch):
    outputs = iter([
        {"answer": 42},
        {"answer": 42},
        {"answer": 42},
    ])
    calls = []

    def fake_execute(*args):
        calls.append(1)
        return {
            "status": "PASS",
            "actual_output": next(outputs),
            "accuracy": 100,
        }

    monkeypatch.setattr(execution, "_execute_mcp_case", fake_execute)

    case = make_repeatable_case(make_mcp_case(), 3)
    result, _ = execution._execute_repeated_mcp_case(None, case, {})

    assert len(calls) == 3
    assert result["status"] == "PASS"
    assert len(result["repeat_runs"]) == 3
    assert result["reliability"]["evidence"][0]["consistent"] is True
    assert result["reliability"]["random_failures"] == []


def test_mcp_repeatable_case_detects_inconsistent_outputs(monkeypatch):
    outputs = iter([
        {"answer": 42},
        {"answer": 43},
        {"answer": 42},
    ])

    def fake_execute(*args):
        return {
            "status": "PASS",
            "actual_output": next(outputs),
            "accuracy": 100,
        }

    monkeypatch.setattr(execution, "_execute_mcp_case", fake_execute)

    case = make_repeatable_case(make_mcp_case(), 3)
    result, _ = execution._execute_repeated_mcp_case(None, case, {})

    assert result["reliability"]["evidence"][0]["consistent"] is False
    assert result["reliability"]["random_failures"] == ["mcp-001"]


def test_mcp_repeatable_performance_counts_each_execution(monkeypatch):
    executions = iter([
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
    ])

    def fake_execute(*args):
        return next(executions)

    monkeypatch.setattr(execution, "_execute_mcp_case", fake_execute)

    case = make_repeatable_case(make_mcp_case(), 3)
    result = execution.execute_mcp_test_cases(None, [case])

    assert result["performance"]["total_calls"] == 3
    assert result["performance"]["successful_calls"] == 3
    assert result["performance"]["wrong_answer_rate"] == 0.0


def test_mcp_repeatable_performance_handles_intermediate_failure(monkeypatch):
    executions = iter([
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
        {"status": "FAIL", "actual_output": {"answer": 40}, "accuracy": 0},
        {"status": "PASS", "actual_output": {"answer": 42}, "accuracy": 100},
    ])

    def fake_execute(*args):
        return next(executions)

    monkeypatch.setattr(execution, "_execute_mcp_case", fake_execute)

    case = make_repeatable_case(make_mcp_case(), 3)
    result = execution.execute_mcp_test_cases(None, [case])

    assert result["performance"]["total_calls"] == 3
    assert result["performance"]["successful_calls"] == 3
    assert result["performance"]["wrong_answer_rate"] == round(1 / 3 * 100, 2)


def test_mcp_non_repeatable_case_executes_once(monkeypatch):
    calls = []

    def fake_execute(*args):
        calls.append(1)
        return {
            "status": "PASS",
            "actual_output": {"answer": 42},
            "accuracy": 100,
        }

    monkeypatch.setattr(execution, "_execute_mcp_case", fake_execute)

    result, _ = execution._execute_repeated_mcp_case(
        None, make_mcp_case(), {}
    )

    assert len(calls) == 1
    assert "reliability" not in result
    assert "repeat_runs" not in result


def test_repeatability_schema_rejects_invalid_combinations():
    with pytest.raises(ValueError):
        EvaluationTestCase(
            id="invalid-1",
            name="Invalid repeat",
            capability="structured_data_extraction",
            input={},
            expected_output={},
            repeatable=True,
            repeat_count=1,
        )

    with pytest.raises(ValueError):
        EvaluationTestCase(
            id="invalid-2",
            name="Invalid repeat",
            capability="structured_data_extraction",
            input={},
            expected_output={},
            repeatable=False,
            repeat_count=3,
        )


def test_not_run_cases_are_excluded_from_performance_metrics():
    from evaluators.capability_execution import _summarize

    result = _summarize([
        {"status": "PASS", "latency_ms": 100},
        {"status": "NOT_RUN", "reason": "Agent did not complete the task."},
    ])

    assert result["total"] == 2
    assert result["executed"] == 1
    assert result["not_run"] == 1
    assert result["performance"]["total_calls"] == 1
    assert result["performance"]["failed_calls"] == 0
    assert result["performance"]["call_failure_rate"] == 0.0
