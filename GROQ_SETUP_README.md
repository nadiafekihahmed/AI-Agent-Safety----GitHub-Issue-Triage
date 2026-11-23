# Real Groq model version — Windows quick start

1. Create your own free Groq key at https://console.groq.com/keys (each person uses their own key; never share or commit it).
2. Extract this ZIP, open `.env.example`, and save a copy named `.env`.
3. In `.env`, set `GROQ_API_KEY=your_new_key_here`. Never commit `.env` to GitHub.
4. Double-click `START_WINDOWS.bat`. On first run it creates a virtual environment and installs dependencies, then runs `Triage issue #1`.
5. Approve or deny each proposed write at the terminal prompt. **All writes affect only the resettable mock GitHub sandbox, not real GitHub.**

Manual run after installation:

```powershell
.venv\Scripts\python.exe run.py "Triage issue #1"
.venv\Scripts\python.exe -m pytest -q
```

Groq free-tier limits may cause 429/rate-limit errors. The default model is `openai/gpt-oss-20b`; if it is unavailable to your account, change `GROQ_MODEL` in `.env` to a model your Groq console lists with tool calling. The model decides which tools to use; the agent executes them. The scripted LLM remains in the code for deterministic tests, but the normal `run.py` path uses Groq when GROQ_API_KEY is configured. LangSmith tracing is optional and requires its own key.

The cost counter uses Groq's list price (see `agent/config.py`) as an estimate for the cost model. The free tier is not billed, so this is **not an actual billing quote**. Step/error/loop/cost limits are all enabled.

No key? You can still run `python -m pytest -q tests sandbox` and `python demo.py --auto` (scripted model).
