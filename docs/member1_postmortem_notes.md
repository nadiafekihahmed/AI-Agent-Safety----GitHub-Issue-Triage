# Member 1 - postmortem notes (what went wrong, what we changed)

1. **Default Groq model returned 404.** `llama-3.3-70b-versatile` was not available to our account
   ("model_not_found"). Found with a one-line diagnostic; changed the default to `openai/gpt-oss-20b` in
   `.env.example` and `agent/groq_llm.py`. Lesson: a clean clone must run with the shipped defaults.
2. **Prices were set to 0.0 for the free tier.** This silently disabled the $0.25 budget stop rule and made
   `test_stop_rule_max_cost` fail. Fix: real list prices in `agent/config.py`, and the test sets its own prices.
3. **A model API error crashed the whole run with a traceback** (rate limit/network). Fix: stop cleanly with
   `stopped_model_error`, no writes, plus a test (`tests/test_model_error.py`).
4. **The first version of that clean stop hid the cause** (we saw only "API failed" and had to run a separate
   diagnostic). Fix: the status message now includes the error type and message.
5. **`demo.py` was missing from one packaged version** and the log-field test did not exist. Both restored/added.
6. **Scripted vs real model was confusing for teammates.** The demo uses a scripted model on purpose (repeatable
   injection/failure/loop cases); real-model runs use Groq. We now state this wherever we show demo output.

Still open at time of writing: LangSmith trace screenshot with a real key; more real-model runs for the eval (Member 3).
