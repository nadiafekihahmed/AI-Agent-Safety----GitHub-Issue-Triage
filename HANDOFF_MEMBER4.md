# Handoff to Member 4 — Evaluation package

This folder contains the integrated Project 3 repository and Member 3's evaluation contribution.

## Member 3 deliverables

- `eval/SCENARIOS.md`: inventory of 30 deterministic scenarios.
- `eval/run_eval.py`: trajectory-level evaluation harness using `ScriptedLLM` through the actual agent loop, tools, sandbox, and approval checkpoint.
- `eval/test_eval_structure.py`: structural checks for scenario count, injection cases, and stop-rule cases.
- `eval/results.json`: recorded deterministic evaluation output.
- `eval/MEMBER3_RESULTS.md` and `docs/member3_eval_report_section.md`: results and report text.

## Reproduce the deterministic evaluation

Run these commands from this `agent_groq_ready` directory after installing dependencies:

```bash
python -m pip install -r requirements.txt
python -m pytest -q eval/test_eval_structure.py
python -m eval.run_eval
python -m pytest -q
```

`python -m eval.run_eval` regenerates `eval/results.json`. Its latency/token/cost figures are deterministic scripted estimates, not live Groq latency or provider billing. The Groq-backed evaluation in `eval/run_groq_eval.py` is separate and requires a locally configured `GROQ_API_KEY`.

## Handoff notes

- No `.env` file or API key is included. Copy `.env.example` to `.env` locally and add a newly rotated key if a live Groq run is needed. Never commit or share `.env`.
- `.venv`, Python caches, pytest caches, runtime logs, and local memory state have been excluded. Recreate them by installing dependencies and running the project.
- The result summary in `eval/results.json` is the numerical source of truth. The two Member 3 Markdown summaries have been synchronized with its p50 (0.006 s) and p95 (0.5052 s).
- A previous run was documented as 64 passed and 3 skipped. Re-run the commands above in the recipient's environment; dependency installation and test results can vary by environment.
- The offline evaluation does not prove that a live model always gets 100%; it measures the deterministic trajectories defined in the scenarios.

## Member 4 integration request

Please keep the `eval/` folder in the final repository. If the agent loop, tool schemas, sandbox behavior, or failure handling changes, rerun `python -m eval.run_eval` and the full test suite, then review any changed trajectories before accepting updated results.
