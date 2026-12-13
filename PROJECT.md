# Data Pilot — Project Handbook

> A local-first analytics cockpit: upload a CSV, ask questions in plain English, generate
> dashboards, and clean datasets — powered by **LangGraph + FastAPI** on the backend and a
> **Next.js 16 / React 19 / Tailwind** frontend, redesigned around a light "Sans UI"
> system — indigo `#3A3466`, plum `#8B5E76`, white cards on a cool grey canvas.

This single document is the source of truth for the project: what it does, how it is built,
how to run it, the design system, the API, the data model, and migration notes. The older
`README.md` is a short quick-start that points here.

---

## Table of contents

1. [Overview](#1-overview)
2. [Feature highlights](#2-feature-highlights)
3. [Tech stack](#3-tech-stack)
4. [Architecture](#4-architecture)
5. [The interface (UI/UX guide)](#5-the-interface-uiux-guide)
6. [Design system](#6-design-system)
7. [Project structure](#7-project-structure)
8. [Quick start](#8-quick-start)
9. [Running the app](#9-running-the-app)
10. [Configuration](#10-configuration)
11. [API reference](#11-api-reference)
12. [Data model](#12-data-model)
13. [Chat request flow](#13-chat-request-flow)
14. [Cleaning and versions](#14-cleaning-and-versions)
15. [Privacy and security](#15-privacy-and-security)
16. [Testing](#16-testing)
17. [Troubleshooting](#17-troubleshooting)
18. [Known limitations and roadmap](#18-known-limitations-and-roadmap)
19. [Migrating off Streamlit](#19-migrating-off-streamlit)
20. [Deployment](#20-deployment)
21. [Changelog](#21-changelog)

---

## 1. Overview

**Data Pilot** is a multi-agent CSV analyst. You load a dataset, and a supervisor agent
routes each question to specialist sub-agents (revenue, profit, forecasting — or overview,
comparison, and visualization for general data). Their answers are combined into one reply and
saved locally.

Everything runs on your machine:

- **No cloud storage.** The SQLite database, chart PNGs, and dataset CSVs live in the project folder.
- **Local-first UI.** The Next.js app talks only to the FastAPI server on `127.0.0.1:8000`.
- **One LLM call provider.** Chat reasoning uses Groq (a `GROQ_API_KEY` is required).

The product is built around four workspaces:

| Workspace | What you do there |
|---|---|
| **Chat** | Ask questions in plain English; get written answers + charts. |
| **Dashboard** | Auto-generated charts, zoomable, savable as snapshots. |
| **Data cleaning** | Profile quality, fix missing values/duplicates/outliers, save versions. |
| **History** | Reopen datasets and conversations saved on this machine. |

---

## 2. Feature highlights

**Analyst**
- Auto-detects the data type: **sales** (`date`, `product`, `quantity`, `unit_price`, …) or **general**.
- Supervisor routing to specialist sub-agents, with bounded tool-loops and guardrails.
- Off-topic questions are declined; question length is capped; tool steps are capped (`MAX_TOOL_STEPS = 4`).
- Answers are returned as Markdown and rendered with tables, lists, and inline charts.

**Charts & dashboards**
- Matplotlib PNG charts, saved per conversation and shown inline.
- A dashboard view builds a fixed sales set or infers charts from general-data column types.
- **Click any chart to open a full-screen lightbox**; download individual PNGs.
- Save the current chart set as a named **dashboard snapshot**.

**Cleaning**
- A quality score (0–100), issue count, duplicate rows, and per-column report.
- Toggles for trimming whitespace, standardizing blanks, and removing duplicate rows.
- Per-column missing-value actions (leave, drop, zero, mean, median, mode, unknown, custom).
- Type conversions (text / number / date-time) and IQR outlier handling (cap or remove).
- Preview changes before applying; apply saves a **new dataset version** without overwriting the original.
- Reset to the original, save a copy, or download the cleaned CSV.

**Workspace**
- Toast notifications, loading skeletons, empty states, and responsive layout.
- Mobile bottom navigation; desktop sidebar with active-dataset context.
- Local history of datasets, conversations, and dashboards.

---

## 3. Tech stack

| Layer | Technology | Version | Role |
|---|---|---|---|
| Frontend | [Next.js](https://nextjs.org) (App Router) | `16.5.1` | UI, routing, build |
| Frontend | [React](https://react.dev) | `19.3.1` | Components and state |
| Frontend | [Tailwind CSS](https://tailwindcss.com) | `3.4.19` | Design tokens + styling |
| Frontend | [Lucide React](https://lucide.dev) | `1.89.0` | Icon set |
| Frontend | [react-markdown](https://github.com/remarkjs/react-markdown) | `^10.1.0` | Rendering answers |
| Frontend | `next/font` (Plus Jakarta Sans, IBM Plex Mono) | — | Typography |
| Backend | [FastAPI](https://fastapi.tiangolo.com) | `0.166.0` | HTTP API |
| Backend | [Uvicorn](https://www.uvicorn.org) | `0.55.0` | ASGI server |
| Backend | [LangGraph](https://langchain-ai.github.io/langgraph/) | `1.2.25` | Agent workflow + memory |
| Backend | [LangChain](https://python.langchain.com) / `langchain-groq` | `1.9.1` / `1.2.1` | LLM plumbing |
| Backend | [Groq](https://groq.com) | `1.7.0` | Chat model provider |
| Backend | [pandas](https://pandas.pydata.org) / [NumPy](https://numpy.org) | `3.1.2` / `2.5.5` | Data processing |
| Backend | [Matplotlib](https://matplotlib.org) | `3.11.2` | Chart rendering |
| Backend | [Pydantic](https://docs.pydantic.dev) | `2.14.4` | Request/response models |
| Storage | SQLite (stdlib `sqlite3`) | — | Local persistence |
| Tests | [pytest](https://pytest.org) | `9.2.0` | Offline test suite |

> The legacy Streamlit interface (`app.py`) is still present but **deprecated**. The default
> `requirements.txt` no longer installs Streamlit. See [section 19](#19-migrating-off-streamlit).

---

## 4. Architecture

![High-level architecture and workflow](docs/architecture.svg)

*Standalone vector: [`docs/architecture.svg`](docs/architecture.svg) — open it in any browser.*

```mermaid
flowchart TD
    U["User / Browser"] --> W["Next.js 16 UI<br/>Chat · Dashboard · Data cleaning · History"]
    W -->|REST JSON + multipart| A["FastAPI — api/main.py"]
    A --> C["api/core.py<br/>cache · dataset frames · payloads"]
    A --> L["LangGraph — graph.py · agents.py"]
    A --> T["Analysis tools — tools.py · tools_general.py"]
    A --> D["Cleaning engine — cleaning.py"]
    L -->|prompts / tool calls| G["Groq API<br/>chat model"]
    L --> T
    C --> S[("Local storage<br/>analyst.db · charts/ · uploaded CSVs")]
    T --> S
    D --> S
```

**Request workflow**

1. **Upload** — the browser posts a CSV; `api/main.py` stores the raw file in `analyst.db` and
   `api/core.py` detects the mode (sales vs. general) and profiles the columns.
2. **Ask / clean / visualise** — the UI calls `/api/chat`, `/api/cleaning/*`, or `/api/dashboard`.
3. **Reason** — `graph.py` runs intake → supervisor → the mode's subagents in parallel. Each
   subagent calls the Groq model and the pandas/Matplotlib tools, capped at `MAX_TOOL_STEPS`.
4. **Combine & finish** — answers merge into one response; charts become PNGs in `charts/`;
   the turn is saved to SQLite and LangGraph `MemorySaver`.
5. **Return** — FastAPI sends JSON/multipart back to Next.js, which renders the answer, charts,
   or the new dataset version.

**Why this split?** The agent/data logic is pure Python and was reused unchanged. FastAPI is a
thin JSON/multipart layer over it, and Next.js owns presentation. That keeps the heavy lifting
in one place and lets the UI be rebuilt without touching the analysis engine.

---

## 5. The interface (UI/UX guide)

The UI is a calm, light "analytics cockpit": a cool grey canvas, white panels, deep indigo ink,
and plum / teal / amber accents. Charts are rendered on white so they sit flush inside their cards.
Motion is restrained and purposeful — reveals on load, hovers on cards, a gentle lightbox, and
animated typing dots.

### 5.1 App shell

- **Sidebar (desktop, `lg+`)** — brand mark, four-workspace navigation with hints, an active
  dataset card with a mini quality ring, a scrollable saved-dataset list, and a local-first footer.
- **Header** — dataset subtitle + view title, upload control, data-type selector, sample loader.
- **KPI strip** — four cards with contextual icons, large mono values, and hover lift.
- **Mobile** — the sidebar collapses into a fixed bottom tab bar; the header keeps a compact logo.

### 5.2 Chat

- Message bubbles with role avatars (gradient sparkle for the analyst, slate for you).
- Assistant answers render Markdown and can be **copied** with one click.
- Inline charts are clickable → open the **lightbox**.
- A three-dot **typing indicator** while the agents work.
- Auto-growing composer; **Enter** to send, **Shift+Enter** for a newline.
- Right rail: suggested questions, and a dataset context card with a quality ring and stats.

### 5.3 Dashboard

- Auto-generated chart cards with hover zoom; each opens the lightbox or downloads a PNG.
- Save a snapshot with a name; saved snapshots show preview thumbnails and can be deleted.
- Skeleton grid while charts are being built.

### 5.4 Data cleaning

- A circular **quality gauge** with a plain-language verdict ("Healthy" / "Needs attention").
- Three **toggle switches** for the common fixes, then per-column missing-value controls,
  type conversions, a **rename-columns** grid, and outlier chips.
- **Preview** shows before/after metrics and the transformed rows before you commit.
- **Column report** table documents each column's issue and suggested action.
- Apply saves a new version; reset restores the original; download exports the cleaned CSV.

### 5.5 History

- Tabbed **Datasets / Conversations** with live counts and animated tab content.
- Rows show metadata (rows, mode, timestamps) and quick **Open** / **Delete** actions.
- Deleting a dataset cascades to its derived versions, conversations, and dashboards.

### 5.6 Feedback & states

- **Toasts** stack top-right for success/error/info, auto-dismiss after ~5s.
- **Skeletons** for boot and dashboards; **busy pill** for long actions.
- **Empty states** guide first use (upload or sample).
- `prefers-reduced-motion` disables animations for accessibility.

---

## 6. Design system

### 6.1 Palette

A light, airy data-science system (indigo primary, plum secondary, pastel tints):

| Token | Hex | Usage |
|---|---|---|
| `ink` | `#F4F5F7` | Page canvas |
| `inkDeep` | `#EDEFF2` | App background wash |
| `surface` | `#FFFFFF` | Panels / cards |
| `panel` | `#F1F2F4` | Raised surfaces, active nav |
| `panelHover` | `#E6E8EC` | Hover states |
| `accent` | `#3A3466` | Primary indigo — buttons, brand, user bubbles |
| `accentSoft` | `#2B2651` | Deep indigo text, links |
| `plum` | `#8B5E76` | Secondary accent, eyebrows, mode labels |
| `iris` / `sand` / `sky` / `butter` | `#B4BFD6` / `#E9E1DA` / `#DDF0F7` / `#F8F1D5` | KPI and chip tints |
| `mist` | `#191825` | Primary text, headings |
| `muted` | `#6C6C7E` | Secondary text, labels |
| `line` | `#DEE1E6` | Borders |
| `lineSoft` | `#EDEFF3` | Subtle dividers |
| `success` | `#2F7F5F` | Positive deltas |
| `warning` | `#A2721A` | Warnings / issues |
| `danger` | `#B2443C` | Errors / destructive actions |

Accent gradient: `linear-gradient(135deg, #3A3466 0%, #6A62A8 100%)`.
Background: flat `#F4F5F7` with faint indigo/plum radial tints at the corners.

Charts use a matching palette — indigo `#3A3466`, plum `#8B5E76`, teal `#3F8F8B`, amber
`#D9A24A`, periwinkle `#5C6DB5`, terracotta `#B5635A`, violet `#7D6FA6`, sage `#4F7A5A` —
on a **white** figure background so PNGs blend into the dashboard cards.

### 6.2 Typography

| Role | Family | Where |
|---|---|---|
| Display + Sans | **Plus Jakarta Sans** (`--font-sans`) | Headings, body, navigation, controls |
| Mono | **IBM Plex Mono** (`--font-mono`) | KPI values, metrics, timestamps |

All are loaded with `next/font/google` in `web/src/app/layout.tsx` (self-hosted at build,
no runtime font requests). Rendered through CSS variables set on `<html>`.

### 6.3 Motion

Defined in `web/tailwind.config.ts`:

| Animation | Use |
|---|---|
| `animate-fade-up` | View and content reveals |
| `animate-fade-in` | Overlays, busy pill |
| `animate-scale-in` | Modals / lightbox |
| `animate-slide-in-right` | Toasts |
| `animate-shimmer` | Skeleton loaders |
| `animate-float` | Landing mark |
| `animate-typing-bounce` | Chat typing dots |

The `.stagger` helper cascades `fade-up` across KPI and chart grids.

### 6.4 Component classes

Defined in `web/src/app/globals.css` (`@layer components`) and used across the app:

- **Surfaces:** `.panel`, `.panel-muted`, `.glass`, `.stat-tile`
- **Buttons:** `.btn`, `.btn-primary` (gradient), `.btn-secondary`, `.btn-ghost`, `.btn-danger`
- **Forms:** `.input`, `.label`
- **Data:** `.kpi-value`, `.chip`, `.skeleton`
- **Navigation:** `.nav-item`, `.nav-item-active`
- **Interaction:** `.card-hover` (lift + glow)
- **Markdown:** `.markdown-body` (tables, code, headings)

### 6.5 Reusable components

| Component | File | Purpose |
|---|---|---|
| `ChatView` | `web/src/components/ChatView.tsx` | Conversation, composer, suggestions |
| `DashboardView` | `web/src/components/DashboardView.tsx` | Chart grid, snapshots |
| `CleaningView` | `web/src/components/CleaningView.tsx` | Cleaning controls, preview, report |
| `HistoryView` | `web/src/components/HistoryView.tsx` | Tabbed saved work |
| `EmptyState` | `web/src/components/EmptyState.tsx` | First-run landing |
| `ToastStack` | `web/src/components/Toast.tsx` | Toast notifications |
| `ChartLightbox` | `web/src/components/ChartLightbox.tsx` | Full-screen chart + download |
| `QualityRing` | `web/src/components/QualityRing.tsx` | Animated circular gauge |

### 6.6 Responsive rules

- Sidebar: visible at `lg` and up; bottom nav below.
- KPI grid: `1 → 2 → 4` columns.
- Chat: single column, then `content + 330px` rail at `xl`.
- Dashboard charts: `1 → 2` columns at `xl`.
- Cleaning: stacked, then `340px + content` at `xl`.

---

## 7. Project structure

```
Bussiness_Analyst/
├─ api/
│  ├─ __init__.py
│  ├─ core.py            # caches, JSON-safe payloads, dataset metadata
│  ├─ main.py            # FastAPI app + routes
│  └─ security.py        # bearer-token dependency (require_user)
├─ web/                  # Next.js frontend (primary UI)
│  ├─ src/
│  │  ├─ app/
│  │  │  ├─ globals.css  # design tokens, component classes, markdown
│  │  │  ├─ layout.tsx   # fonts, metadata, viewport
│  │  │  ├─ page.tsx     # app shell + state orchestration (auth-gated)
│  │  │  └─ login/       # standalone /login route
│  │  ├─ components/     # Auth, Chat, Dashboard, Cleaning, History, UI helpers
│  │  └─ lib/
│  │     ├─ api.ts       # typed fetch client for FastAPI
│  │     ├─ auth.ts      # token + cached-user helpers for localStorage
│  │     └─ types.ts     # shared TypeScript types
│  ├─ package.json
│  ├─ tailwind.config.ts # palette, fonts, shadows, animations
│  └─ next.config.ts
├─ tests/                # offline pytest suite (never calls the LLM)
├─ app.py                # legacy Streamlit UI (deprecated)
├─ auth.py               # password hashing + bearer sessions
├─ graph.py              # LangGraph workflow + memory
├─ agents.py             # LLM setup, sub-agents, supervisor, guardrails
├─ tools.py              # sales tools (revenue, profit, forecast, charts)
├─ tools_general.py      # general-data tools + mode detection
├─ cleaning.py           # profiling + cleaning engine
├─ storage.py            # SQLite schema + persistence
├─ generate_data.py      # sample sales.csv generator
├─ sales.csv             # bundled sample dataset
├─ run.ps1               # start API + web together
├─ Dockerfile            # single-container image: API + static Next export
├─ .dockerignore
├─ requirements.txt      # backend dependencies (no Streamlit)
├─ requirements-deploy.txt  # runtime pins for the container
├─ requirements-legacy.txt
├─ render.yaml           # Render Blueprint (free Docker service)
├─ DEPLOY.md             # free deployment guide
├─ deploy/huggingface/   # Space metadata + upload folder assembler
├─ .env.example
└─ PROJECT.md            # ← this document
```

---

## 8. Quick start

### Prerequisites

- **Python 3.11+** (tested on 3.15)
- **Node.js 20+** (tested on 26)
- A free **Groq API key** — <https://console.groq.com/keys>

### Windows PowerShell

```powershell
# 1. Backend environment
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Secrets
Copy-Item .env.example .env
notepad .env            # paste the key after GROQ_API_KEY=

# 3. Frontend dependencies
cd web
npm install
cd ..

# 4. Run both servers
.\run.ps1
```

Then open **<http://localhost:3000>**. The API docs are at **<http://127.0.0.1:8000/docs>**.

### macOS / Linux

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then edit GROQ_API_KEY

cd web && npm install && cd ..

# two terminals:
./venv/bin/python -m uvicorn api.main:app --reload --port 8000
cd web && npm run dev
```

---

## 9. Running the app

| Command | What it does |
|---|---|
| `.\run.ps1` | Opens the API in a new window and runs `npm run dev`. |
| `python -m uvicorn api.main:app --reload --port 8000` | API only (auto-reload). |
| `cd web; npm run dev` | Frontend only (hot reload). |
| `cd web; npm run build` | Production build + type check. |
| `cd web; npm start` | Serve the production build. |
| `python -m pytest -q` | Offline backend tests. |

The frontend reads the API base URL from `web/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

The API allows CORS from `http://localhost:3000` and `http://127.0.0.1:3000` by default;
add deployed frontend origins with `ALLOWED_ORIGINS` (see §10).

---

## 10. Configuration

| Variable | File | Required | Default | Meaning |
|---|---|---|---|---|
| `GROQ_API_KEY` | `.env` | **yes** | — | Groq API key for the LLM |
| `GROQ_MODEL` | `.env` | no | `openai/gpt-oss-120b` | Chat model name |
| `ANALYST_DB` | `.env` | no | `./analyst.db` | SQLite file location (`/app/data/analyst.db` in the container) |
| `CHARTS_DIR` | environment | no | `./charts` | Rendered chart PNG cache (`/app/data/charts` in the container) |
| `NEXT_PUBLIC_API_URL` | `web/.env.local` | no | `http://127.0.0.1:8000` | API base URL (`same-origin` in the container) |
| `SERVE_WEB` | environment | no | off | `1` makes FastAPI serve the exported UI from `web/out` |
| `ALLOWED_ORIGINS` | environment | no | local dev only | Extra CORS origins, comma-separated |

---

## 11. API reference

Base URL: `http://127.0.0.1:8000`. Interactive docs: `/docs`.

Every route except `/api/health` and `/api/auth/{signup,login}` requires
`Authorization: Bearer <token>`. Tokens are issued by signup/login and expire after 30 days.
All dataset, conversation and dashboard queries are scoped to the token's user.

### Authentication

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/auth/signup` | `{ email, name, password }` → `{ token, user }` |
| `POST` | `/api/auth/login` | `{ email, password }` → `{ token, user }` |
| `POST` | `/api/auth/logout` | Revoke the current bearer token → `{ ok: true }` |
| `GET` | `/api/auth/me` | Current account → `{ user }` |

### System

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Liveness check → `{ ok: true }` |

### Datasets

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/bootstrap` | First run only: seed the sample when the account has no datasets; return dataset list + `sample_id` |
| `GET` | `/api/datasets` | List saved datasets |
| `POST` | `/api/datasets` | Upload CSV (`multipart`: `file`, `name`, `mode`, `mapping?`) |
| `GET` | `/api/datasets/{id}` | Full dataset detail (KPI, profile, preview, suggestions, versions) |
| `POST` | `/api/datasets/sample` | Load the bundled sample and return its detail |
| `GET` | `/api/datasets/{id}/download` | Download the stored CSV |
| `DELETE` | `/api/datasets/{id}` | Delete dataset + derived versions/chats/dashboards |

Uploading a CSV also removes the bundled sample record for that account, including any
cleaned versions, conversations and dashboards derived from it. `/api/bootstrap` only seeds
the sample for an account that still has no datasets, so it does not come back after an upload.

### Cleaning

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/cleaning/preview` | Apply config in memory; return before/after + preview rows |
| `POST` | `/api/cleaning/apply` | Apply + save a new version; optionally repoint a conversation |
| `POST` | `/api/cleaning/save-copy` | Apply + save as an independent copy |
| `POST` | `/api/cleaning/reset` | Return the original version for a dataset |
| `POST` | `/api/cleaning/download` | Download the cleaned CSV |

### Dashboards

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/dashboard/{dataset_id}?theme=dark\|light` | Build (or cached) chart set |
| `GET` | `/api/dashboards` | List saved snapshots with chart data URLs |
| `POST` | `/api/dashboards` | Save a snapshot (`dataset_id`, `name`, `charts`) |
| `DELETE` | `/api/dashboards/{id}` | Delete a snapshot |

### Conversations & chat

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/conversations` | List conversations |
| `GET` | `/api/conversations/{id}` | Conversation + messages |
| `DELETE` | `/api/conversations/{id}` | Delete a conversation |
| `POST` | `/api/chat` | `{ dataset_id, thread_id, conversation_id, question }` → answer, agents, charts |

**Typical chat request**

```json
{
  "dataset_id": 3,
  "thread_id": "web-1733820000000-ab12cd",
  "conversation_id": null,
  "question": "What are my top 5 products by revenue?"
}
```

**Response**

```json
{
  "conversation_id": 12,
  "answer": "Your top product is …",
  "agents": ["sales_agent"],
  "charts": [{ "name": "top_products.png", "data_url": "data:image/png;base64,…" }]
}
```

---

## 12. Data model

SQLite, one file (`analyst.db` by default). WAL mode; foreign keys cascade deletes.
Schema defined in `storage.py`.

| Table | Purpose | Key columns |
|---|---|---|
| `users` | One row per account | `id`, `email` (unique), `name`, `password_hash`, `created_at` |
| `sessions` | Bearer tokens for signed-in browsers | `token` (PK), `user_id`, `created_at`, `expires_at` |
| `datasets` | Uploaded + cleaned CSVs | `id`, `user_id`, `name`, `mode`, `mapping`, `n_rows`, `fingerprint` (unique per user), `parent_id`, `label`, `cleaning_config`, `csv` (BLOB), `created_at`, `last_used` |
| `conversations` | One chat thread | `id`, `user_id`, `dataset_id`, `title`, `created_at`, `updated_at` |
| `messages` | Turns in a chat | `id`, `conversation_id`, `role`, `content`, `agents`, `created_at` |
| `message_charts` | Images attached to a message | `id`, `message_id`, `position`, `image` (BLOB) |
| `dashboards` | Saved snapshots | `id`, `user_id`, `dataset_id`, `name`, `created_at` |
| `dashboard_charts` | Images in a snapshot | `id`, `dashboard_id`, `position`, `title`, `image` (BLOB) |

**Ownership:** every storage function takes a `user_id`; lookups, lists, deletes and version
chains are filtered by it, so guessing another user's id returns "not found". The dedupe
fingerprint includes the user id, so two accounts can upload the same file independently.
Data created before accounts existed is kept with `user_id = NULL` during migration and
adopted by the **first** account that signs up, so upgrading a single-user install keeps its
history. Every later sign-up starts with an empty workspace.

**Versioning:** a cleaned dataset is a new `datasets` row whose `parent_id` points at its source.
The root of a version chain has `parent_id = NULL`. Deleting a dataset cascades to its versions
(`ON DELETE SET NULL` on `parent_id`) and to its conversations and dashboards (`ON DELETE CASCADE`).

---

## 13. Chat request flow

```
question
  └─ intake            (guardrail: length, off-topic)
       └─ supervisor   (route, or decline)
            ├─ sales_agent / profit_agent / forecast_agent     (sales data)
            └─ overview_agent / compare_agent / visual_agent   (general data)
                 └─ tools (pandas + matplotlib), capped at MAX_TOOL_STEPS
       └─ combine answers → finish (save turn to memory)
```

- Each sub-agent may call tools several times; the loop is capped at `MAX_TOOL_STEPS = 4`,
  then one final tool-less LLM call guarantees a written answer.
- LangGraph `MemorySaver` holds the in-process thread; `storage.py` is the durable long-term
  memory. On reopening a conversation, messages are replayed into the graph
  (`restore_memory`).
- `api/core.py` caches DataFrames by dataset id and graphs by `thread_id` to avoid rebuilding
  on every turn. Both caches are invalidated when a dataset changes or a thread is reset.

---

## 14. Cleaning and versions

Applying cleaning in the UI **never overwrites the original file**. The flow:

1. `POST /api/cleaning/preview` runs the config on an in-memory copy and returns diffs.
2. `POST /api/cleaning/apply` saves the cleaned frame as a new `datasets` row (`parent_id` = source),
   repoints the open conversation to the new version, and invalidates the thread cache.
3. **Reset to original** walks back to the root version.
4. **Save as copy** creates an independent dataset (no parent link).

The cleaning engine (`cleaning.py`) supports: whitespace trimming, blank→missing standardization,
duplicate removal, per-column fills (leave/drop/zero/mean/median/mode/unknown/custom), type
conversions, and IQR-based outlier capping or removal.

---

## 15. Privacy and security

- **Local-first by default.** Data, charts, and chat history stay in `analyst.db` and `charts/`.
- **Accounts and isolation.** Passwords are salted and hashed with PBKDF2-HMAC-SHA256 (240k
  rounds); sessions are random 256-bit bearer tokens stored in `sessions` and expire after 30
  days. Every API query is scoped to the signed-in user, so accounts cannot see each other's work.
- **Only the LLM sees data.** Chat questions (and the tool output needed to answer) are sent to
  Groq. Do not load data you are not allowed to send to a third-party model.
- **Secrets** live in `.env` (git-ignored). Never commit real keys.
- The API binds to `127.0.0.1` by default. If you expose it publicly, serve it over **TLS** and
  add rate limiting on the login endpoint; sign-up is open to anyone with the URL.
- Uploads are capped at **30 MB**; unsupported files return a readable error.

---

## 16. Testing

The suite is offline and never calls the LLM:

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Coverage: `tools`, `tools_general`, `cleaning`, `storage` (against temporary files). Modules also
self-test:

```powershell
.\venv\Scripts\python.exe storage.py
.\venv\Scripts\python.exe tools.py
.\venv\Scripts\python.exe cleaning.py
```

Frontend check:

```powershell
cd web
npm run build      # compiles + type-checks
```

---

## 17. Troubleshooting

| Symptom | Fix |
|---|---|
| "Chat failed: …" / no answers | Check `GROQ_API_KEY` in `.env`; restart the API. |
| Frontend shows a network error | Ensure the API is on `127.0.0.1:8000`; check `NEXT_PUBLIC_API_URL`. |
| CORS error in the browser | Run the frontend from `localhost:3000` / `127.0.0.1:3000` (allowed origins). |
| Charts missing | Confirm `charts/` is writable; check the API logs. |
| Fonts look generic | Google Fonts must be reachable at build time for `next/font`; rebuild with network. |
| Port already in use | Stop the other process or change `--port` / `npm run dev -- -p 3001`. |
| Stale dataset data | Delete the dataset (cascades) or remove `analyst.db` to reset (destructive). |

---

## 18. Known limitations and roadmap

**Limitations**
- Conversations live in-process (`MemorySaver`); multi-worker deployments are not supported yet.
- Forecasts are a simple 14-day moving average, not a real time-series model.
- Charts are static PNGs — no cross-filtering or drill-down.
- SQLite suits a single user; move to Postgres before hosting for a team.
- The API has no authentication.

**Ideas**
- Interactive charts (ECharts/Recharts) with cross-filtering.
- Streaming token output in chat.
- Auth + Postgres for multi-user hosting.
- Export a shareable dashboard as a single HTML/PDF.
- Saved cleaning presets.

---

## 19. Migrating off Streamlit

The primary UI is now the Next.js app. What changed:

| Before (Streamlit) | Now (Next.js + FastAPI) |
|---|---|
| `streamlit run app.py` | `.\run.ps1` (API + web) |
| Server-rendered Streamlit widgets | React App Router client UI |
| In-process session state | FastAPI JSON API + SQLite |
| Default theme | Palette-driven design system (§6) |
| `requirements.txt` includes Streamlit | Streamlit moved to `requirements-legacy.txt` |

`app.py` is retained as a legacy fallback but is **deprecated** and not part of the default
install. To run it anyway:

```powershell
pip install -r requirements-legacy.txt
streamlit run app.py
```

The analysis engine (`graph.py`, `agents.py`, `tools*.py`, `cleaning.py`, `storage.py`) is shared
by both interfaces and was not rewritten.

---

## 20. Deployment

The production image is a **single container**: stage 1 builds the Next.js app as a fully
static export, stage 2 serves it from FastAPI alongside `/api/*`. One URL, no CORS.

```
FastAPI  ──  /api/*        JSON + chart PNGs
         └─  /            static Next.js export (web/out)
SQLite: /app/data/analyst.db    ephemeral on free hosts
```

| File | Role |
|---|---|
| `Dockerfile` | Multi-stage build (`node:22-slim` → `python:3.13-slim`) |
| `.dockerignore` | Keeps secrets, local state and `node_modules` out of the context |
| `requirements-deploy.txt` | Runtime Python pins (no pytest) |
| `web/next.config.ts` | Emits `output: "export"` only when `NEXT_STATIC_EXPORT=1` |
| `web/src/lib/api.ts` | `NEXT_PUBLIC_API_URL=same-origin` resolves to relative `/api/*` |
| `render.yaml` | Render Blueprint (Docker, free plan, health check) |
| `deploy/huggingface/` | Space card README + `prepare.ps1` folder assembler |

```powershell
docker build -t data-pilot .
docker run --rm -p 8080:8000 --env-file .env data-pilot
# http://localhost:8080
```

Free hosts, limits and troubleshooting are documented step by step in **`DEPLOY.md`**
(Railway recommended, Render as an alternative, Vercel for the UI only).

---

## 21. Changelog

**2026-12-13 — Accounts and multi-user workspaces**
- Added email/password sign-up and sign-in (`/login`) with PBKDF2-HMAC-SHA256 hashing and
  30-day bearer sessions; the API rejects unauthenticated requests with `401`.
- Added `users` and `sessions` tables plus `user_id` on datasets, conversations and dashboards.
  Every storage call now takes a user id, so accounts have fully separate data and version chains.
- The UI validates the stored session on load, shows the signed-in user, and returns to the
  sign-in screen on logout or an expired token.
- Added `auth.py`, `api/security.py` and `tests/test_auth.py`; the suite now also covers
  tenant isolation, cached-chart privacy, migration adoption and protected routes (41 tests).
- The sample dataset is now seeded only for an empty account. Uploading your own CSV deletes
  the sample dataset (and its versions, chats and dashboards), and bootstrap never re-seeds it.

**2026-12-11 — Single-container free deployment**
- Added a multi-stage `Dockerfile` that exports the Next.js UI and serves it from FastAPI,
  plus `render.yaml`, `requirements-deploy.txt` and `deploy/huggingface/prepare.ps1`.
- `api/main.py` gained `SERVE_WEB` (static mount) and `ALLOWED_ORIGINS` (split deploys).
- Added the step-by-step, no-card guide in `DEPLOY.md` (Railway / Render / Vercel).

**2026-12-11 — Data Pilot redesign (light "Sans UI" system)**
- Renamed the product to **Data Pilot** across the web app, FastAPI title, Streamlit app, docs
  and package names.
- Rebuilt the design tokens: cool grey canvas, white cards, indigo `#3A3466` primary,
  plum `#8B5E76` secondary, pastel iris/sand/sky/butter tints.
- Dropped the serif display face for a sans-only system (**Plus Jakarta Sans** + **IBM Plex Mono**).
- Restyled the shell and all four views: sidebar, KPI tiles, chat, dashboard, cleaning and history.
- Fixed chart rendering: charts now draw on a **white** background with a saturated
  indigo/plum/teal/amber palette (previously beige `#FBF7EC` + muted olive), and dashboard cards
  carry a matching colour accent bar.

**2026-12-10 — Sand palette, editorial type, rename columns, architecture diagram**
- Re-themed the design system to the warm sand Color Hunt palette
  [`#EBE2CC · #DED6C1 · #CFC6B1 · #B7B09E`](https://colorhunt.co/palette/ebe2ccded6c1cfc6b1b7b09e).
- Switched to a more distinctive professional type system: **Newsreader** (display serif),
  **Manrope** (body sans), **IBM Plex Mono** (data).
- Added a **Rename columns** option to Data Cleaning; renames apply last so other cleaning
  steps still use the original column names, with collision and required-column checks.
- Added a high-level architecture & workflow diagram (`docs/architecture.svg` + Mermaid in §4).
- Re-themed the Matplotlib charts and the legacy Streamlit UI to the sand palette.

**2026-12-10 — Next.js redesign**
- Replaced the Streamlit-first experience with a Next.js 16 app (`web/`).
- Added a palette-driven design system: tokens, fonts (Newsreader / Manrope / IBM Plex Mono),
  motion, and reusable components.
- New UI: app shell with sidebar + mobile bottom nav, KPI cards, toasts, loading skeletons.
- Chat: role avatars, copy-answer, typing dots, auto-growing composer, chart lightbox.
- Dashboard: hover-zoom chart cards, per-chart download, snapshot gallery.
- Cleaning: animated quality gauge, toggle switches, before/after preview, column report.
- History: tabbed datasets/conversations with quick actions.
- Added `run.ps1`, split legacy Streamlit requirements, and wrote this handbook.

---

<p align="center"><sub>Built with LangGraph · FastAPI · Next.js — styled with #3A3466 · #8B5E76 · #3F8F8B · #D9A24A</sub></p>
