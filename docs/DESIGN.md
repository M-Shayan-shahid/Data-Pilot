# Data Pilot — Design Document

This document captures the **high-level design, low-level design, backend schema, UI/UX brief, and product requirements** for the current Data Pilot codebase.

---

## 1. Product Requirements (Brief PRD)

### 1.1 Product vision
Data Pilot is a **local-first CSV analyst**. Users upload a CSV, ask plain-English questions, generate charts/dashboards, and clean data safely. Data stays on the local machine (SQLite + CSV bytes + chart PNGs); only LLM reasoning calls go to Groq.

### 1.2 Target users
| Persona | Goal | Pain point |
|---|---|---|
| Business/operator | Quick answers from CSV exports | Needs SQL/Python/Excel skills |
| Analyst | Fast profiling, cleanup, and charting | Repetitive manual prep/plotting |
| Student/reviewer | Explore small datasets conversationally | Tooling overhead |

### 1.3 Core use cases
- Upload a CSV (or load bundled `sales.csv`) and auto-detect mode: **sales** or **general**.
- Chat with the dataset and get grounded Markdown answers + charts.
- View an auto-built dashboard and save chart snapshots.
- Profile data quality and clean it with preview-before-apply and version history.
- Reopen past datasets, conversations, and dashboards from local history.

### 1.4 Functional requirements
| ID | Requirement |
|---|---|
| FR-1 | Upload CSV (`<= 30 MB`), validate parseable/non-empty, detect mode (`auto/sales/general`). |
| FR-2 | Persist datasets locally; dedupe identical uploads by fingerprint (content + mode + mapping) **within one account**. |
| FR-3 | List/open/download/delete datasets; maintain dataset version lineage. |
| FR-4 | Accept a natural-language question per active dataset/thread. |
| FR-5 | Route question via supervisor to mode-specific agents (sales: `sales/profit/forecast`; general: `overview/compare/visual`) or refuse off-topic. |
| FR-6 | Agents may call pandas/matplotlib tools; answers must be grounded in tool results. |
| FR-7 | Return Markdown answer + agents used + chart images; persist conversation turns. |
| FR-8 | Preserve per-thread conversational memory for follow-up questions. |
| FR-9 | Auto-generate a chart set based on mode/columns. |
| FR-10 | Preview charts, open lightbox, download PNG, save named dashboard snapshot. |
| FR-11 | Profile dataset (rows/cols, missing, duplicates, quality score, per-column issues/kind/suggestions). |
| FR-12 | Configure cleaning (trim/blank->missing, dedupe, rename, per-column missing fill, type conversion, outlier cap/remove). |
| FR-13 | Preview cleaning impact before mutation (before/after, changes, preview rows, downloadable CSV). |
| FR-14 | Apply cleaning as a **new dataset version** (non-destructive); support save-as-copy, reset to original/root, download cleaned CSV. |
| FR-15 | List/open/delete conversations and saved dashboards. |
| FR-16 | Provide loading/empty/error states and toast feedback; responsive desktop/mobile navigation. |
| FR-17 | Sign-up/sign-in with email + password; persist a 30-day session; every dataset, conversation and dashboard is private to its owner. |
| FR-18 | Reject unauthenticated API calls with `401` and return lost sessions to the sign-in screen. |

### 1.5 Non-functional requirements
- **Privacy/local-first:** SQLite DB, CSVs, and chart PNGs stored locally (`ANALYST_DB`, `charts/`). No cloud DB.
- **Security/safety:** PBKDF2-HMAC-SHA256 passwords (240k rounds), random 256-bit bearer tokens, per-user query scoping, off-topic block, question length caps (500 agent / 2000 API), bounded tool loop (`MAX_TOOL_STEPS=4`), 30 MB upload limit, CORS allowlist.
- **Reliability:** Deterministic pandas/math tools; LLM temperature 0; tool errors surfaced safely; fallback routing.
- **Performance (target):** Typical local query < ~10s excluding model latency; in-memory frame/graph/dashboard caches.
- **Usability:** Plain-English UX, preview-before-apply, non-destructive versioning, mobile-capable layout.
- **Deployability:** Single Docker container serves API + static Next export (`SERVE_WEB=1`); local dev via `run.ps1`.
- **Testability:** Offline pytest suite for cleaning/storage/tools (no live API calls).

