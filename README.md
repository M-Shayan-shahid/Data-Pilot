# Data Pilot

A local-first, multi-agent CSV analyst. Upload a CSV, ask questions in plain English, generate
charts and dashboards, and clean your data — with a **Next.js** interface backed by a **FastAPI**
service and **LangGraph** agents.

> Full documentation — architecture, design system, API reference, data model, and more — lives in
> **[`PROJECT.md`](./PROJECT.md)**. This README is just the quick start.

## Stack

- **Frontend:** Next.js 16 (App Router) · React 19 · Tailwind CSS · Lucide · Plus Jakarta Sans / IBM Plex Mono
- **Backend:** FastAPI · Uvicorn · LangGraph · LangChain · Groq
- **Data:** pandas · NumPy · Matplotlib · SQLite
- **Palette:** indigo `#3A3466` · plum `#8B5E76` · teal `#3F8F8B` · amber `#D9A24A`

## Features

- **Chat** — ask questions in plain English; specialist agents answer with Markdown + charts.
- **Dashboard** — auto-generated charts, zoomable lightbox, downloadable PNGs, saved snapshots.
- **Data cleaning** — quality score, missing-value fixes, type conversions, outlier handling,
  preview before applying, and safe version history.
- **History** — reopen datasets and conversations saved to your account.
- **Accounts** — email/password sign-up, 30-day sessions, and strict per-user data isolation.
- **Polish** — toasts, skeletons, empty states, animated quality gauge, responsive sidebar + mobile nav.

## Quick start (Windows PowerShell)

```powershell
# 1. Backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Add your Groq API key
Copy-Item .env.example .env
notepad .env          # paste after GROQ_API_KEY=

# 3. Frontend deps
cd web
npm install
cd ..

# 4. Run both servers
.\run.ps1
```

Then open **<http://localhost:3000>**, create an account, and start uploading. Each account sees
only its own datasets, conversations and dashboards. API docs: **<http://127.0.0.1:8000/docs>**.

On macOS/Linux, create the venv with `python3 -m venv venv && source venv/bin/activate`, then run
the API and the web app in two terminals:

```bash
./venv/bin/python -m uvicorn api.main:app --reload --port 8000
cd web && npm run dev
```

`sales.csv` is loaded automatically for a brand-new account. Uploading your own CSV removes
the sample dataset and its record, so the workspace starts from your data.

## Deploy it for free

The whole app runs as **one Docker container** (FastAPI serves the API and the compiled
Next.js UI). See **[`DEPLOY.md`](./DEPLOY.md)** for zero-cost, no-card steps on
**Railway** or **Render** (or Vercel for the UI only).

```powershell
# quick local check of the production image
docker build -t data-pilot .
docker run --rm -p 8080:8000 --env-file .env data-pilot
# open http://localhost:8080
```

## Configuration

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `GROQ_API_KEY` | yes | — | Groq API key used by the LLM |
| `GROQ_MODEL` | no | `openai/gpt-oss-120b` | Chat model name |
| `ANALYST_DB` | no | `analyst.db` | SQLite file location |
| `CHARTS_DIR` | no | `charts` | Rendered chart PNG cache |
| `NEXT_PUBLIC_API_URL` | no | `http://127.0.0.1:8000` | API base URL (in `web/.env.local`); use `same-origin` in the Docker image |
| `SERVE_WEB` | no | off | `1` serves the exported UI from FastAPI (set by the Dockerfile) |
| `ALLOWED_ORIGINS` | no | local dev only | Extra allowed CORS origins, comma-separated (split frontend/backend deploys) |

## Project layout

```
web/                Next.js UI (primary interface)
api/                FastAPI app + shared core helpers + auth dependency
auth.py             Account creation, PBKDF2 password hashing, bearer sessions
graph.py            LangGraph workflow + memory
agents.py           LLM setup, sub-agents, supervisor, guardrails
tools.py            Sales tools (revenue, profit, forecast, charts)
tools_general.py    General-data tools + mode detection
cleaning.py         Profiling + cleaning engine
storage.py          SQLite persistence
tests/              Offline pytest suite (no API calls)
run.ps1             Start API + web together
PROJECT.md          Full handbook
```

The legacy Streamlit UI (`app.py`) is deprecated. To run it, install
`requirements-legacy.txt` and use `streamlit run app.py`. It keeps its data in a dedicated
local account, separate from browser sign-ins.

## Tests

```powershell
.\venv\Scripts\python.exe -m pytest -q
cd web; npm run build
```
