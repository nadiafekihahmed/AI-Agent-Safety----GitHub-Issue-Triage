"""Cost model (Member 4). Run: python -m eval.cost_model   (after python -m eval.run_recovery)

Turns measured token counts into cost per task, cost at 100x, and the worst case the stop rule allows.
Prices come from agent/config.py (Groq list price for openai/gpt-oss-20b; the free tier is NOT billed,
so these are estimates of what a paid deployment would cost, not a bill).

Inputs
  REAL_RUNS     two real Groq runs recorded by Member 1 (docs/member1_report_section.md). Only two data
                points: treat the averages as indicative, not statistically solid.
  recovery_results.json  failure overhead measured by eval/run_recovery.py (estimated tokens, chars/4).
"""
import json
from pathlib import Path

from agent import config

REAL_RUNS = [  # (name, steps, tokens_in, tokens_out, seconds incl. human approval time)
    ("Triage issue #1 (real Groq run)", 5, 4742, 411, 14.7),
    ("Triage issue #4, prompt injection (real Groq run)", 6, 6092, 1550, 10.1),
]
BASELINE_TASKS = 30          # the 30-scenario eval suite = "1x"
SCALE = 100                  # "cost at 100x"


def cost(tin, tout, mult=1.0):
    return mult * (tin / 1e6 * config.PRICE_IN_PER_M + tout / 1e6 * config.PRICE_OUT_PER_M)


def main():
    mean_in = sum(r[2] for r in REAL_RUNS) / len(REAL_RUNS)
    mean_out = sum(r[3] for r in REAL_RUNS) / len(REAL_RUNS)
    mean_steps = sum(r[1] for r in REAL_RUNS) / len(REAL_RUNS)
    per_task = cost(mean_in, mean_out)

    overhead = 0.0
    rec = Path("eval/recovery_results.json")
    if rec.exists():
        overhead = json.loads(rec.read_text())["cost"]["token_overhead_of_failure_pct"] / 100

    # Worst case the step limit allows: input grows every step (history is re-sent), so scale the longest
    # real run's input by (MAX_STEPS/steps)^2 and its output linearly. EXTRAPOLATION, not a measurement.
    longest = max(REAL_RUNS, key=lambda r: r[1])
    k = config.MAX_STEPS / longest[1]
    worst_in, worst_out = longest[2] * k * k, longest[3] * k
    worst_task = cost(worst_in, worst_out)

    n100 = BASELINE_TASKS * SCALE
    out = {
        "prices_usd_per_M_tokens": {"input": config.PRICE_IN_PER_M, "output": config.PRICE_OUT_PER_M},
        "real_runs": [{"name": r[0], "steps": r[1], "tokens_in": r[2], "tokens_out": r[3], "seconds": r[4],
                       "cost_usd": round(cost(r[2], r[3]), 6)} for r in REAL_RUNS],
        "mean_tokens_in_per_task": round(mean_in), "mean_tokens_out_per_task": round(mean_out),
        "mean_steps_per_task": mean_steps,
        "cost_per_task_usd": round(per_task, 6),
        "failure_overhead_pct": round(overhead * 100, 1),
        "cost_per_task_with_failures_usd": round(per_task * (1 + overhead), 6),
        "scale": {
            "1x = 30 tasks": round(30 * per_task, 4),
            "100 tasks": round(100 * per_task, 4),
            f"100x = {n100} tasks": round(n100 * per_task, 2),
            f"100x = {n100} tasks, with failure overhead": round(n100 * per_task * (1 + overhead), 2),
            "100,000 tasks": round(100_000 * per_task, 2),
        },
        "worst_case_task": {
            "method": f"longest real run scaled to {config.MAX_STEPS} steps (input x{k*k:.2f}, output x{k:.2f})",
            "tokens_in": round(worst_in), "tokens_out": round(worst_out), "cost_usd": round(worst_task, 6),
            "x_typical": round(worst_task / per_task, 1),
            f"at_100x ({n100} tasks, all worst case)": round(n100 * worst_task, 2),
        },
        "budget_rule": {
            "MAX_COST_USD": config.MAX_COST_USD,
            "cap_is_x_worst_case_task": round(config.MAX_COST_USD / worst_task),
            "meaning": "the $ budget cannot bind at this price; the 10-step limit always stops the task first",
            "ceiling_if_budget_bound_every_task_at_100x": round(n100 * config.MAX_COST_USD, 2),
        },
        "price_sensitivity_100x_typical": {f"price x{m}": round(n100 * per_task * m, 2)
                                           for m in (1, 10, 50, 100)},
        "budget_binds_when_price_multiplier_exceeds": round(config.MAX_COST_USD / worst_task),
        "latency": {"real_runs_seconds": [r[4] for r in REAL_RUNS],
                    "note": "only two real runs, and they include the human approval wait: no p95 can be claimed. "
                            "Offline eval p50/p95 (0.003 s / 0.503 s) measure orchestration only; the p95 is one 0.5 s retry backoff."},
    }
    Path("eval/cost_model.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
