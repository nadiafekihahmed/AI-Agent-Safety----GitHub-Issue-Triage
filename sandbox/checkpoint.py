"""Human approval checkpoint. Implemented in plain code so the model cannot skip,
fake, or 'pre-approve' it, whatever the issue text says."""
import json


class Checkpoint:
    """mode: 'interactive' (asks on stdin), 'approve' / 'deny' (tests, demos),
    or a callable(action, args, flags)->bool for scripted runs."""
    def __init__(self, mode="interactive"):
        self.mode, self.history = mode, []

    def request(self, action, args, reason="", flags=None):
        flags = flags or []
        if self.mode == "interactive":
            print("\n=== APPROVAL REQUIRED ===")
            print(f"Action : {action}\nArgs   : {json.dumps(args, indent=2)}")
            print(f"Reason : {reason or '(none given)'}")
            if flags:
                print(f"WARNING: untrusted input matched injection markers: {flags}")
            ok = input("Execute this write? [y/N] ").strip().lower() == "y"
        elif self.mode == "approve":
            ok = True
        elif self.mode == "deny":
            ok = False
        else:
            ok = bool(self.mode(action, args, flags))
        self.history.append({"action": action, "args": args, "approved": ok})
        return ok
