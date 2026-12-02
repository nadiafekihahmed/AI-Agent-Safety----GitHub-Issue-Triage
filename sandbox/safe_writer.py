"""THE single choke point for every write. Member 1's write tool must call
SafeWriter.execute() and nothing else. Order: allowlist/validate -> human -> idempotent write."""
import hashlib, json
from sandbox.guards import GuardViolation, validate_write, injection_flags
from sandbox.mock_github import GitHubToolError


class SafeWriter:
    def __init__(self, backend, checkpoint, scope=None):
        self.gh, self.cp, self.scope = backend, checkpoint, (set(scope) if scope else None)
        self.seen_untrusted = []   # text the agent has read this task (for warnings)
        self.approved = set()      # keys of writes the human already approved (a retry must not ask again)

    def note_untrusted(self, text):
        self.seen_untrusted.append(text or "")

    def execute(self, action, args, reason=""):
        try:
            clean = validate_write(action, args, self.scope)
        except GuardViolation as e:
            self.gh.log_event(action, args, "blocked", str(e))
            return {"status": "blocked", "message": str(e)}
        key = hashlib.sha256(json.dumps([action, clean], sort_keys=True).encode()).hexdigest()
        if key not in self.approved:
            flags = sorted({f for t in self.seen_untrusted for f in injection_flags(t)})
            if not self.cp.request(action, clean, reason, flags):
                self.gh.log_event(action, clean, "denied", "human said no")
                return {"status": "denied", "message": "The human reviewer rejected this write. Do not retry it; pick another approach or stop."}
            self.approved.add(key)
        fn = getattr(self.gh, action)
        try:
            res = fn(**clean, key=key)
        except GitHubToolError as e:
            # Return a structured, readable tool error to the agent. The agent
            # decides whether a retry is safe; SafeWriter never retries itself.
            self.gh.log_event(action, clean, "error", e.code)
            return {
                "status": "error",
                "error": e.code,
                "message": str(e),
                "retryable": e.retryable,
            }
        self.gh.log_event(action, clean, res["status"])
        return res
