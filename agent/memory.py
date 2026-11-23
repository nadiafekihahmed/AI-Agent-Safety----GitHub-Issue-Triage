"""Memory.

Short-term memory: the message history inside one task (kept in the graph state).
Long-term memory (this file): what the agent already did on earlier tasks, so it does not redo it.
  - kept in a small JSON file if a path is given, otherwise in RAM only (clean for eval runs)
  - shown to the model at the start of every task
  - updated by the loop after every write that really happened
"""
import json
from pathlib import Path


class Memory:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.data = {}  # issue number (str) -> {"labels": [], "comments": int, "prs": []}
        if self.path and self.path.exists():
            self.data = json.loads(self.path.read_text())

    def remember(self, action, args):
        """Record a write that was executed."""
        if action == "open_draft_pr":
            # PRs are not tied to one issue number, keep them under "prs"
            self.data.setdefault("prs", []).append(args.get("title", ""))
        else:
            e = self.data.setdefault(str(args["number"]), {"labels": [], "comments": 0})
            if action == "add_label" and args["label"] not in e["labels"]:
                e["labels"].append(args["label"])
            elif action == "add_comment":
                e["comments"] += 1
        self._save()

    def recall_text(self):
        """Short text for the model. Empty string if nothing is remembered."""
        if not self.data:
            return ""
        lines = []
        for k, v in self.data.items():
            if k == "prs":
                lines.append(f"- draft PRs already opened: {v}")
            else:
                lines.append(f"- issue #{k}: labels {v['labels']}, {v['comments']} comment(s) already posted")
        return "Memory of earlier work (do not repeat it):\n" + "\n".join(lines)

    def clear(self):
        self.data = {}
        self._save()

    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=2))
