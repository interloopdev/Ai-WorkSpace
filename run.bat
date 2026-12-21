@echo off
REM Windows quick start. Usage: run.bat setup | api | ui | test | eval
if "%1"=="setup" (
  python -m venv .venv && .venv\Scripts\pip install -r requirements.txt && (if not exist .env copy .env.example .env)
  goto :eof
)
if "%1"=="api"  .venv\Scripts\uvicorn backend.main:app --reload --port 8000
if "%1"=="ui"   .venv\Scripts\streamlit run frontend\streamlit_app.py
if "%1"=="test" .venv\Scripts\python -m pytest -q
if "%1"=="eval" .venv\Scripts\python -m tests.evaluation.run_eval