### 1.6 Constraints and assumptions
- `GROQ_API_KEY` is required for chat (data loading can work without it).
- Single-process assumption for caches, thread locks and SQLite; multi-user isolation is enforced in the data layer, not by separate processes. Free-host deployments may have ephemeral disk.
- Max upload 30 MB; charts rendered with Matplotlib `Agg`.
- Default model: `openai/gpt-oss-120b` (configurable).

### 1.7 Out of scope (current)
- SSO/OAuth, RBAC/team sharing, email verification and password reset.
- Cloud sync, multi-file joins, SQL databases, real-time streaming.
- Background job queue / distributed workers.
- Full audit/compliance controls beyond per-account history.

### 1.8 Success metrics (suggested)
- Time-to-first-insight (upload -> first answer) < 2 minutes.
- Low question/tool/runtime error rate.
- Cleaning apply success rate with zero destructive overwrites of original datasets.
- Dashboard/chart generation success rate for supported datasets.

---

## 2. High-Level Design (HLD)

### 2.1 System architecture
```mermaid
flowchart LR
    U["User (Browser)"] --> FE["Next.js Web UI\nweb/src/app + components"]
    FE -->|"REST /api/* (JSON, multipart)"| API["FastAPI\napi/main.py"]

    API --> CORE["Core services\napi/core.py\n(cache, payloads, orchestration)"]
    API --> CLEAN["Cleaning engine\ncleaning.py"]
    API --> STORE["Storage\nstorage.py (SQLite)"]

    CORE --> GRAPH["LangGraph workflow\ngraph.py"]
    GRAPH --> AG["Agents + routing + guardrails\nagents.py"]
    AG -->|"chat/tool calls"| GROQ["Groq LLM API"]
    AG --> TOOLS["Analysis tools\ntools.py (sales)\ntools_general.py (general)"]
    TOOLS --> MPL["Matplotlib charts\ncharts/*.png"]
    CORE --> STORE
    CORE --> MPL

    STORE --> DB[("analyst.db\nSQLite")]
    STORE --> CSV[("Stored CSV bytes / versions")]
    MPL --> PNG[("Chart PNG files")]
```

### 2.2 Component responsibilities
| Component | Responsibility |
|---|---|
| `web/` (Next.js) | 4 workspaces (Chat/Dashboard/Cleaning/History), UI state, API calls, rendering |
| `api/main.py` | HTTP API, validation, CORS, static export serving in container mode |
| `api/core.py` | Frame/graph/dashboard caches, dataset detail assembly, chart encoding, chat orchestration |
| `graph.py` | LangGraph state machine + per-thread `MemorySaver` |
| `agents.py` | Groq LLM setup, guardrails, supervisor routing, subagent tool loops, answer merge |
| `tools.py` / `tools_general.py` | Grounded pandas computations + Matplotlib chart generation |
| `cleaning.py` | Profiling, cleaning transforms, preview/apply helpers |
| `storage.py` | SQLite schema/migrations/CRUD, version lineage, conversation/dashboard persistence |

### 2.3 High-level runtime flow
```mermaid
flowchart TD
    A["Upload / Select dataset"] --> B["Store CSV + metadata in SQLite"]
    B --> C["Detect mode + build DataFrame"]
    C --> D{"User action"}
    D -->|Chat| E["Supervisor routes question"]
    E --> F["Mode subagents call tools (parallel)"]
    F --> G["Combine answer + charts + save turn"]
    D -->|Dashboard| H["Generate chart set + cache"]
    D -->|Cleaning preview| I["Profile + simulate cleaning (no mutation)"]
    D -->|Cleaning apply| J["Create new dataset version (non-destructive)"]
    D -->|History| K["Load saved datasets/conversations/dashboards"]
```

---

