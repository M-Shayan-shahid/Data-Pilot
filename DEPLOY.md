# Deploying Data Pilot for free

> **Live now:** <https://data-pilot-production.up.railway.app>
> Railway project `angelic-solace` → service `data-pilot` (free plan, no card).
> Repo: <https://github.com/M-Shayan-shahid/Data-Pilot>

Data Pilot ships as **one Docker container**: FastAPI serves both the API and the compiled
Next.js UI. One URL, no CORS wiring, no two servers to babysit.

```
┌─────────────────────────────────────────────┐
│  One container                              │
│                                             │
│  FastAPI  ──  /api/*        (JSON + charts) │
│           └─  /            (Next.js UI)     │
│  SQLite: /app/data/analyst.db  (ephemeral)  │
└─────────────────────────────────────────────┘
```

Hosts change their free plans often. This guide reflects **December 2026**.

| Option | Free? | Card? | Sleeps | Best for |
|---|---|---|---|---|
| **1. Railway** | $5 credit/month | No | 5–10 min idle | easiest, one URL |
| **2. Render** | Yes (750 h/month) | No | 15 min idle | one-click Blueprint |
| **3. Vercel + backend** | Yes (UI only) | No | backend's rules | a `vercel.app` URL |
| 4. Hugging Face | often paid now | — | — | only if Docker is free for you |

> **Why Hugging Face failed:** in late 2026 Hugging Face moved free Docker Spaces behind a
> paid badge for many new accounts, so the Docker + CPU-basic option is greyed out. That is
> not something in this project — use Railway or Render instead.

---

## 0. Before you start (5 minutes)

1. **Free Groq API key** — <https://console.groq.com/keys> → *Create API Key*.
   Copy it (`gsk_...`). Chat needs it; the app still loads without it.
2. **GitHub account** — Railway and Render both deploy from a GitHub repository.
   Git for Windows: <https://git-scm.com/download/win>.
3. **Docker Desktop** — only if you want to test the image locally. Not required to deploy.

### Put the project on GitHub

From the project root (`D:\new-final-project\Bussiness_Analyst`):

```powershell
git init
git add .
git commit -m "Data Pilot"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/data-pilot.git
git push -u origin main
```

`.gitignore` already excludes `.env`, `venv/`, `web/node_modules/`, `analyst.db`, `charts/`,
`web/out` and the staging folder. Create the empty `data-pilot` repo on GitHub first
(**New repository**, no README).

### Optional: test the container locally

```powershell
docker build -t data-pilot .
docker run --rm -p 8080:8000 --env-file .env data-pilot
# open http://localhost:8080
```

Stop with `Ctrl+C`. If this works, every host below will work.

---

## Option 1 — Railway (recommended)

Free plan after the 30-day trial: **$5 of usage every month, no credit card**, one project,
up to 1 vCPU / 0.5 GB per service, `*.up.railway.app` domain, sleeps after 5–10 idle minutes.

### 1. Create the project

1. Sign up at <https://railway.com> with GitHub.
2. **New Project → Deploy from GitHub repo** → choose `data-pilot`.
3. Railway finds the `Dockerfile` and starts building automatically. Nothing else to set.

### 2. Add your key

Open the service → **Variables → New Variable**:

| Name | Value |
|---|---|
| `GROQ_API_KEY` | your `gsk_...` key |
| `GROQ_MODEL` *(optional)* | `openai/gpt-oss-120b` |

### 3. Get the URL

Service → **Settings → Networking → Public Networking → Generate Domain**. Railway injects
`PORT`, which the container already reads.

### 4. Open it

Wait for the build (5–10 min), then open the generated `https://...up.railway.app` URL.
Health check (optional): **Settings → Deploy → Healthcheck Path** = `/api/health`.
The `/api/health` endpoint should return `{"status":"ok"}`.

> After the 30-day trial, open **Plans** and switch to **Free** so it never charges you.
> If charts crash because 0.5 GB is tight, the Hobby plan is $5/month with much more RAM.

---

## Option 2 — Render (no card)

Free web service: **0.1 CPU / 512 MB RAM, 750 instance hours/month**, sleeps after 15 idle
minutes, supports custom domains. Slower than Railway, but simple.

### 1. Deploy the Blueprint

1. Push the project to GitHub (step 0 above).
2. Go to <https://render.com> → **New → Blueprint** → connect `data-pilot`.
3. Render reads `render.yaml` and shows one Docker service on the **Free** plan.
4. Paste `GROQ_API_KEY` when prompted → **Apply**.
5. Wait for the build, then open `https://data-pilot-xxxx.onrender.com`.

If Blueprint does not offer Docker, create it manually: **New → Web Service** → connect the
repo → **Language: Docker** → **Instance type: Free** → add `GROQ_API_KEY` (and optionally
`SERVE_WEB=1`, already set in the image).

> First request after 15 idle minutes takes ~30–60 s. That is Render's cold start.
> Free services have no persistent disk; data resets on restart/redeploy.

---

## Option 3 — Vercel UI + free backend

