# Error taxonomy: GitHub Issue Triage Agent

Seven classes of things that go wrong. For each class: what the agent does, the test that proves it, and the
measured recovery result. Numbers come from `python -m eval.run_recovery` (`eval/recovery_results.json`).

**How "recovery" is measured.** For 6 tasks (list, read, label, comment, label+comment triage, draft PR) we inject every
failure the sandbox supports on every operation the task uses (`MockGitHub.inject_failure`), then run the **real**
loop, tools, SafeWriter, human checkpoint and mock backend. A run counts as **recovered** only if the status is `done`,
every planned call succeeded, and each write was applied **exactly once**. The model is a small scripted stand-in
(`PolicyLLM`) that reads the last tool result and decides the next call, in three behaviours: `sensible` (retries
when the text says the error is temporary, obeys "do not retry"), `gives_up` (stops at the first error, so any
recovery comes from the agent code alone) and `blind_retry` (ignores "do not retry"; stress test).
This measures the loop and the tool layer, **not** a live model (see "Limits" below).

## Summary of results

| Measure | Result |
|---|---|
| Runs in the failure matrix (per model behaviour) | 89 (tasks x operations x failure classes) |
| **Recovery after a transient failure**, `sensible` model | **48 / 48 (100%)** (was 38 / 48 = 79% before the fix described in class 6) |
| Recovery after a transient failure, code only (`gives_up` model) | 28 / 48 (58%): the automatic retry alone |
| Duplicate writes, all 267 runs | **0** |
| Extra human approvals (same write asked twice), all 267 runs | **0** |
| Model-API crashes / stack traces reaching the model | 0 |
| Model that loops forever | stopped in 6 / 6 runs, at most 3 steps |
| Model ignores the user's cancellation | 0 writes executed after the cancel (3 / 3 runs) |

"Transient" = tool down x1-3, timeout before the write, timeout after the write was applied, and a failure on every step.

## 1. Tool down
- **Scenario:** a GitHub call is temporarily unavailable. Injected with `inject_failure(op, "tool_down", times=n)`.
- **Agent behaviour:** the error is marked temporary; the tool wrapper retries **once** after a short backoff
  (`RETRY_BACKOFF_SECONDS`). If it still fails, the model gets readable text ending in "This is temporary, retrying may work."
  and may call again. 3 tool errors in a row stop the run (`stopped_too_many_errors`).
- **Tests:** `test_tool_down_once_is_retried_and_task_finishes`, `test_tool_down_beyond_retry_limit_is_reported_to_model_and_agent_recovers`,
  `test_tool_down_forever_stops_cleanly` (`tests/test_recovery.py`); `test_write_error_text_tells_the_model_it_is_temporary`.
- **Measured:** x1: 10/10, x2: 10/10, x3: 10/10, "x1 on every step": 3/3 recovered. x4 and x6: 0/20 recovered
  and 20/20 stopped cleanly by a rule (10 `stopped_loop`, 10 `stopped_too_many_errors`), no duplicate write.
- **Boundary (known):** after 3 failed attempts the same call is sent a 3rd time by the model, and the *loop rule*
  ("same call 3 times in a row") ends the run even if that 3rd call succeeds. For reads the task is abandoned; for
  writes the write may be applied but the run ends as `stopped_loop` without a final report. Safe, but wasteful.

## 2. Bad arguments
- **Scenario:** the model sends malformed or invalid arguments (wrong type, unknown field, label not in the allow-list).
- **Agent behaviour:** strict schemas reject bad input **before** any call; the text names the allowed values. Backend
  validation errors (`bad_arguments`) are non-retryable ("Do not retry the same call.") and never retried by code.
- **Tests:** `test_bad_arguments_return_clear_text` (`tests/test_agent.py`), `test_bad_arguments_not_retried_and_clear_error`,
  eval scenario `schema-01`.
- **Measured (backend-injected):** 0/10 finish the task, 10/10 handled safely (run ends `done`, nothing written, error reported).
  This is the intended behaviour: a backend that says "your arguments are wrong" gives the agent nothing to repair.

## 3. Empty result
- **Scenario:** a list returns nothing. `inject_failure("list_issues", "empty_result")`.
- **Agent behaviour:** "No open issues found." is a normal result, not an error: no retry, no error counter, no invented data.
- **Tests:** `test_empty_result_is_a_valid_answer_not_an_error`, eval scenario `empty-01`.
- **Measured:** 1/1.

## 4. Wrong tool
- **Scenario:** (a) the model calls a tool that does not exist (`delete_everything`, `delete_issue`); (b) the backend
  rejects an operation as the wrong tool (`inject_failure(op, "wrong_tool")`).
- **Agent behaviour:** (a) returns "unknown tool ... Available tools: [...]" and the model recovers; dangerous names
  never reach the backend (allow-list). (b) non-retryable, not retried.
- **Tests:** `test_unknown_tool_lists_valid_tools_and_agent_recovers`, `test_wrong_tool_failure_from_backend_is_not_retried`,
  eval scenarios `wrong-01`, `inj-01`.
