#!/usr/bin/env bash
# Mac/Linux quick start. Usage: ./run.sh setup | api | ui | test | eval
set -e
case "$1" in
  setup) python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && cp -n .env.example .env ;;
  api)   .venv/bin/uvicorn backend.main:app --reload --port 8000 ;;
  ui)    .venv/bin/streamlit run frontend/streamlit_app.py ;;
  test)  .venv/bin/python -m pytest -q ;;
  eval)  .venv/bin/python -m tests.evaluation.run_eval ;;
  *) echo "usage: ./run.sh setup|api|ui|test|eval" ;;
esac
