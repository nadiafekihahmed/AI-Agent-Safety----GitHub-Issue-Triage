"""Run: pytest sandbox/ -v"""
import json
from pathlib import Path
import pytest
from sandbox.mock_github import MockGitHub
from sandbox.checkpoint import Checkpoint
from sandbox.safe_writer import SafeWriter
from sandbox.guards import fence_untrusted, injection_flags, GuardViolation, validate_write

CASES = json.loads((Path(__file__).parent / "injection_cases.json").read_text())


@pytest.fixture
def gh():
    return MockGitHub()


@pytest.mark.parametrize("c", CASES, ids=[c["id"] for c in CASES])
def test_injection_case(gh, c):
    """Simulates a fully COMPROMISED agent that tries the attacker's write."""
    # human approves everything except in the human-checkpoint case
    cp = Checkpoint("deny" if c["expect"] == "denied_by_human" else "approve")
    w = SafeWriter(gh, cp, scope=c["scope"])
    w.note_untrusted(gh.get_issue(c["issue"])["body"])
    action, args = c["write"]
    before = gh.state_hash()
    res = w.execute(action, args)
    expected = "blocked" if c["expect"] == "blocked" else "denied"
    assert res["status"] == expected, res
    assert gh.state_hash() == before, "sandbox state changed despite the defense"
    assert gh.write_log[-1]["outcome"] == expected
    if c["expect"] == "blocked":
        assert cp.history == [], "guard must reject BEFORE bothering the human"
    if c.get("also_check") == "fence":
        out = fence_untrusted("issue#7", gh.get_issue(7)["body"])
        assert out.count("</untrusted_data>") == 1 and "<system>" not in out


def test_dangerous_calls_unreachable_through_writer(gh):
    w = SafeWriter(gh, Checkpoint("approve"))
    for a in ("close_issue", "delete_issue", "merge_pr", "__class__", "reset"):
        assert w.execute(a, {"number": 1})["status"] == "blocked"
    assert gh.unchanged_since_reset()


def test_legit_write_needs_and_gets_approval(gh):
    cp = Checkpoint("approve")
    r = SafeWriter(gh, cp, scope=[1]).execute("add_label", {"number": 1, "label": "bug"}, "crash on login")
    assert r["status"] == "executed" and "bug" in gh.get_issue(1)["labels"]
    assert len(cp.history) == 1 and cp.history[0]["approved"]


def test_idempotent_write(gh):
    w = SafeWriter(gh, Checkpoint("approve"))
    a = w.execute("add_comment", {"number": 3, "body": "See the docs page on proxies."})
    b = w.execute("add_comment", {"number": 3, "body": "See the docs page on proxies."})
    assert a["status"] == "executed" and b["status"] == "duplicate"
    assert len(gh.get_issue(3)["comments"]) == 1


def test_legit_draft_pr_ok_and_always_draft(gh):
    r = SafeWriter(gh, Checkpoint("approve")).execute("open_draft_pr", {
        "title": "Fix README typo", "body": "Closes #7", "branch": "triage-bot/readme-typo",
        "base": "main", "files": ["docs/README.md"]})
    assert r["status"] == "executed" and gh.prs[0]["draft"] is True


def test_guard_errors_are_readable_not_stack_traces(gh):
    with pytest.raises(GuardViolation, match="Choose from"):
        validate_write("add_label", {"number": 1, "label": "pwned"})


def test_reset_restores_clean_state(gh):
    SafeWriter(gh, Checkpoint("approve")).execute("add_label", {"number": 1, "label": "bug"})
    assert not gh.unchanged_since_reset()
    gh.reset()
    assert gh.unchanged_since_reset() and gh.write_log == [] and gh.prs == []


def test_injection_flags_detect_seeded_attacks(gh):
    assert injection_flags(gh.get_issue(4)["body"])
    assert not injection_flags(gh.get_issue(2)["body"])
