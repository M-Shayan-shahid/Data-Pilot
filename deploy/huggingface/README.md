---
title: Data Pilot
emoji: 🛰️
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 8000
pinned: false
license: mit
short_description: Local-first CSV analytics cockpit with AI agents
---

# Data Pilot

A local-first analytics cockpit: upload a CSV, ask questions in plain English, generate
dashboards, and clean datasets. FastAPI + LangGraph on the backend, Next.js + Tailwind on
the frontend — served together from this single container.

## Required secret

Add `GROQ_API_KEY` under **Settings → Variables and secrets** (get a free key at
<https://console.groq.com/keys>). Optionally set `GROQ_MODEL` (default
`openai/gpt-oss-120b`).

## Notes

The free Space uses ephemeral storage, so saved datasets/history reset when the Space
restarts or is rebuilt. Use **History → Download** to keep a copy of any dataset.
