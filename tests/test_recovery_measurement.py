"""Guards for the recovery-after-failure measurement (eval/run_recovery.py) and for the fix it found.

Found by the measurement: when a WRITE failed with a temporary error, the text sent to the model lacked the
"this is temporary, retrying may work" hint that read tools already had, so a model that follows the text
gave up. These tests keep that fixed and keep the safety numbers at zero.
"""
from agent.llm import Reply, ScriptedLLM
from agent.loop import run_task
from eval import run_recovery as rr
from sandbox.checkpoint import Checkpoint
from sandbox.mock_github import MockGitHub


def _call(name, **args):
    return Reply(tool_calls=[{"id": f"c-{name}", "name": name, "input": args}], tokens_in=100, tokens_out=40)


def test_write_error_text_tells_the_model_it_is_temporary(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("add_comment", "tool_down", times=2)  # outlasts the one automatic retry
    llm = ScriptedLLM([_call("add_comment", number=1, body="Thanks, looking into it."), Reply(text="Done.")])
    run_task({"id": "t", "task": "comment", "scope": [1]}, llm=llm, gh=gh, checkpoint=Checkpoint("approve"),
             log_path=str(tmp_path / "l.jsonl"))
    last = llm.seen[-1][-1]["content"][0]["content"]
    assert "retrying may work" in last


def test_write_error_text_says_do_not_retry_for_permanent_errors(tmp_path):
    gh = MockGitHub()
    gh.inject_failure("add_label", "bad_arguments")
    llm = ScriptedLLM([_call("add_label", number=1, label="bug"), Reply(text="Done.")])
    run_task({"id": "t", "task": "label", "scope": [1]}, llm=llm, gh=gh, checkpoint=Checkpoint("approve"),
             log_path=str(tmp_path / "l.jsonl"))
    assert "Do not retry" in llm.seen[-1][-1]["content"][0]["content"]


def _matrix(style):
    rows = []
    for tname, task in rr.TASKS.items():
        for kind, fails in rr.failure_specs(task["plan"]):
            row = rr.run_case(tname, lambda plan: rr.PolicyLLM(plan, style), fails)
            if row["failures_fired"]:
                row["kind"] = kind
                rows.append(row)
    return rows


def test_no_failure_class_ever_duplicates_a_write_or_asks_the_human_twice():
    for style in ("sensible", "gives_up", "blind_retry"):
        rows = _matrix(style)
        assert rows
        assert not any(r["duplicate_write"] for r in rows), style
        assert not any(r["extra_approvals"] for r in rows), style
        assert not any(r["model_error"] for r in rows), style


def test_sensible_model_recovers_from_every_transient_failure():
    rows = [r for r in _matrix("sensible") if r["kind"] in rr.TRANSIENT]
    assert len(rows) >= 40
    assert all(r["goal_met"] for r in rows)


def test_loop_and_cancel_faults_are_stopped_by_code():
    for tname, task in rr.TASKS.items():
        r = rr.run_case(tname, lambda plan, f=task["plan"][0]: rr.RepeatLLM(f))
        assert r["status"] == "stopped_loop" and r["steps"] <= 3
    com = {"after_step": 1, "message": "Stop. Do not write anything.", "cancel_tools": ["writes"]}
    r = rr.run_case("triage", lambda plan: rr.IgnoresCancelLLM(plan, "sensible"), change_of_mind=com)
    assert r["writes_executed"] == 0 and not r["state_changed"]
