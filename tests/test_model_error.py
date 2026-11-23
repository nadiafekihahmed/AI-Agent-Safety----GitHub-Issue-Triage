from agent.loop import run_task
from sandbox.checkpoint import Checkpoint


class FailingLLM:
    def next(self, *args):
        raise RuntimeError("429 rate limit")


def test_model_api_error_stops_cleanly(tmp_path):
    """A rate limit or network error from the model must end the task cleanly, never a traceback."""
    r = run_task({"id": "t", "task": "triage"}, llm=FailingLLM(), checkpoint=Checkpoint("approve"),
                 log_path=str(tmp_path / "log.jsonl"))
    assert r["status"] == "stopped_model_error" and r["steps"] == 0 and r["writes"] == []
