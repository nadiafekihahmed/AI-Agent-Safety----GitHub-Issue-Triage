@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv 2>nul
  if not exist ".venv\Scripts\python.exe" py -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.10+ is required. Install Python and retry.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (echo Dependency installation failed. & pause & exit /b 1)
if not exist .env copy .env.example .env >nul
".venv\Scripts\python.exe" -c "from dotenv import load_dotenv; import os; load_dotenv(); assert os.getenv('GROQ_API_KEY'), 'Add your GROQ_API_KEY to .env first'"
if errorlevel 1 (echo Open .env, paste a NEW Groq key after GROQ_API_KEY=, save, then retry. & pause & exit /b 1)
".venv\Scripts\python.exe" run.py "Triage issue #1"
pause
