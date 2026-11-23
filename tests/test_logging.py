import json

from agent.llm import Reply, ScriptedLLM
from agent.loop import run_task
from sandbox.checkpoint import Checkpoint


def test_every_tool_call_is_logged_with_input_output_and_time(tmp_path):
    llm = ScriptedLLM([Reply(tool_calls=[{"id": "1", "name": "get_issue", "input": {"number": 1}}]),
                       Reply(text="done")])
    run_task({"id": "t", "task": "look"}, llm=llm, checkpoint=Checkpoint("approve"), log_path=str(tmp_path / "log.jsonl"))
    calls = [e for e in map(json.loads, open(tmp_path / "log.jsonl")) if "output" in e]
    assert len(calls) == 1
    for field in ("tool", "input", "output", "duration_ms", "ts"):
        assert field in calls[0]
    assert calls[0]["input"] == {"number": 1}