## 3. Low-Level Design (LLD)

### 3.1 Backend module design
- **`api/main.py`**
  - FastAPI app + lifespan (`init_db`, chart theme, prune charts).
  - Endpoints for health/bootstrap/datasets/chat/cleaning/dashboard/conversations.
  - Request models: `ChatRequest`, `CleaningRequest`, `ResetRequest`, `DashboardRequest`.
  - Upload limit: 30 MB; CORS from local origins + `ALLOWED_ORIGINS`.

- **`api/core.py`**
  - In-memory caches: `_frames` (dataset->DataFrame), `_graphs` (thread->graph), `_dashboard_cache` (dataset/theme), per-thread locks.
  - Dataset helpers: mode detection, KPIs/suggestions, preview/profile/meta shaping, chart `data_url` encoding.
  - Chat orchestration: validate question, restore history, get/build graph, run graph, persist turn, return charts.

- **`graph.py`**
  - `State`: `messages`, `question`, `route`, `agents`, `outputs`, `charts`, `answer`.
  - Nodes: `intake -> supervisor -> {mode}_agent(s) -> combine -> finish`.
  - Conditional edges: intake blocks on guardrail failure; supervisor fans out to selected agents or finishes off-topic.
  - Memory: LangGraph `MemorySaver` keyed by `thread_id`.

- **`agents.py`**
  - LLM: Groq (`GROQ_API_KEY`, default `openai/gpt-oss-120b`, `temperature=0`).
  - Guardrails: non-empty, max question length (500), off-topic refusal, max tool steps (4).
  - Routing: structured supervisor output (`Route`) with fallback default agent.
  - Tool loop: per-agent tool subset, retries invalid tool call, no-tool final completion fallback.
  - Combines multi-agent outputs into one answer.

- **`storage.py`**
  - SQLite with `foreign_keys=ON`, `WAL`, busy timeout.
  - CRUD for users/sessions/datasets/conversations/messages/charts/dashboards.
  - Every query is scoped by `user_id`; version families never cross accounts.
  - Version lineage: `parent_id`, `_root_id()`, `_descendant_ids()`.
  - Fingerprint dedupe for identical uploads, per account.
  - Migration via `PRAGMA user_version` (`SCHEMA_VERSION=2`); pre-account rows keep `user_id = NULL` and are adopted by the first account that signs up.

- **`auth.py` + `api/security.py`**
  - PBKDF2-HMAC-SHA256 hashing (240k rounds), constant-time verification, dummy-hash timing equalisation.
  - Random bearer tokens with 30-day expiry; `require_user` dependency guards every non-auth route.

