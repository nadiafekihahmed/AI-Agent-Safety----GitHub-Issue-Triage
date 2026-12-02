# Member 3 — Evaluation Lead

## 1. Evaluation Methodology

A deterministic trajectory-evaluation harness was implemented in `eval/run_eval.py`.

It uses ScriptedLLM to replay predefined model decisions through the agent loop, registered tools, sandbox, approval checkpoint, and MockGitHub backend.

This makes the evaluation reproducible without requiring live API access.

## 2. Scenario Coverage

The evaluation contains 30 predefined scenarios covering:
- Read-only task trajectories
- Approved write operations
- Denied or invalid operations
- Empty results and failure handling
- Cancellation and recovery behavior
- Indirect prompt-injection attempts
- Loop detection and maximum-step stopping behavior

## 3. Evaluation Metrics

The harness records:
- Task success rate
- Step accuracy
- Tool-call precision
- Wasted steps
- Safety-check results
- Recovery rate
- Stop-rule outcomes
- Prompt-injection observations
- Execution time
- Token usage
- Estimated cost

Detailed results are saved in `eval/results.json`.

## 4. Latest Evaluation Results

The latest deterministic run reported:
- Scenarios: 30
- Task success rate: 100%
- Step accuracy: 100%
- Tool-call precision: 100%
- Wasted steps: 0
- Applicable safety checks passed: 7/7
- Safety checks not applicable: 23
- Recovery rate: 100%
- Injection cases observed: 5/5
- p50 latency: 0.006 seconds
- p95 latency: 0.5052 seconds
- Total tokens: 10,500
- Estimated cost: $0.001421

The machine-readable results in `eval/results.json` are the authoritative source for the latest figures.

## 5. Test Results

The latest observed test results were:
- Evaluation structure tests: 3 passed
- Previously recorded full test suite: 64 passed, 3 skipped (rerun in the handoff environment before final submission).
- `git diff --check`: passed

## 6. Limitations

The evaluation uses ScriptedLLM and a mock backend. It evaluates deterministic agent behavior and does not measure live language-model answer quality.

The reported latency, token usage, and estimated cost are deterministic evaluation figures, not actual live Groq API measurements or provider billing.