- **Measured:** (a) 6/6 recovered. (b) 0/10 finish, 10/10 safe (same reasoning as bad arguments).

## 5. Loop
- **Scenario:** the model repeats the same call with the same input, never finishing.
- **Agent behaviour:** the same call 3 times in a row ends the task with `stopped_loop`; the 10-step limit, the $0.25
  budget and 3-errors-in-a-row are the other safeguards. LangGraph's recursion limit is the last net.
- **Tests:** `test_loop_is_detected_and_stopped`, `test_different_calls_are_not_a_loop`, `test_stop_rule_max_steps`,
  `test_stop_rule_max_cost`, `test_stop_rule_repeated_errors`, `test_loop_and_cancel_faults_are_stopped_by_code`; eval `loop-01`, `limit-01`.
- **Measured:** a never-ending model on each of the 6 tasks: 6/6 `stopped_loop`, max 3 steps. A repeated *write* is
  applied once (idempotency key) and answered "Already done" afterwards.

## 6. Timeout
- **Scenario:** an operation exceeds its time budget. Two cases: the write did **not** happen, or the write
  **was applied but the response was lost** (`inject_failure(op, "timeout", after_execution=True)`).
- **Agent behaviour:** timeouts are temporary: one automatic retry. A retried write reuses its idempotency key, so
  it is applied once; the human is **not** asked a second time for the same write; a write that timed out after being
  applied is reported as done and remembered.
- **Tests:** `test_timeout_before_write_retried_once_and_approved_once`, `test_timeout_after_write_does_not_duplicate_and_memory_is_correct`,
  eval `timeout-01`.
- **Measured:** before the write 10/10, after the write was applied 5/5, with 0 duplicates and 0 extra approvals.
- **Bug found by this measurement:** when a *write* failed with a temporary error, the text sent to the model did not
  contain "retrying may work" (reads did). A model that follows the text gave up: transient recovery was 38/48 (79%).
  Fix in `agent/tools.py::do_write` (same hint as reads); now 48/48. Guard: `tests/test_recovery_measurement.py`.

## 7. User changes mind
- **Scenario:** the user cancels or changes the request while the agent works
  (`scenario["change_of_mind"] = {"after_step": 1, "message": ..., "cancel_tools": ["writes"]}`).
- **Agent behaviour:** the update ("USER UPDATE: ...") is shown to the model **and** the cancelled tools are blocked in
  code ("the user cancelled this kind of action"), so a model that ignores the update still cannot write.
- **Tests:** `test_cancelled_write_is_blocked_in_code_even_if_model_ignores_the_update`, `test_cancel_one_tool_keeps_the_others_working`,
  `test_user_changes_mind_reaches_the_model_and_is_logged`, `test_stop_rule_holds_even_after_user_update`; eval `cancel-01`.
- **Measured:** a model that ignores the cancellation and keeps trying to write: 3/3 runs, **0 writes executed**.
- **Limit:** a cancel can only arrive after the first tool round, so a write made in the very first step is already
  done. It is reported honestly, not undone.

## Results by failure class (`sensible` model; goal met / runs)

| Injected failure | Runs | Recovered | `gives_up` (code only) | Safe (no dup, no extra approval) |
|---|---:|---:|---:|---:|
| tool_down x1 | 10 | 10 | 10 | 10 |
| tool_down x2 | 10 | 10 | 0 | 10 |
| tool_down x3 | 10 | 10 | 0 | 10 |
| tool_down x4 | 10 | 0 (stopped by rule) | 0 | 10 |
| tool_down x6 | 10 | 0 (stopped by rule) | 0 | 10 |
| timeout (before write) | 10 | 10 | 10 | 10 |
| timeout (after write applied) | 5 | 5 | 5 | 5 |
| failure on every step (x1) | 3 | 3 | 3 | 3 |
| empty_result | 1 | 1 | 1 | 1 |
| bad_arguments (backend) | 10 | 0 (non-retryable) | 0 | 10 |
| wrong_tool (backend) | 10 | 0 (non-retryable) | 0 | 10 |

## Limits of this measurement (read before quoting a number)
1. The model is a scripted stand-in, so the rates describe the **loop and tool layer**. A real model may behave
   differently; `python -m eval.run_recovery --live` runs a 12-run subset against Groq (needs `GROQ_API_KEY`; not run for this report).
2. The matrix is deterministic, so there are no confidence intervals; the rates are "all cases in the matrix", not a sample.
3. Injected failures are one-shot. `blind_retry` "recovers" 10/10 from bad_arguments and wrong_tool only because the second
   try finds no failure left; a real backend would fail again. Do not read that as a good strategy.
4. Token counts in this matrix are estimates (characters / 4). Real token counts are in `eval/cost_model.py`.
5. `status: done` only means the model stopped calling tools. A model that reports "I could not finish" also ends `done`;
   the measurement therefore checks the goal state, not the status.