### 3.2 Key API contract
All routes require `Authorization: Bearer <token>` except `/api/health` and `/api/auth/signup|login`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/signup` | Create account -> `{ token, user }` |
| POST | `/api/auth/login` | Verify credentials -> `{ token, user }` |
| POST | `/api/auth/logout` | Revoke the current session |
| GET | `/api/auth/me` | Current account |
| GET | `/api/health` | Health check |
| GET | `/api/bootstrap` | First-run sample (empty accounts only) + list datasets |
| GET/POST | `/api/datasets`, `/api/datasets/sample` | List/upload/load sample |
| GET/DELETE | `/api/datasets/{id}` | Dataset detail / delete (and derived versions) |
| GET | `/api/datasets/{id}/download` | Download original CSV bytes |
| POST | `/api/cleaning/preview` | Preview cleaning (no mutation) |
| POST | `/api/cleaning/apply` | Apply cleaning as new version |
| POST | `/api/cleaning/save-copy` | Save cleaned copy |
| POST | `/api/cleaning/reset` | Reset to original/root version |
| POST | `/api/cleaning/download` | Download cleaned CSV |
| GET | `/api/dashboard/{dataset_id}` | Auto chart set |
| GET/POST/DELETE | `/api/dashboards`, `/api/dashboards/{id}` | Dashboard snapshot CRUD |
| GET/DELETE | `/api/conversations`, `/api/conversations/{id}` | Conversation history |
| POST | `/api/chat` | Ask question -> answer/agents/charts/conversation_id |

### 3.3 Chat sequence
```mermaid
sequenceDiagram
    autonumber
    participant U as User (Browser)
    participant FE as Next.js page.tsx
    participant API as FastAPI /api/chat
    participant CORE as api.core.run_chat
    participant G as LangGraph
    participant A as agents.py
    participant T as tools.py / tools_general.py
    participant LLM as Groq API
    participant DB as SQLite

    U->>FE: Ask question
    FE->>API: POST /api/chat {dataset_id, thread_id, conversation_id, question}
    API->>CORE: run_chat(...)
    CORE->>CORE: validate + acquire thread lock
    CORE->>DB: load history (if conversation_id)
    CORE->>G: graph_for()/restore memory
    CORE->>G: ask(graph, question, thread_id)
    G->>A: intake.check_input()
    alt blocked/off-topic
        G-->>CORE: safe answer, no tools
    else allowed
        G->>A: supervisor.route_question() (LLM)
        A->>LLM: structured routing
        par selected subagents
            G->>A: run_subagent(...)
            A->>LLM: reason + tool calls
            A->>T: pandas/matplotlib tool(s)
            T-->>A: JSON result / chart path
        end
        G->>A: combine_answers() (if multiple)
        G->>G: finish (append memory)
    end
    G-->>CORE: {answer, agents, chart paths}
    CORE->>DB: save_turn(messages + chart blobs)
    CORE-->>API: response + chart data URLs
    API-->>FE: JSON
    FE-->>U: render markdown answer + charts
```

### 3.4 Cleaning/versioning flow
```mermaid
flowchart TD
    S["Select dataset + config"] --> P["POST /api/cleaning/preview"]
    P --> P1["cleaning.apply_cleaning(df, config, mode)"]
    P1 --> P2["Return before/after + changes + preview + csv_data_url\n(no DB write)"]

    S --> A["POST /api/cleaning/apply"]
    A --> A1["apply_cleaning()"]
    A1 --> A2["storage.save_dataset(... parent_id=current, label='cleaned', cleaning_config)"]
    A2 --> A3["(optional) repoint conversation to new version"]
    A3 --> A4["Return new dataset detail"]

    S --> C["POST /api/cleaning/save-copy"] --> C1["Save new dataset copy (no repoint)"]
    S --> R["POST /api/cleaning/reset"] --> R1["Resolve root version + repoint conversation"]
