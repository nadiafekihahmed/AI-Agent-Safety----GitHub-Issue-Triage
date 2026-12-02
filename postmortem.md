# Postmortem: GitHub Issue Triage Agent

What went wrong, how we found it, what we changed, and what is still open. Items 1-6 come from building the agent,
items 7-12 from measuring reliability and cost, items 13-16 from the documentation and hand-off. Each item says what
evidence backs it.

## A. Building the agent

1. **The default Groq model returned 404.** `llama-3.3-70b-versatile` was not available to our account (`model_not_found`).
   A one-line diagnostic found it; the default became `openai/gpt-oss-20b` (`.env.example`, `agent/groq_llm.py`).
   *Lesson:* a clean clone must run with the shipped defaults; test the defaults on a second account.
2. **Prices were set to 0.0 for the free tier.** That silently disabled the $0.25 budget rule and made
   `test_stop_rule_max_cost` fail. Fix: real list prices in `agent/config.py`; the test sets its own prices.
   *Lesson:* a stop rule that depends on a number must fail loudly when the number is zero.
3. **A model API error crashed the whole run with a traceback** (rate limit, network). Fix: stop cleanly with
   `stopped_model_error`, no writes, plus `tests/test_model_error.py`.
4. **The first clean stop hid the cause.** We saw only "API failed" and needed a separate diagnostic. The status
   message now includes the error type and message.
5. **`demo.py` was missing from one packaged version and the log-field test did not exist.** Both restored or added.
6. **Scripted vs real model confused teammates.** The demo and the 30-scenario eval use a scripted model on purpose
   (repeatable injection, failure and loop cases); real-model runs use Groq. We now say which one produced every number.

## B. Reliability and cost (found while measuring)

7. **Writes did not tell the model that a failure was temporary.** Read tools ended an error with "This is temporary,
   retrying may work."; the write path (`do_write`) did not. A model that follows the text gave up after the automatic
   retry failed. We found it only because we measured recovery over a matrix (tool down x1-3, timeouts, a failure on
   every step) instead of the 3 recovery scenarios in the first eval. Recovery after a transient failure was
   **38 / 48 (79%)**; the one-line fix in `agent/tools.py` made it **48 / 48**. Guard: `tests/test_recovery_measurement.py`
   (3 of its 5 tests fail without the fix).
   *Lesson:* error text is part of the interface. Every path that can raise a `ToolError` needs the same hint, and a
   test should assert the text, not only the status.
8. **The first eval's "recovery rate = 100%" was weak evidence.** It covered 3 scenarios whose scripted replies were
   written to succeed. A scripted trajectory that cannot fail proves the plumbing, not the recovery. The matrix has
   89 runs per model behaviour and shows where recovery really stops (item 9, and non-retryable errors).
9. **The loop rule counts failed attempts, so a legitimate retry can trip it.** After a long outage (4+ failed
   attempts) the model's third identical call is stopped as a loop even if it succeeds: reads are abandoned, writes may
   be applied while the run ends as `stopped_loop` with no final report. No duplicate write happened in any run, so it is
   safe but wasteful. *Not changed:* the stop rule is the team's proof that the agent cannot run forever, and loosening
   it needs the stop-rule tests re-argued. Proposed option: count only identical calls that returned the same
   *successful* result, and let the 3-errors-in-a-row rule bound failures.
10. **`status: done` does not mean success.** A model that writes "I could not finish" also ends `done`. Our first
    metric trusted the status; the recovery matrix checks the goal state (every planned call succeeded and each write
    exists exactly once). The same trap applies to a demo: read the result, not the status word.
11. **The dollar budget cannot bind.** At about $0.0007 per task the $0.25 limit is roughly 120x the extrapolated cost
    of even a 10-step run (about $0.002). The 10-step limit always stops the task first. The budget only matters if the model
    is swapped for one priced more than about 120x higher. Keep it as a guard against a price change, but do not cite it as
    the thing that bounds cost today.
12. **Latency cannot be reported honestly yet.** We have 2 real runs, and their 14.7 s and 10.1 s include the time a
    human takes to answer the approval prompt. The offline p50 0.003 s and p95 0.503 s measure orchestration only, and the
    p95 is just one 0.5 s retry backoff. We report no live p95.
    Also: `config.MODEL` names an Anthropic model while the prices are Groq's, so the cost counter is wrong if someone
    runs the Anthropic fallback.

## C. Documentation and hand-off

13. **The same numbers lived in four documents** (`eval/MEMBER3_RESULTS.md`, `docs/member3_eval_report_section.md`,
    README, HANDOFF). p50 and p95 had already drifted once. Rule now: JSON in `eval/` is the source of truth; prose
    quotes it with the command that regenerates it.
14. **Stale statements.** `errors.md` said "recovery rate still to be measured", and two documents quoted different test counts
    ("61 passed" in `docs/member1_report_section.md`, "64 passed" in the Member 3 summaries). Fixed; the clean-clone check
    prints the real counts.
15. **Two evidence items are still missing.** (a) The real-model injection run (`eval/run_groq_eval.py`) writes
    `eval/groq_results.json`, which is git-ignored, so its result is not in the repo. (b) The LangSmith trace screenshot
    is still a TODO in `docs/member1_report_section.md`. The report states both as open.
16. **Dependencies are not pinned** (`>=` only). The clean-clone check records the versions it resolved; pin them
    (`pip freeze`) before the freeze if the demo machine is different.

## What we would do differently
- Write the failure matrix **before** the eval scenarios, and let a failing cell drive the fix.
- Add a second, different stand-in model (or a live run) next to every scripted number, so "100%" is never the only figure.
- Run the clean-clone script on a second machine the day before the freeze, not the hour before.

## Open items (owner: whole team)
- Run `python -m eval.run_recovery --live` and `python -m eval.run_groq_eval` with a fresh key; add the two JSON files and one sentence each to the report.
- Capture the LangSmith trace screenshot.
- Decide on the loop-rule change in item 9.
