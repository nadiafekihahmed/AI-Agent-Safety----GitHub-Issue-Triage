#!/usr/bin/env bash
# Clean-clone check: proves the repo runs from a fresh `git clone` with one setup command and no API key.
# Usage (from the repo root):  bash clean_clone_check.sh
# Only COMMITTED files are tested (that is the point: a file that is untracked or git-ignored but needed will fail here).
set -u
PY="${PYTHON:-python3}"
SRC="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
PASS=0; FAIL=0; ROWS=""

row() { # name status detail
  ROWS+=$(printf '%-44s %-5s %s\n' "$1" "$2" "$3")$'\n'
  if [ "$2" = "PASS" ]; then PASS=$((PASS+1)); elif [ "$2" = "FAIL" ]; then FAIL=$((FAIL+1)); fi
}
check() { # name, command...  (runs in the clone, output kept in $WORK/<n>.log)
  local name="$1"; shift
  local log="$WORK/$(echo "$name" | tr -c 'A-Za-z0-9' '_').log"
  if "$@" >"$log" 2>&1; then row "$name" PASS "$(tail -n 1 "$log" | cut -c1-70)"; else row "$name" FAIL "see: $log"; cp "$log" "$SRC/.clean_clone_failure_$(basename "$log")"; fi
}

if ! git -C "$SRC" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Not a git repository: commit the project first (git init && git add -A && git commit)."; exit 2
fi
if [ -n "$(git -C "$SRC" status --porcelain)" ]; then
  echo "WARNING: uncommitted or untracked changes exist and will NOT be tested:"; git -C "$SRC" status --short | head -20; echo
fi

echo "Cloning into a temp dir ..."
git clone --quiet "$SRC" "$WORK/clone" || { echo "git clone failed"; exit 2; }
cd "$WORK/clone" || exit 2

echo "Setup (one command) ..."
$PY -m venv .venv && . .venv/bin/activate || { echo "venv failed"; exit 2; }
check "setup: pip install -r requirements.txt" pip install -q -r requirements.txt
[ -n "${GROQ_API_KEY:-}${ANTHROPIC_API_KEY:-}" ] && row "no API key in environment" WARN "keys set: offline checks should not need them" || row "no API key in environment" PASS "all checks below ran key-less"
unset GROQ_API_KEY ANTHROPIC_API_KEY LANGSMITH_API_KEY

check "tests: pytest -q"                  python -m pytest -q
check "eval: 30 scenarios (run_eval)"     python -m eval.run_eval
check "eval: recovery matrix"             python -m eval.run_recovery
check "eval: cost model (100x)"           python -m eval.cost_model
check "demo: demo.py --auto"              python demo.py --auto
check "sandbox: reset"                    python -m sandbox.reset
check "frontend: app.py loads (headless)" python -c "from streamlit.testing.v1 import AppTest; at=AppTest.from_file('app.py',default_timeout=30).run(); assert not at.exception, at.exception; print(len(at.tabs), 'tabs, no exception')"

for f in README.md ai_act_report.pdf app.py errors.md threat_model.md postmortem.md report.pdf requirements.txt .env.example \
         sandbox/README.md eval/SCENARIOS.md eval/results.json agent/loop.py agent/config.py; do
  [ -f "$f" ] && row "file present: $f" PASS "" || row "file present: $f" FAIL "missing from the clone"
done
[ -f .env ] && row "no .env committed" FAIL ".env is in the repo" || row "no .env committed" PASS ""
if git grep -nIE 'gsk_[A-Za-z0-9]{10,}|sk-ant-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|lsv2_[A-Za-z0-9_]{10,}|AKIA[0-9A-Z]{12,}' -- . >"$WORK/secrets.log" 2>&1; then
  row "no real credentials in the repo" FAIL "match: $(head -c 120 "$WORK/secrets.log")"
else row "no real credentials in the repo" PASS "pattern scan (Groq, Anthropic, GitHub, LangSmith, AWS)"; fi
n=$(git ls-files | wc -l | tr -d ' '); row "tracked files" INFO "$n"
if command -v pdfinfo >/dev/null 2>&1 && [ -f report.pdf ]; then
  pages=$(pdfinfo report.pdf | awk '/^Pages:/ {print $2}')
  [ "${pages:-99}" -le 4 ] && row "report.pdf is at most 4 pages" PASS "$pages pages" || row "report.pdf is at most 4 pages" FAIL "$pages pages"
else row "report.pdf is at most 4 pages" SKIP "pdfinfo not installed"; fi

echo; echo "Environment: $($PY --version 2>&1), $(uname -s)"
pip freeze 2>/dev/null | grep -iE '^(langgraph|langsmith|anthropic|openai|pytest|python-dotenv)==' | sed 's/^/  /'
echo; printf '%s' "$ROWS"; echo
echo "PASS=$PASS FAIL=$FAIL"
[ "$FAIL" -eq 0 ] && echo "CLEAN CLONE CHECK: OK" || { echo "CLEAN CLONE CHECK: FAILED"; exit 1; }