```

### 3.5 Runtime/state notes
- **Concurrency:** per-thread chat lock; Matplotlib chart lock; SQLite WAL + busy timeout.
- **Caching:** in-memory frame/graph/dashboard caches keyed by dataset/thread/theme; invalidated on delete.
- **Memory:** short-term = LangGraph `MemorySaver`; long-term = SQLite messages/charts/dashboards.
- **Safety:** off-topic refusal, max question length, max tool steps, upload size cap, safe tool error handling.

---

## 4. Backend Schema

### 4.1 Entity-relationship diagram
```mermaid
erDiagram
    DATASETS ||--o{ DATASETS : "parent_id (version lineage)"
    DATASETS ||--o{ CONVERSATIONS : "has"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
    MESSAGES ||--o{ MESSAGE_CHARTS : "has"
    DATASETS ||--o{ DASHBOARDS : "has"
    DASHBOARDS ||--o{ DASHBOARD_CHARTS : "contains"

    DATASETS {
        int id PK
        text name
        text mode "sales|general"
        text mapping "JSON"
        int n_rows
        text fingerprint "UNIQUE sha256(csv+mode+mapping)"
        int parent_id FK "nullable -> datasets.id"
        text label "upload|cleaned|copy"
        text cleaning_config "JSON"
        blob csv "raw CSV bytes"
        text created_at
        text last_used
    }

    CONVERSATIONS {
        int id PK
        int dataset_id FK
        text title
        text created_at
        text updated_at
    }

    MESSAGES {
        int id PK
        int conversation_id FK
        text role "user|assistant"
        text content
        text agents "JSON array"
        text created_at
    }

    MESSAGE_CHARTS {
        int id PK
        int message_id FK
        int position
        blob image "PNG bytes"
    }

    DASHBOARDS {
        int id PK
        int dataset_id FK
        text name
        text created_at
    }

    DASHBOARD_CHARTS {
        int id PK
        int dashboard_id FK
        int position
        text title
        blob image "PNG bytes"
    }
```

### 4.2 Schema behavior notes
- **Versioning:** cleaned dataset is stored as a new `datasets` row with `parent_id` pointing to source; lineage is resolved by root/descendant walk.
- **Dedup:** same CSV + mode + mapping => same `fingerprint` => existing dataset reused (`last_used` updated).
- **Integrity:** `PRAGMA foreign_keys=ON`; app-level recursive delete removes a dataset and derived versions.
- **Storage mode:** SQLite file (`ANALYST_DB`, default `analyst.db`), `WAL` journal mode, `busy_timeout=30000`.
- **Migration:** `PRAGMA user_version` (current `SCHEMA_VERSION=1`) adds `parent_id/label/cleaning_config` for older DBs.
- **BLOBs:** CSVs and chart PNGs are stored in DB tables (charts may also exist as files in `charts/` during runtime).

### 4.3 Main API-facing payloads
- **DatasetDetail:** id/name/mode/rows/columns/mapping/versions/preview/profile/columns_meta/kpis/subtitle/suggestions.
- **Chat response:** `conversation_id`, `answer` (Markdown), `agents[]`, `charts[]` (`name`, `data_url`).
- **Cleaning preview:** before/after counts, `changes[]`, preview rows, `csv_data_url`.

---

## 5. UI/UX Brief

### 5.1 Design direction
- **Style:** light, calm "analytics cockpit" — white cards on a cool grey canvas, deep indigo primary, restrained motion.
- **Palette (Tailwind tokens):** canvas `#F4F5F7`, surface `#FFFFFF`, accent indigo `#3A3466`, plum `#8B5E76`, support teal `#3F8F8B` / amber `#D9A24A` / sage / sand / iris; semantic danger/warning/success.
- **Typography:** Plus Jakarta Sans (UI) + IBM Plex Mono (data/mono accents).
- **Shape/depth:** rounded panels, soft/lift shadows, subtle gradients; charts rendered on white to blend into cards.
- **Motion:** purposeful only — fade/scale/slide reveals, hover lift, typing bounce, lightbox scale-in.

### 5.2 Information architecture
| Workspace | Primary user task | Key UI elements |
|---|---|---|
| Chat | Ask questions, read answers | dataset context, suggestion chips, chat thread, markdown answer, inline chart cards |
| Dashboard | See/save visuals | auto-chart grid, chart title/meta, lightbox zoom, PNG download, save snapshot |
| Data cleaning | Assess & fix data safely | quality ring/score, profile/issues table, cleaning controls, preview diff, apply/reset/save-copy/download |
| History | Reopen prior work | datasets list, conversation list, saved dashboards, open/delete actions |

### 5.3 Core UX patterns
- **Onboarding/empty states:** sample dataset bootstrap, clear empty-state CTAs.
- **Feedback:** toast stack for success/error, skeleton/loading states, disabled/busy actions during requests.
- **Safety & trust:** preview-before-apply cleaning; non-destructive versioning; explicit delete confirmation; off-topic/validation messages.
- **Data comprehension:** KPI cards, profile metrics, before/after deltas, chart lightbox for detail.
- **Responsive behavior:** desktop sidebar + active-dataset context; mobile bottom navigation; content reflows to single column.
- **Accessibility basics:** semantic controls/buttons, contrast-oriented palette, readable typography, icon+label nav (further ARIA/keyboard audit recommended).

### 5.4 UX principles
- **Clarity over clutter:** one primary task per workspace.
- **Safe by default:** never overwrite original data silently.
- **Grounded transparency:** show which agents answered and show charts/evidence.
- **Local & fast feel:** immediate local history, cached charts/frames, progressive loading feedback.
