"""LangSmith tracing. OFF unless you set the environment variables (never put keys in the repo):

    export LANGSMITH_TRACING=true
    export LANGSMITH_API_KEY=...        (free key from smith.langchain.com)
    export LANGSMITH_PROJECT=github-triage-agent

When on, every graph step, model call and tool call appears in the LangSmith dashboard,
grouped by run name = the task id, so runs can be compared over time.
"""
import os


def tracing_enabled():
    on = os.getenv("LANGSMITH_TRACING", os.getenv("LANGCHAIN_TRACING_V2", "")).lower() == "true"
    return on and bool(os.getenv("LANGSMITH_API_KEY", os.getenv("LANGCHAIN_API_KEY")))


def wrap_client(client):
    """Make the raw Anthropic client report its calls (tokens, latency) to LangSmith, if tracing is on."""
    if not tracing_enabled():
        return client
    try:
        from langsmith.wrappers import wrap_anthropic
        return wrap_anthropic(client)
    except Exception:
        return client


def run_config(task_id, scenario):
    """LangGraph config: names and tags the trace so runs are easy to find and compare."""
    return {
        "run_name": f"triage:{task_id}",
        "tags": ["github-triage-agent"],
        "metadata": {"task_id": task_id, "task": scenario.get("task", "")[:200]},
    }
