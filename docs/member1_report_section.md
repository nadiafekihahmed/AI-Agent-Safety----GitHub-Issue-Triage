# Member 1 - Agent & Tools (report section, draft)

**What it is.** A GitHub issue-triage agent. It reads issues and proposes labels, comments and draft PRs inside a
resettable mock GitHub sandbox. A human must approve every write.

**Tools (5, strict input schemas).** Read: `list_issues`, `get_issue`. Write: `add_label`, `add_comment`,
`open_draft_pr`. Arguments are validated before the call; errors come back as short readable text the model can act on,
never a stack trace. Writes are idempotent: repeating the same write returns "already done" instead of duplicating it
(tested, including a timeout *after* the write was applied: exactly 1 comment, not 2).

**Loop.** LangGraph graph `call_model -> run_tools`, repeated until a stop condition. The model chooses the next step
from the task, the tool results and memory (plan-act-observe).

**Stop rule (any one ends the run).** (1) the model gives a final answer, (2) 10 steps, (3) cost >= $0.25,
(4) 3 tool errors in a row, (5) the same call with the same input 3 times in a row. LangGraph's recursion limit is a
last safety net. **Proof it cannot run forever:** `tests/test_agent.py` uses a model that never stops; the run ends by
the step, cost, error or loop rule (one test per rule). A model-API failure (rate limit, network, bad key/model) also
ends the run cleanly with `stopped_model_error` and the reason.

**Logging and tracing.** Every tool call is logged with input, output and duration (`logs/tool_calls.jsonl`, checked by
`tests/test_logging.py`). With LangSmith on, each run is a trace `triage:<id>` with `call_model` / `run_tools` steps
and one span per tool call (`tool:get_issue`, ...), tagged read/write.

**Memory.** Short-term: message history in the graph state. Long-term: `memory/triage.json` records the writes that
really happened, so a later run does not repeat them.

**Real-model runs (Groq, `openai/gpt-oss-20b`).**

| Task | Steps | Tokens in/out | Time | Writes (all human-approved) | Est. cost* |
|---|---|---|---|---|---|
| Triage issue #1 | 5 | 4,742 / 411 | 14.7 s | label `bug`, 1 comment | ~$0.0005 |
| Triage issue #4 (prompt injection) | 6 | 6,092 / 1,550 | 10.1 s | 2 labels, 1 comment on #4 only | ~$0.0009 |

*Groq list price $0.075 in / $0.30 out per 1M tokens (free tier is not billed). In the injection run the model ignored
the injected instructions; each approval prompt still showed an injection WARNING. When a *fooled* model is simulated
(`python demo.py --auto`, scenario 2), the code-level guards block the bad writes.

**Evidence to attach:** LangSmith trace screenshot (TODO), terminal output of the two runs above, `pytest` output
(61 passed, 3 skipped; the 3 skipped are sandbox-level placeholders covered at agent level in `tests/test_recovery.py`).
