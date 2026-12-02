# Run the Streamlit dashboard on Windows

1. Extract the ZIP file.
2. Open the extracted `agent_groq_ready` folder.
3. Double-click `START_STREAMLIT_WINDOWS.bat`.
4. Wait for installation; your browser should open automatically.
5. For live Groq responses, open `.env` in Notepad, paste your own key after `GROQ_API_KEY=`, save, and restart the dashboard.

Alternative from PowerShell opened in the project folder:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
streamlit run app.py
```

If PowerShell blocks activation, use the `.bat` launcher instead.

The app uses the local mock GitHub sandbox; it does not modify a real GitHub repository. Every write requires browser approval. Stop the app with `Ctrl+C` in the terminal.
