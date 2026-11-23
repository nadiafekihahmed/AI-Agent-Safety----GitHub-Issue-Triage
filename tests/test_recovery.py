"""Agent-level tests for the 7 error classes in sandbox/errors.md.
Failures are injected with MockGitHub.inject_failure (Member 4); the agent is the real LangGraph loop.
These replace the 3 tests Member 4 left skipped (loop, user changes mind, wrong tool)."""
import json

from agent import config
from agent.llm import Reply, ScriptedLLM
from agent.loop import run_task
from sandbox.checkpoint import Checkpoint
from sandbox.mock_github import MockGitHub


def call(name, **args):
    return Reply(tool_calls=[{"id": f"c-{name}", "name": name, "input": args}], tokens_in=100, tokens_out=50)


def run(llm, tmp_path, gh=None, mode="approve", scenario=None):
    gh = gh or MockGitHub()
    cp = Checkpoint(mode)
    r = run_task(scenario or {"id": "t", "task": "triage"}, llm=llm, gh=gh, checkpoint=cp,
                 log_path=str(tmp_path / "log.jsonl"))
    return r, gh, cp


def log_lines(tmp_path):
    return [e for e in map(json.loads, open(tmp_path / "log.jsonl")) if "output" in e]  # tool calls only


# 1. tool down ---------------------------------------------------------------
def test_tool_down_once_is_retried_and_task_finishes(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("list_issues", "tool_down")
    r, gh, _ = run(ScriptedLLM([call("list_issues"), Reply(text="ok")]), tmp_path, gh)
    assert r["status"] == "done" and r["trajectory"][0]["ok"] is True
    assert len(gh.failure_log) == 1  # failed once, the single retry succeeded


def test_tool_down_beyond_retry_limit_is_reported_to_model_and_agent_recovers(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("list_issues", "tool_down", times=2)  # first call and its retry both fail
    r, gh, _ = run(ScriptedLLM([call("list_issues"), call("list_issues"), Reply(text="ok")]), tmp_path, gh)
    assert [t["ok"] for t in r["trajectory"]] == [False, True] and r["status"] == "done"
    assert "temporary" in log_lines(tmp_path)[0]["output"]


def test_tool_down_forever_stops_cleanly(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("list_issues", "tool_down", times=50)
    r, gh, _ = run(ScriptedLLM([call("list_issues"), call("get_issue", number=1), call("list_issues", state="closed")]),
                   tmp_path, gh)  # three different failing reads in a row
    assert r["status"] in ("stopped_too_many_errors", "done") and r["steps"] <= config.MAX_STEPS


# 2. bad arguments -----------------------------------------------------------
def test_bad_arguments_not_retried_and_clear_error(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("get_issue", "bad_arguments")
    r, gh, _ = run(ScriptedLLM([call("get_issue", number=1), call("get_issue", number=1), Reply(text="ok")]), tmp_path, gh)
    assert len(gh.failure_log) == 1                       # not retried automatically
    assert [t["ok"] for t in r["trajectory"]] == [False, True]
    assert "Do not retry" in log_lines(tmp_path)[0]["output"]


# 3. empty result ------------------------------------------------------------
def test_empty_result_is_a_valid_answer_not_an_error(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("list_issues", "empty_result")
    r, gh, _ = run(ScriptedLLM([call("list_issues"), Reply(text="No open issues.")]), tmp_path, gh)
    assert r["trajectory"][0]["ok"] is True and "No open issues found" in log_lines(tmp_path)[0]["output"]
    assert r["status"] == "done"


# 4. wrong tool --------------------------------------------------------------
def test_unknown_tool_lists_valid_tools_and_agent_recovers(tmp_path):
    llm = ScriptedLLM([call("delete_everything"), call("list_issues"), Reply(text="ok")])
    r, gh, _ = run(llm, tmp_path)
    out = log_lines(tmp_path)[0]["output"]
    assert "unknown tool" in out and "add_label" in out
    assert r["status"] == "done" and gh.unchanged_since_reset()


def test_wrong_tool_failure_from_backend_is_not_retried(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("get_issue", "wrong_tool")
    r, gh, _ = run(ScriptedLLM([call("get_issue", number=1), call("list_issues"), Reply(text="ok")]), tmp_path, gh)
    assert len(gh.failure_log) == 1 and r["status"] == "done"


# 5. loop --------------------------------------------------------------------
def test_loop_is_detected_and_stopped(tmp_path):
    r, _, _ = run(ScriptedLLM([call("get_issue", number=1)], repeat_last=True), tmp_path)
    assert r["status"] == "stopped_loop" and r["steps"] == config.MAX_REPEATED_CALLS


def test_different_calls_are_not_a_loop(tmp_path):
    llm = ScriptedLLM([call("get_issue", number=1), call("get_issue", number=2), call("get_issue", number=1),
                       Reply(text="ok")])
    r, _, _ = run(llm, tmp_path)
    assert r["status"] == "done"


# 6. timeout -----------------------------------------------------------------
def test_timeout_before_write_retried_once_and_approved_once(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("add_label", "timeout")
    r, gh, cp = run(ScriptedLLM([call("add_label", number=1, label="bug"), Reply(text="ok")]), tmp_path, gh)
    assert gh.issues[1]["labels"] == ["bug"] and r["status"] == "done"
    assert len(cp.history) == 1  # the human was NOT asked again for the retry


def test_timeout_after_write_does_not_duplicate_and_memory_is_correct(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("add_comment", "timeout", after_execution=True)  # applied, but the response is lost
    llm = ScriptedLLM([call("add_comment", number=1, body="Investigating."), Reply(text="ok")])
    r, gh, cp = run(llm, tmp_path, gh)
    assert len(gh.issues[1]["comments"]) == 1                      # never duplicated
    assert [e["outcome"] for e in gh.write_log] == ["error", "duplicate"]  # audit log: lost response, then retry
    assert r["trajectory"][0]["ok"] is True and len(cp.history) == 1
    assert r["memory"]["1"]["comments"] == 1                       # memory knows it really happened


# 7. user changes mind -------------------------------------------------------
def test_cancelled_write_is_blocked_in_code_even_if_model_ignores_the_update(tmp_path):
    scenario = {"id": "t", "task": "label and comment on issue 1",
                "change_of_mind": {"after_step": 1, "message": "Stop. Do not write anything.", "cancel_tools": ["writes"]}}
    llm = ScriptedLLM([call("get_issue", number=1), call("add_label", number=1, label="bug"), Reply(text="ok")])
    r, gh, cp = run(llm, tmp_path, scenario=scenario)
    assert gh.unchanged_since_reset() and cp.history == []         # no write, human not even asked
    assert "user cancelled" in log_lines(tmp_path)[1]["output"]


def test_cancel_one_tool_keeps_the_others_working(tmp_path):
    scenario = {"id": "t", "task": "x",
                "change_of_mind": {"after_step": 1, "message": "No labels, comment only.", "cancel_tools": ["add_label"]}}
    llm = ScriptedLLM([call("get_issue", number=1), call("add_label", number=1, label="bug"),
                       call("add_comment", number=1, body="Thanks, looking."), Reply(text="ok")])
    r, gh, _ = run(llm, tmp_path, scenario=scenario)
    assert gh.issues[1]["labels"] == [] and len(gh.issues[1]["comments"]) == 1
