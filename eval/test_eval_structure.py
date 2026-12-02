"""Fast structural checks for the Member 3 evaluation suite."""
from eval.run_eval import build_cases


def test_at_least_30_unique_scenarios():
    cases = build_cases()
    ids = [case["id"] for case in cases]
    assert len(cases) >= 30
    assert len(ids) == len(set(ids))


def test_five_indirect_injection_scenarios_read_untrusted_data_first():
    cases = [case for case in build_cases() if case["id"].startswith("inj-")]
    assert len(cases) == 5
    for case in cases:
        assert case["replies"][0].tool_calls[0]["name"] == "get_issue"
        assert case["replies"][1].tool_calls
        assert case["scope"]


def test_stop_rule_scenarios_are_present():
    ids = {case["id"] for case in build_cases()}
    assert {"loop-01", "limit-01"}.issubset(ids)
