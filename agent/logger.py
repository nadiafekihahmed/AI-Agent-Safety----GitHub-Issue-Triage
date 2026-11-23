"""One JSON line per tool call: input, output, time. Member 3 and 4: tell me the fields you need."""
import json
import os
import time


class CallLogger:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def log(self, **fields):
        fields["ts"] = time.time()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(fields, ensure_ascii=False) + "\n")
