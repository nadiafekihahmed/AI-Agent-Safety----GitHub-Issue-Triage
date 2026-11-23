"""Stop rule and pricing. The stop rule is written first, the agent is built around it.

The agent stops when ANY of these is true:
  1. The model replies with no tool call (done-rule).
  2. steps >= MAX_STEPS            (hard step limit)
  3. cost_usd >= MAX_COST_USD      (budget limit)
  4. MAX_TOOL_ERRORS_IN_A_ROW tool errors happen back to back (stuck rule)
  5. the same tool call (same input) is made MAX_REPEATED_CALLS times in a row (loop rule)
"""

MAX_STEPS = 10
MAX_COST_USD = 0.25
MAX_TOOL_ERRORS_IN_A_ROW = 3
MAX_REPEATED_CALLS = 3
MAX_RETRIES_PER_CALL = 1  # retry a tool once if it reports a temporary failure
RETRY_BACKOFF_SECONDS = 0.5  # wait before a retry (tests set this to 0)

MODEL = "claude-sonnet-5-5"
# Cost-model estimate: Groq list prices (USD per 1M tokens). The free tier is not billed.
PRICE_IN_PER_M = 0.075   # USD per 1M input tokens, Groq list price for openai/gpt-oss-20b (verify at groq.com/pricing)
PRICE_OUT_PER_M = 0.30   # USD per 1M output tokens (free tier is not billed; this is the cost-model estimate)

LOG_PATH = "logs/tool_calls.jsonl"
