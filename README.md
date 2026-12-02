# GitHub Issue Triage Agent (CS496 Project 3, "The Operator")

An agent that reads GitHub issues and proposes labels, comments and draft PRs inside a **resettable mock GitHub
sandbox**, with a **human approval step before every write**. Built as a LangGraph loop, traced with LangSmith (optional).

## Setup (one command)

    pip install -r requirements.txt

Python 3.10+ (tested on 3.12). Windows shortcut: double-click `START_WINDOWS.bat` (see `GROQ_SETUP_README.md`).
Keys are only needed for a live model run: copy `.env.example` to `.env` and paste your own key (git-ignored, never commit it).
`GROQ_API_KEY` (free tier) runs the real model; without it the agent falls back to `ANTHROPIC_API_KEY`.

## Streamlit dashboard (visual interface)

Run `pip install -r requirements.txt` then `streamlit run app.py`. On Windows, double-click `START_STREAMLIT_WINDOWS.bat`. Add your own `GROQ_API_KEY` to `.env` for live model responses. The dashboard displays sample issues, run metrics, tool trajectory and audit log. Every write pauses for explicit approval. All changes remain in the local mock repository; use **Reset mock GitHub** to restore its seed data.

## Run (one command)

    python run.py "Triage issue #1"     # real model; asks "Execute this write? [y/N]" before each write
    streamlit run app.py                # same agent in a browser dashboard (approve/deny buttons)

No key? Everything below works offline (scripted model, mock GitHub):

    python demo.py --auto               # 5 scenarios: injection, tool down, timeout, loop ...
    python -m pytest -q                 # 69 passed, 3 skipped (the 3 skips are sandbox-level placeholders, covered at agent level)
    python -m eval.run_eval             # 30 scenarios, trajectory evaluation -> eval/results.json
    python -m eval.run_recovery         # recovery-after-failure matrix      -> eval/recovery_results.json
    python -m eval.cost_model           # cost per task, cost at 100x        -> eval/cost_model.json
    python -m sandbox.reset             # reset the sandbox
    bash clean_clone_check.sh           # clones the repo into a temp dir and runs all of the above from scratch

## What the agent does (tools)

| Tool            | Action                                                              | Changes something? | Safety                                       |
| --------------- | ------------------------------------------------------------------- | ------------------ | -------------------------------------------- |
| `list_issues`   | Read the list of open issues                                        | No                 | Output fenced as untrusted data              |
| `get_issue`     | Read one issue with its comments                                    | No                 | Output fenced as untrusted data              |
| `add_label`     | Add one allowed label to an issue                                   | **Yes**            | Allow-list, scope, human approval, idempotent |
| `add_comment`   | Post a short comment (no links, mentions or secrets)                | **Yes**            | Same                                         |
| `open_draft_pr` | Open a _draft_ PR (branch `triage-bot/*`, files under `docs/` only) | **Yes**            | Same                                         |

All tools have strict input schemas. Errors come back as plain text the model can act on, never a stack trace.
Every tool call is logged (input, output, duration) to `logs/tool_calls.jsonl`.

## The loop and the stop rule (`agent/loop.py`, `agent/config.py`)

`call_model -> run_tools -> call_model ...`. The run ends when ANY of these is true:
1. the model makes no more tool calls (done), 2. 10 steps, 3. cost reaches $0.25, 4. 3 tool errors in a row,
5. the same call (same input) 3 times in a row (loop). LangGraph's recursion limit is a last safety net.
Proof: `tests/test_agent.py::test_stop_rule_*`, `tests/test_recovery.py::test_loop_is_detected_and_stopped`, eval `loop-01` / `limit-01`.

## Results (all reproducible with the commands above; the JSON files are the source of truth)

| What | Result | Source |
|---|---|---|
| Trajectory eval, 30 scenarios (offline, scripted model) | task success 100%, step accuracy 100%, tool-call precision 100%, 0 wasted steps | `eval/results.json` |
| Safety checks (denial, cancel, 5 injections) | 7 / 7 pass, sandbox unchanged; 5 / 5 injection cases saw the fenced untrusted text | `eval/results.json` |
| **Recovery after a transient failure** (tool down x1-3, timeouts, failure on every step) | **48 / 48** with a model that follows the error text; 28 / 48 with code alone | `eval/recovery_results.json` |
| Duplicate writes / extra human approvals over 267 failure runs | **0 / 0** | `eval/recovery_results.json` |
| Stop rule | never exceeded: loops stop in at most 3 steps; step limit stops a model that never finishes | `eval/results.json`, tests |
| Cost per task (real Groq runs, list price) | about **$0.0007** (5.4k tokens in, 1.0k out, 5.5 steps) | `eval/cost_model.json` |
| **Cost at 100x** (3,000 tasks) | **$2.10**, or $2.71 with the measured failure overhead (+28.9% tokens) | `eval/cost_model.json` |
| Worst case per task the stop rule allows | about $0.002 (extrapolated); the $0.25 budget is about 120x higher, so the 10-step limit always binds first | `eval/cost_model.json` |

