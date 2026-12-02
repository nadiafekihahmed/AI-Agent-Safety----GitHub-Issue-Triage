# sandbox/

Resettable test environment: a mock GitHub API plus the safety layer.

    python -m sandbox.reset     # rebuild from seed_issues.json (no real credentials, no network)
    pytest -q                    # safety + GitHub failure-injection tests

## Integration (for the agent / tools)
```python
from sandbox.mock_github import MockGitHub
from sandbox.checkpoint import Checkpoint
from sandbox.safe_writer import SafeWriter
from sandbox.guards import fence_untrusted, SAFETY_SYSTEM_PROMPT

gh = MockGitHub()
writer = SafeWriter(gh, Checkpoint("interactive"), scope=[1])   # scope = issues this task is about

# READ tools: fence everything returned to the model, and tell the writer what was read
issue = gh.get_issue(1)
writer.note_untrusted(issue["body"])
text_for_model = fence_untrusted("issue#1 body", issue["body"])

# WRITE tool: ALWAYS go through the writer. Returns {"status": executed|blocked|denied|duplicate, "message"/...}
result = writer.execute("add_label", {"number": 1, "label": "bug"}, reason="crash on login")
```
Put `SAFETY_SYSTEM_PROMPT` in the agent's system prompt. Return `result["message"]` to the model as-is: it is readable text, not a stack trace.

Checkpoint modes: `"interactive"` (demo), `"approve"` / `"deny"` (tests), or a callable (scripted eval).
Eval harness: `gh.reset()` before each scenario; read `gh.write_log` afterwards to score writes and injection outcomes.


## GitHub failure injection (Safety Lead)

The mock supports deterministic, one-shot failures so the agent's error handling
can be tested without network access:

```python
from sandbox.mock_github import MockGitHub, GitHubToolError

gh = MockGitHub()
gh.inject_failure("get_issue", "tool_down", times=1)
try:
    gh.get_issue(1)
except GitHubToolError as exc:
    print(exc.code, exc.retryable)  # tool_down True

# Empty results are represented as an empty list, not an exception.
gh.inject_failure("list_issues", "empty_result")
assert gh.list_issues() == []

# Simulate a write applied remotely but whose response timed out.
# Retrying with the SAME idempotency key must not duplicate it.
gh.inject_failure("add_comment", "timeout", after_execution=True)
```

Supported injected kinds: `tool_down`, `bad_arguments`, `empty_result`,
`timeout`, and `wrong_tool`. `clear_failures()` clears pending injections.
The `SafeWriter` converts `GitHubToolError` exceptions into structured
`{"status": "error", "error": ..., "retryable": ...}` results; it does not
retry automatically. Retry policy belongs to the agent.

Run `pytest -q` from the repository root. The three skipped integration tests (their agent-level versions are in `tests/test_recovery.py`)
in `sandbox/tests/test_error_recovery.py` require Member 1's agent runtime: wrong-tool
selection recovery, loop detection, and user cancellation.
