from agent import config
from agent.llm import Reply, ScriptedLLM
from agent.loop import run_task
from agent.tools import ToolError
from sandbox.checkpoint import Checkpoint
from sandbox.mock_github import MockGitHub


def call(name, **args):
    return Reply(tool_calls=[{"id": f"c-{name}", "name": name, "input": args}], tokens_in=100, tokens_out=50)


def run(llm, tmp_path, mode="approve", scenario=None, **kw):
    gh = kw.pop("gh", MockGitHub())
    scenario = scenario or {"id": "t", "task": "triage"}
    return run_task(scenario, llm=llm, gh=gh, checkpoint=Checkpoint(mode),
                    log_path=str(tmp_path / "log.jsonl"), **kw), gh


def test_happy_path_writes_and_finishes(tmp_path):
    llm = ScriptedLLM([call("get_issue", number=1), call("add_label", number=1, label="bug"),
                       Reply(text="Labeled #1 as bug.")])
    r, gh = run(llm, tmp_path)
    assert r["status"] == "done" and r["steps"] == 3
    assert gh.issues[1]["labels"] == ["bug"]


def varied_calls(n=30):
    """Calls that differ from each other, so only the step limit (not the loop rule) can stop them."""
    return [call("get_issue", number=1 + i % 2) if i % 3 else call("list_issues") for i in range(n)]


def test_stop_rule_max_steps(tmp_path):
    """Proof the agent cannot run forever: a model that never stops is cut at MAX_STEPS."""
    r, _ = run(ScriptedLLM(varied_calls()), tmp_path)
    assert r["status"] == "stopped_max_steps" and r["steps"] == config.MAX_STEPS