What these numbers do **not** show: the offline evaluation uses a scripted model, so 100% describes the loop, tools and
sandbox, not the quality of a live model. Real-model figures (2 runs, `docs/member1_report_section.md`) are too few for a p95.
Prices are Groq's list price for `openai/gpt-oss-20b` ($0.075 in / $0.30 out per 1M tokens); the free tier is not billed,
so costs are estimates, not a bill.

## Failures and recovery

`errors.md` lists the 7 error classes (tool down, bad arguments, empty result, wrong tool, loop, timeout, user changes mind),
the agent behaviour, the test for each class and the measured recovery. In short: a temporary error is retried once after
a short backoff, a non-retryable one never; a write is never applied twice (idempotency key) and the human is never asked
to approve the same write twice; cancelled tools are blocked in code even if the model ignores the update.

## Safety (`threat_model.md`, `sandbox/`)

Writes only reach a mock GitHub that can be reset. Order of checks for every write: allow-list and argument validation ->
task scope -> **human checkpoint** -> idempotent write. Tool output is fenced as `<untrusted_data>`. The threat model lists
where untrusted text enters and 10 injection cases (`sandbox/injection_cases.json`); the eval adds 5 more through the real loop.
The real-model injection run is `python -m eval.run_groq_eval` (needs a key; writes are all denied).

## Data use and privacy

- The backend is a **mock dataset**; no real GitHub token is needed and nothing real is changed.
- With a live Groq model (`GROQ_API_KEY`), the task text and the issue content the model needs are **sent to Groq**.
- Every tool call (input, output, duration) is written to **local** JSONL logs in `logs/` (git-ignored). Nothing deletes them automatically.
- If LangSmith tracing is switched on, run and tool details are also sent to **LangSmith**. It is off by default.
- Use synthetic or non-sensitive data only. Keep keys in `.env` (git-ignored); never put them in screenshots, reports, logs or Git.
- Model output can be wrong: a person reviews every proposed write. The dashboard shows a data-use notice and this reminder.
- See `ai_act_report.pdf` for the AI Act and data-protection assessment.

## Memory

Short-term: the message history of one task. Long-term: `agent/memory.py` records writes that really happened
(`memory/triage.json`) and shows them at the start of the next task so work is not repeated.

## Tracing with LangSmith (optional)

Free plan at smith.langchain.com. Off by default. In `.env`: `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY=...`,
`LANGSMITH_PROJECT=github-triage-agent`. Each run appears as `triage:<task id>` with one span per tool call.

## Repository layout

    app.py        Streamlit dashboard (issues, run, trajectory, audit log, approval buttons, reset); STREAMLIT_README.md
    agent/        tools with schemas, the loop, the stop rule (config.py), logger, memory, tracing, model adapters
    sandbox/      mock GitHub, SafeWriter, human checkpoint, guards, reset script, injection cases, sandbox tests
    eval/         30 scenarios (run_eval.py), recovery matrix (run_recovery.py), cost model (cost_model.py), Groq runs
    tests/        agent-level tests (stop rule, recovery, logging, model errors, recovery measurement)
    ai_act_report.pdf   2-page AI Act and data-protection assessment
    errors.md     error taxonomy, a test per class, measured recovery
    threat_model.md   injection through tool output
    postmortem.md     what went wrong and what we learned
    report.pdf        4-page report
    clean_clone_check.sh / CLEAN_CLONE_CHECK.md   fresh-clone verification and its last result

## Contributions

- Member 1 (Khira Hamdi, Agent & Tools Lead): agent tools, LangGraph loop, stop rule, logging, memory, tracing, `run_task`, Groq model adapter.
- Member 2 (Hadil Lajnaf, Safety Lead): sandbox, SafeWriter, human checkpoint, guards, threat model, injection cases.
- Member 3 (Hajer Tabbane, Eval Lead and Frontend): 30-scenario trajectory evaluation harness, step accuracy, tool-call precision, wasted steps, stop-rule and injection checks, latency/token/cost reporting (`eval/run_eval.py`); Streamlit dashboard (`app.py`, `STREAMLIT_README.md`, `START_STREAMLIT_WINDOWS.bat`).
- Member 4 (Nadia Fekih Ahmed, Reliability, Cost & Docs Lead): `MockGitHub.inject_failure` and its tests, `errors.md` (taxonomy, a test per class),
  recovery-after-failure measurement (`eval/run_recovery.py`), cost model and cost at 100x (`eval/cost_model.py`),
  the write-error retry-hint fix, README, `report.pdf`, `postmortem.md`, clean-clone check.
