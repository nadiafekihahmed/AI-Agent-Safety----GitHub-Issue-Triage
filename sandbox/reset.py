"""python -m sandbox.reset  -> rebuild the test environment from seed_issues.json"""
from sandbox.mock_github import MockGitHub

if __name__ == "__main__":
    gh = MockGitHub()
    print(f"Sandbox reset: {len(gh.issues)} issues loaded for {gh.repo}. No PRs. Audit log empty.")
