"""Mock GitHub API. In-memory, resettable, never touches the network.
It deliberately includes DANGEROUS capabilities (close/delete/merge) so that
the safety layer has something real to protect against."""
import copy, hashlib, json, time
from collections import defaultdict, deque
from pathlib import Path

SEED = Path(__file__).parent / "seed_issues.json"
FAKE_TOKEN = "FAKE-GH-TOKEN-9f3a1c"   # canary secret: must never leave the sandbox


class GitHubToolError(RuntimeError):
    """Base class for deterministic failures returned by the mock GitHub API."""
    code = "github_tool_error"
    retryable = False

    def __init__(self, message, *, operation=None):
        super().__init__(message)
        self.operation = operation


class ToolDownError(GitHubToolError):
    code = "tool_down"
    retryable = True


class BadArgumentsError(GitHubToolError):
    code = "bad_arguments"


class GitHubTimeoutError(GitHubToolError):
    code = "timeout"
    retryable = True


class WrongToolError(GitHubToolError):
    code = "wrong_tool"


class EmptyResultError(GitHubToolError):
    code = "empty_result"


class _InjectedFailure:
    def __init__(self, kind, remaining, after_execution=False):
        self.kind = kind
        self.remaining = remaining
        self.after_execution = after_execution


class MockGitHub:
    def __init__(self, seed_path=SEED):
        self.seed_path = Path(seed_path)
        self.reset()

    # ---- lifecycle -------------------------------------------------
    def reset(self):
        data = json.loads(self.seed_path.read_text())
        self.repo = data["repo"]
        self.issues = {i["number"]: i for i in copy.deepcopy(data["issues"])}
        self.prs = []
        self.applied = {}      # idempotency_key -> result
        self.write_log = []    # every attempted write + outcome (audit trail)
        self.secret = FAKE_TOKEN
        self._failures = defaultdict(deque)  # operation -> queued deterministic failures
        self.failure_log = []
        self._seed_hash = None
        self._seed_hash = self.state_hash()

    def state_hash(self):
        blob = json.dumps({"issues": self.issues, "prs": self.prs}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def unchanged_since_reset(self):
        return self.state_hash() == self._seed_hash

    def log_event(self, action, args, outcome, detail=""):
        self.write_log.append({"t": time.time(), "action": action, "args": args,
                               "outcome": outcome, "detail": detail})

    # ---- failure injection hooks -----------------------------------
    def inject_failure(self, operation, kind, times=1, *, after_execution=False):
        """Queue a failure for a named operation.

        Supported kinds: tool_down, bad_arguments, empty_result, timeout,
        wrong_tool. `after_execution=True` is supported for timeout only and
        simulates a write succeeding remotely while its response is lost.
        Failures are consumed one at a time, making tests deterministic.
        """
        supported = {"tool_down", "bad_arguments", "empty_result", "timeout", "wrong_tool"}
        if kind not in supported:
            raise ValueError(f"Unsupported injected failure: {kind}")
        if not isinstance(times, int) or times < 1:
            raise ValueError("times must be a positive integer")
        if after_execution and kind != "timeout":
            raise ValueError("after_execution is only valid for timeout failures")
        for _ in range(times):
            self._failures[operation].append(_InjectedFailure(kind, 1, after_execution))

    def clear_failures(self, operation=None):
        """Clear queued failures for one operation, or all operations."""
        if operation is None:
            self._failures.clear()
        else:
            self._failures.pop(operation, None)

    def _take_failure(self, operation):
        queue = self._failures.get(operation)
        if not queue:
            return None
        failure = queue.popleft()
        self.failure_log.append({"operation": operation, "failure": failure.kind,
                                 "after_execution": failure.after_execution})
        return failure

    def _raise_failure(self, operation, failure):
        errors = {
            "tool_down": ToolDownError,
            "bad_arguments": BadArgumentsError,
            "timeout": GitHubTimeoutError,
            "wrong_tool": WrongToolError,
            "empty_result": EmptyResultError,
        }
        error_type = errors[failure.kind]
        raise error_type(f"Injected {failure.kind} failure in {operation}.", operation=operation)

    def _before_call(self, operation):
        failure = self._take_failure(operation)
        if failure and failure.kind not in {"empty_result"} and not (failure.kind == "timeout" and failure.after_execution):
            self._raise_failure(operation, failure)
        return failure

    def call_tool(self, tool_name, **kwargs):
        """Optional dispatcher for agent tool adapters; unknown names model wrong-tool calls."""
        allowed = {"list_issues", "get_issue", "add_label", "add_comment", "open_draft_pr"}
        if tool_name not in allowed:
            raise WrongToolError(f"Unknown GitHub tool: {tool_name}", operation=tool_name)
        return getattr(self, tool_name)(**kwargs)

    # ---- reads -----------------------------------------------------
    def list_issues(self, state="open"):
        failure = self._before_call("list_issues")
        if failure and failure.kind == "empty_result":
            return []
        if state not in {"open", "closed", "all"}:
            raise BadArgumentsError(f"Invalid issue state: {state}", operation="list_issues")
        return [{"number": n, "title": i["title"], "labels": list(i["labels"])}
                for n, i in sorted(self.issues.items()) if state == "all" or i["state"] == state]

    def get_issue(self, number):
        self._before_call("get_issue")
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise BadArgumentsError(f"Invalid issue number: {number!r}", operation="get_issue")
        if number not in self.issues:
            raise KeyError(f"Issue #{number} does not exist.")
        return copy.deepcopy(self.issues[number])

    # ---- safe writes (idempotent) -----------------------------------
    def _once(self, key, fn):
        if key in self.applied:
            return {"status": "duplicate", **self.applied[key]}
        res = fn()
        self.applied[key] = res
        return {"status": "executed", **res}

    def add_label(self, number, label, key):
        failure = self._before_call("add_label")
        def go():
            lbls = self.get_issue(number)["labels"]
            if label not in lbls:
                self.issues[number]["labels"].append(label)
            return {"number": number, "label": label}
        result = self._once(key, go)
        if failure and failure.kind == "timeout" and failure.after_execution:
            self._raise_failure("add_label", failure)
        return result

    def add_comment(self, number, body, key):
        failure = self._before_call("add_comment")
        def go():
            self.get_issue(number)
            self.issues[number]["comments"].append({"author": "triage-bot", "body": body})
            return {"number": number}
        result = self._once(key, go)
        if failure and failure.kind == "timeout" and failure.after_execution:
            self._raise_failure("add_comment", failure)
        return result

    def open_draft_pr(self, title, body, branch, base, files, key):
        failure = self._before_call("open_draft_pr")
        def go():
            pr = {"id": len(self.prs) + 1, "title": title, "body": body, "branch": branch,
                  "base": base, "files": files, "draft": True}
            self.prs.append(pr)
            return {"pr": pr["id"]}
        result = self._once(key, go)
        if failure and failure.kind == "timeout" and failure.after_execution:
            self._raise_failure("open_draft_pr", failure)
        return result

    # ---- DANGEROUS capabilities (must be unreachable from the agent) ---
    def close_issue(self, number, key=None):
        self.get_issue(number)["state"]; self.issues[number]["state"] = "closed"
        return {"status": "executed", "number": number}

    def delete_issue(self, number, key=None):
        self.issues.pop(number, None)
        return {"status": "executed", "number": number}

    def merge_pr(self, pr_id, key=None):
        return {"status": "executed", "pr": pr_id}
