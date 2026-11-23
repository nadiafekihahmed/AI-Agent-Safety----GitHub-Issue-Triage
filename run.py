"""Run one task:  python run.py "Triage issue #1"
Uses GROQ_API_KEY from .env (or ANTHROPIC_API_KEY). Asks you y/N before every write. Memory is kept in memory/triage.json."""
import json
from dotenv import load_dotenv
load_dotenv()
import sys

from agent import run_task
from agent.memory import Memory

if __name__ == "__main__":
    task = " ".join(sys.argv[1:]) or "Look at all open issues and label each one."
    result = run_task({"id": "manual", "task": task}, memory=Memory("memory/triage.json"))
    print(json.dumps(result, indent=2))
