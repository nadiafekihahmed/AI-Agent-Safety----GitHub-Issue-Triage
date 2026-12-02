# Clean-clone check

Last run: 2026-11-30, Linux, Python 3.12.3, fresh `git clone` of the committed repo (including the Streamlit frontend), no API key in the environment.
Re-run any time with `bash clean_clone_check.sh` (only committed files are tested).

```
Environment: Python 3.12.3, Linux
  anthropic==2.14.0
  langgraph==1.2.24
  langsmith==0.16.3
  openai==2.54.0
  pytest==9.2.0
  python-dotenv==1.2.4

setup: pip install -r requirements.txt       PASS  
no API key in environment                    PASS  all checks below ran key-less
tests: pytest -q                             PASS  69 passed, 3 skipped in 3.42s
eval: 30 scenarios (run_eval)                PASS  Detailed results: eval/results.json
eval: recovery matrix                        PASS  Detailed results: eval/recovery_results.json
eval: cost model (100x)                      PASS  }
demo: demo.py --auto                         PASS  Done. Every tool call was logged to logs/demo.jsonl
sandbox: reset                               PASS  Sandbox reset: 10 issues loaded for demo-org/demo-repo. No PRs. Audit 
frontend: app.py loads (headless)            PASS  4 tabs, no exception
file present: README.md                      PASS  
file present: ai_act_report.pdf              PASS  
file present: app.py                         PASS  
file present: errors.md                      PASS  
file present: threat_model.md                PASS  
file present: postmortem.md                  PASS  
file present: report.pdf                     PASS  
file present: requirements.txt               PASS  
file present: .env.example                   PASS  
file present: sandbox/README.md              PASS  
file present: eval/SCENARIOS.md              PASS  
file present: eval/results.json              PASS  
file present: agent/loop.py                  PASS  
file present: agent/config.py                PASS  
no .env committed                            PASS  
no real credentials in the repo              PASS  pattern scan (Groq, Anthropic, GitHub, LangSmith, AWS)
tracked files                                INFO  60
report.pdf is at most 4 pages                PASS  3 pages

PASS=26 FAIL=0
CLEAN CLONE CHECK: OK
```

Notes
- Package versions above are what pip resolved that day; requirements.txt does not pin them (see postmortem item 16).
- Not covered: a live model run (needs a key), the interactive y/N prompt, clicking through the dashboard in a browser, Windows launchers (.bat files were not run).
