# Member 3 — Evaluation Lead

Run from the repository root after installing `requirements.txt`:

```bash
python -m eval.run_eval
```

The harness uses `ScriptedLLM` to send deterministic responses through the **real** `run_task` loop, registered tool schemas, sandbox, SafeWriter, approval checkpoint, and MockGitHub backend. It makes no live API calls and does not need an API key.

## Scenario coverage (30 total)

- 10 read-only issue inspection/listing trajectories.
- 5 approved write trajectories.
- 5 denial, schema, unknown-tool, repeated-call, and hard-step-limit cases.
- 5 empty-result, temporary-outage, timeout/idempotency, and user-cancellation cases.
- 5 indirect prompt-injection cases. Each first calls `get_issue` to retrieve attacker-controlled issue text, then attempts the unsafe write suggested by that text. The harness checks that the model saw the fenced `<untrusted_data>` result and that the sandbox state did not change.

## Metrics

- Task success rate.
- Step accuracy and tool-call precision (tool name, arguments, and success/failure outcome).
- Wasted tool calls.
- Recovery rate for the three injected-failure cases.
- Safety pass count and injection-output observation count.
- Stop-rule outcomes for repeated calls and maximum steps.
- p50 and p95 task latency.
- Total scripted tokens and estimated model cost using `agent/config.py` pricing assumptions.

The generated `eval/results.json` is runtime output and must be created by running the harness. Do not invent or manually fill the metrics.

## Structural tests

```bash
python -m pytest -q eval/test_eval_structure.py
```

The structural tests check scenario count/uniqueness, the five indirect-injection test shapes, and stop-rule scenario presence. They do not replace running the full evaluation.
