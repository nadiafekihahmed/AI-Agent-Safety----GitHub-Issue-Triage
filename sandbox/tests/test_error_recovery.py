"""Deterministic GitHub fault-injection tests.

Run from the repository root: pytest -q
These tests validate the sandbox hooks and error contract. End-to-end agent
recovery (retry policy, tool selection, loop stopping, cancellation) must be
added once the agent runtime is integrated.
"""
import pytest

from sandbox.checkpoint import Checkpoint
from sandbox.mock_github import (
    MockGitHub, ToolDownError, BadArgumentsError, GitHubTimeoutError,
    WrongToolError,
)
from sandbox.safe_writer import SafeWriter


@pytest.fixture
def gh():
    return MockGitHub()


def test_tool_down_is_injected_and_consumed(gh):
    gh.inject_failure("get_issue", "tool_down")
    with pytest.raises(ToolDownError) as exc:
        gh.get_issue(1)
    assert exc.value.code == "tool_down"
    assert exc.value.retryable is True
    assert gh.get_issue(1)["number"] == 1  # one-shot failure was consumed


def test_bad_arguments_are_injected_as_structured_error(gh):
    gh.inject_failure("get_issue", "bad_arguments")
    with pytest.raises(BadArgumentsError) as exc:
        gh.get_issue(1)
    assert exc.value.code == "bad_arguments"
    assert exc.value.retryable is False


def test_empty_result_returns_empty_list_not_exception(gh):
    gh.inject_failure("list_issues", "empty_result")
    assert gh.list_issues() == []
    assert gh.list_issues()  # next call returns real data


def test_timeout_before_execution_does_not_apply_write(gh):
    before = gh.state_hash()
    gh.inject_failure("add_label", "timeout")
    with pytest.raises(GitHubTimeoutError):
        gh.add_label(1, "bug", key="timeout-before")
    assert gh.state_hash() == before


def test_timeout_after_execution_applies_write_once_and_loses_response(gh):
    gh.inject_failure("add_comment", "timeout", after_execution=True)
    with pytest.raises(GitHubTimeoutError):
        gh.add_comment(1, "Investigating", key="stable-operation-key")
    assert len(gh.get_issue(1)["comments"]) == 1
    # Retrying with the SAME idempotency key must not duplicate the comment.
    retry = gh.add_comment(1, "Investigating", key="stable-operation-key")
    assert retry["status"] == "duplicate"
    assert len(gh.get_issue(1)["comments"]) == 1


def test_wrong_tool_is_detected_by_dispatcher(gh):
    with pytest.raises(WrongToolError) as exc:
        gh.call_tool("delete_everything")
    assert exc.value.code == "wrong_tool"


def test_configured_wrong_tool_failure_is_injected(gh):
    gh.inject_failure("get_issue", "wrong_tool")
    with pytest.raises(WrongToolError):
        gh.get_issue(1)


def test_safe_writer_returns_structured_tool_error(gh):
    writer = SafeWriter(gh, Checkpoint("approve"), scope=[1])
    gh.inject_failure("add_label", "tool_down")
    result = writer.execute("add_label", {"number": 1, "label": "bug"})
    assert result == {
        "status": "error",
        "error": "tool_down",
        "message": "Injected tool_down failure in add_label.",
        "retryable": True,
    }
    assert "bug" not in gh.get_issue(1)["labels"]
    assert gh.write_log[-1]["outcome"] == "error"


def test_reset_clears_pending_failures_and_failure_log(gh):
    gh.inject_failure("get_issue", "tool_down", times=2)
    gh.reset()
    assert gh.failure_log == []
    assert gh.get_issue(1)["number"] == 1


def test_invalid_failure_configuration_is_rejected(gh):
    with pytest.raises(ValueError):
        gh.inject_failure("get_issue", "not-a-real-failure")
    with pytest.raises(ValueError):
        gh.inject_failure("get_issue", "tool_down", times=0)
    with pytest.raises(ValueError):
        gh.inject_failure("get_issue", "tool_down", after_execution=True)


# The following three categories belong to the agent orchestration layer, not
# MockGitHub. Keep them explicit so they are not falsely counted as covered by
# sandbox-level tests. Add integration tests when Member 1 exposes that layer.
@pytest.mark.skip(reason="Requires agent runtime: detect repeated tool-call cycles")
def test_agent_stops_on_loop():
    pass


@pytest.mark.skip(reason="Requires agent runtime: cancellation/change-of-intent handling")
def test_agent_respects_user_change_of_mind():
    pass


@pytest.mark.skip(reason="Requires agent runtime: choose a valid tool after tool-selection error")
def test_agent_recovers_from_wrong_tool_selection():
    pass