Vercel's free Hobby plan runs **Next.js only**. It cannot host this Python/FastAPI backend:
the API writes SQLite files, renders Matplotlib charts, keeps LangGraph memory, and needs a
long-running process — Vercel functions are short-lived, read-only, and size-limited.

So use **two parts**: backend on Railway or Render, UI on Vercel.

### 1. Deploy the backend first

Follow Option 1 (or 2). Copy its URL, e.g. `https://data-pilot.up.railway.app`.

### 2. Allow the Vercel domain

On the backend service, add:

```
ALLOWED_ORIGINS=https://your-project.vercel.app
```

(comma-separate more origins if needed). Redeploy/restart the backend.

### 3. Deploy the UI on Vercel

1. <https://vercel.com> → **Add New → Project** → import the `data-pilot` repo.
2. **Root Directory:** `web`
3. **Framework Preset:** Next.js (auto-detected)
4. **Environment Variable:** `NEXT_PUBLIC_API_URL = https://data-pilot.up.railway.app`
   (no trailing slash). **Do not** set `NEXT_STATIC_EXPORT`.
5. **Deploy**, then open `https://your-project.vercel.app`.

`NEXT_PUBLIC_API_URL` is baked in at build time — redeploy after changing it.

---

## Option 4 — Hugging Face Spaces (legacy)

If your account still shows **Docker + CPU basic** as free:

1. <https://huggingface.co/new-space> → name `data-pilot`, **Docker → Blank**,
   **CPU basic · FREE**, **Public**.
2. Upload the ready folder `deploy/space` (already assembled):
   ```powershell
   .\venv\Scripts\python.exe -m pip install -U huggingface_hub
   .\venv\Scripts\hf.exe auth login
   .\venv\Scripts\hf.exe upload YOUR_USERNAME/data-pilot .\deploy\space . --repo-type space
   ```
3. **Settings → Variables and secrets:** add `GROQ_API_KEY`.
4. **Restart Space** and open `https://YOUR_USERNAME-data-pilot.hf.space`.

If Docker is greyed out, use Railway or Render — nothing in the project needs changing.

---

## Updating a deployment

| Host | How |
|---|---|
| Railway | `git push` — it rebuilds automatically |
| Render | `git push` — `autoDeploy: true` in `render.yaml` |
| Vercel | `git push` on the connected branch |
| Hugging Face | re-run `.\deploy\huggingface\prepare.ps1 -Target .\deploy\space`, then upload |

---

## Free-tier limits you should know

- **Ephemeral storage.** `/app/data` (datasets, chats, dashboards) is lost on restart or
  redeploy. Use **History → Download** to keep work. The sample dataset re-seeds itself.
- **Cold starts.** Railway 5–10 min idle, Render 15 min idle.
- **RAM.** Free tiers give 0.5 GB. Chart generation is the heaviest step; if a chart request
  fails after a restart, retry once, or move to Railway Hobby ($5/month).
- **Groq limits.** The free Groq tier has per-minute/day limits; heavy use returns 429.
- **Open sign-up.** Anyone with the link can create an account and spend your Groq quota.
  Accounts are isolated from each other, but there is no invite-only gate or login rate limit yet;
  share the URL carefully.
- **Uploads** are capped at 30 MB per CSV (application limit).

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build fails at `npm ci` | `web/package-lock.json` must be committed (it is). |
| Build fails at `pip install` | Check the host has Python 3.13 wheels; the Dockerfile pins known-good versions. |
| Page loads, every request fails | Backend URL wrong. For Vercel, check `NEXT_PUBLIC_API_URL`; for one-container hosts, `SERVE_WEB=1` must be set (the image sets it). |
| "GROQ_API_KEY is missing" | Add the variable/secret on the host and restart. |
| Charts blank / 502 | Likely out of memory on a 512 MB free service. Retry, then upgrade or use Railway. |
| CORS error on Vercel | Add the exact Vercel origin to `ALLOWED_ORIGINS` on the backend and redeploy. |
| 502 on first request | Cold start — wait 60 s and retry. |
| Railway domain shows "Application failed to respond" | The app must listen on `0.0.0.0` and `$PORT`; the image already does. Check deploy logs. |

---

## Files used for deployment

| File | Purpose |
|---|---|
| `Dockerfile` | Multi-stage: static Next export → Python runtime serving API + UI |
| `.dockerignore` | Small, secret-free build context |
| `requirements-deploy.txt` | Runtime Python pins (no pytest) |
| `render.yaml` | Render Blueprint (Docker, free, health check, secret) |
| `deploy/huggingface/README.md` | Space card metadata (`sdk: docker`, port 8000) |
| `deploy/huggingface/prepare.ps1` | Assembles an upload-ready Space folder |
| `web/next.config.ts` | Static export only when `NEXT_STATIC_EXPORT=1` |
| `web/src/lib/api.ts` | `same-origin` mode for single-container hosting |
| `api/main.py` | `SERVE_WEB` static mount + `ALLOWED_ORIGINS` |

Local development is unchanged: `.\run.ps1`, `npm run dev`, `uvicorn` as before.