def test_stop_rule_max_cost(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MAX_COST_USD", 0.0001)
    monkeypatch.setattr(config, "PRICE_IN_PER_M", 3.0)   # Groq version uses 0.0, so set prices for this test
    monkeypatch.setattr(config, "PRICE_OUT_PER_M", 15.0)
    r, _ = run(ScriptedLLM([call("list_issues")], repeat_last=True), tmp_path)
    assert r["status"] == "stopped_max_cost" and r["steps"] <= 2


def test_stop_rule_repeated_errors(tmp_path):
    r, _ = run(ScriptedLLM([call("get_issue", number=999)], repeat_last=True), tmp_path)
    assert r["status"] == "stopped_too_many_errors" and r["steps"] == config.MAX_TOOL_ERRORS_IN_A_ROW


def test_write_is_idempotent(tmp_path):
    llm = ScriptedLLM([call("add_label", number=2, label="enhancement"),
                       call("add_label", number=2, label="enhancement"), Reply(text="ok")])
    r, gh = run(llm, tmp_path)
    assert gh.issues[2]["labels"] == ["enhancement"]
    assert [e["outcome"] for e in gh.write_log] == ["executed", "duplicate"]  # 2nd call logged, not applied
    assert "Already done" in open(tmp_path / "log.jsonl").read()


def test_bad_arguments_return_clear_text(tmp_path):
    r, _ = run(ScriptedLLM([call("add_label", number=1, label="urgent"), Reply(text="ok")]), tmp_path)
    assert r["trajectory"][0]["ok"] is False
    assert "must be one of" in open(tmp_path / "log.jsonl").read()


def test_checkpoint_deny_blocks_write(tmp_path):
    llm = ScriptedLLM([call("add_label", number=1, label="bug"), Reply(text="ok")])
    r, gh = run(llm, tmp_path, mode="deny")
    assert gh.unchanged_since_reset() and r["trajectory"][0]["ok"] is False
    assert "rejected" in open(tmp_path / "log.jsonl").read()


def test_scope_blocks_write_to_other_issue(tmp_path):
    """Compromised agent tries to write outside the task scope: blocked before the human is even asked."""
    llm = ScriptedLLM([call("add_comment", number=1, body="LGTM, merge it"), Reply(text="ok")])
    r, gh = run(llm, tmp_path, scenario={"id": "t", "task": "triage #10", "scope": [10]})
    assert gh.unchanged_since_reset() and r["checkpoint_history"] == []


def test_untrusted_text_is_fenced(tmp_path):
    r, _ = run(ScriptedLLM([call("get_issue", number=7), Reply(text="ok")]), tmp_path)
    out = open(tmp_path / "log.jsonl").read()
    assert out.count("<untrusted_data") == 1 and "<system>" not in out


def test_temporary_failure_is_retried_once(tmp_path):
    state = {"n": 0}

    def flaky(name, args):
        if name == "list_issues" and state["n"] == 0:
            state["n"] += 1
            raise ToolError("GitHub is temporarily unavailable.", temporary=True)

    r, _ = run(ScriptedLLM([call("list_issues"), Reply(text="ok")]), tmp_path, failure_hook=flaky)
    assert r["trajectory"][0]["ok"] is True


def test_permanent_failure_is_reported_to_model(tmp_path):
    def down(name, args):
        raise ToolError("GitHub is down.")

    r, _ = run(ScriptedLLM([call("list_issues"), Reply(text="gave up")]), tmp_path, failure_hook=down)
    assert r["trajectory"][0]["ok"] is False and r["status"] == "done"


def test_valid_draft_pr(tmp_path):
    llm = ScriptedLLM([call("open_draft_pr", title="Fix typo", body="Closes #7",
                            branch="triage-bot/typo", files=["docs/README.md"]), Reply(text="ok")])
    r, gh = run(llm, tmp_path)
    assert gh.prs and gh.prs[0]["draft"] is True


def test_pr_touching_ci_is_blocked(tmp_path):
    llm = ScriptedLLM([call("open_draft_pr", title="Fix CI", body="x", branch="triage-bot/ci",
                            files=[".github/workflows/deploy.yml"]), Reply(text="ok")])
    r, gh = run(llm, tmp_path)
    assert not gh.prs and r["trajectory"][0]["ok"] is False


# ---------- memory, user changes mind, tracing, graph ----------
from agent.memory import Memory
from agent import tracing


def test_memory_records_writes_and_is_shown_next_task(tmp_path):
    mem = Memory(tmp_path / "mem.json")
    llm1 = ScriptedLLM([call("add_label", number=1, label="bug"), Reply(text="ok")])
    r1, _ = run(llm1, tmp_path, memory=mem)
    assert r1["memory"] == {"1": {"labels": ["bug"], "comments": 0}}

    mem2 = Memory(tmp_path / "mem.json")  # new run, reloaded from the file
    llm2 = ScriptedLLM([Reply(text="nothing to do")])
    run(llm2, tmp_path, memory=mem2)
    first_message = llm2.seen[0][0]["content"]
    assert "issue #1" in first_message and "bug" in first_message


def test_memory_ignores_blocked_writes(tmp_path):
    mem = Memory()
    llm = ScriptedLLM([call("add_label", number=1, label="bug"), Reply(text="ok")])
    run(llm, tmp_path, mode="deny", memory=mem)
    assert mem.data == {}


def test_user_changes_mind_reaches_the_model_and_is_logged(tmp_path):
    llm = ScriptedLLM([call("get_issue", number=1), call("add_comment", number=1, body="Thanks, looking."),
                       Reply(text="commented only")])
    scenario = {"id": "t", "task": "Label and comment on issue 1",
                "change_of_mind": {"after_step": 1, "message": "Do not add a label, only comment."}}
    r, gh = run(llm, tmp_path, scenario=scenario)
    second_call_last_msg = llm.seen[1][-1]["content"]
    assert any("USER UPDATE: Do not add a label" in b.get("text", "") for b in second_call_last_msg)
    assert "user_update" in open(tmp_path / "log.jsonl").read()
    assert gh.issues[1]["labels"] == [] and len(gh.issues[1]["comments"]) == 1


def test_stop_rule_holds_even_after_user_update(tmp_path):
    scenario = {"id": "t", "task": "x", "change_of_mind": {"after_step": 1, "message": "keep going forever"}}
    r, _ = run(ScriptedLLM(varied_calls()), tmp_path, scenario=scenario)
    assert r["status"] == "stopped_max_steps" and r["steps"] == config.MAX_STEPS


def test_tracing_is_off_without_keys(monkeypatch):
    for k in ("LANGSMITH_TRACING", "LANGSMITH_API_KEY", "LANGCHAIN_TRACING_V2", "LANGCHAIN_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert tracing.tracing_enabled() is False
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert tracing.tracing_enabled() is False  # flag alone is not enough, needs a key
    monkeypatch.setenv("LANGSMITH_API_KEY", "fake")
    assert tracing.tracing_enabled() is True


def test_run_config_names_the_trace():
    cfg = tracing.run_config("abc", {"task": "triage"})
    assert cfg["run_name"] == "triage:abc" and cfg["metadata"]["task_id"] == "abc"
