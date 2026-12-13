"""FastAPI app exposed to the Next.js frontend."""
from __future__ import annotations

import io
import json
import os
import re
from contextlib import asynccontextmanager

import pandas as pd
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

import auth
import cleaning
import storage
import tools as T
import api.core as core
from api.security import bearer_token, require_user

MAX_UPLOAD_BYTES = 30 * 1024 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    storage.init_db()
    storage.prune_sessions()
    T.set_chart_theme("light")  # charts are rendered for the white UI
    core.prune_charts()
    yield


app = FastAPI(title="Data Pilot API", version="1.0.0", lifespan=lifespan)


def _allowed_origins() -> list[str]:
    """Local dev origins plus any extra origins from ALLOWED_ORIGINS."""
    origins = {"http://localhost:3000", "http://127.0.0.1:3000"}
    for value in os.getenv("ALLOWED_ORIGINS", "").split(","):
        value = value.strip().rstrip("/")
        if value:
            origins.add(value)
    return sorted(origins)


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    dataset_id: int
    thread_id: str
    conversation_id: int | None = None
    question: str


class CleaningRequest(BaseModel):
    dataset_id: int
    config: dict = Field(default_factory=dict)
    conversation_id: int | None = None


class ResetRequest(BaseModel):
    dataset_id: int
    conversation_id: int | None = None


class ChartImage(BaseModel):
    title: str
    data_url: str


class DashboardRequest(BaseModel):
    dataset_id: int
    name: str
    charts: list[ChartImage]


class SignupRequest(BaseModel):
    email: str
    name: str = ""
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


# ---------------------------------------------------------------------------
# Authentication (the only public API routes besides /api/health)
# ---------------------------------------------------------------------------
@app.post("/api/auth/signup")
def signup(request: SignupRequest):
    try:
        user = auth.create_user(request.email, request.name, request.password)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"token": auth.issue_token(user["id"]), "user": user}


@app.post("/api/auth/login")
def login(request: LoginRequest):
    user = auth.authenticate(request.email, request.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    return {"token": auth.issue_token(user["id"]), "user": user}


@app.post("/api/auth/logout")
def logout(_user: dict = Depends(require_user), authorization: str | None = Header(default=None)):
    auth.revoke_token(bearer_token(authorization))
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: dict = Depends(require_user)):
    return {"user": auth.public_user(user)}


@app.get("/api/health")
def health():
    return {"ok": True}


def _dataset_summary(row: dict) -> dict:
    """Normalise the storage row into the shape the web client expects."""
    return {
        "id": row["id"],
        "name": row["name"],
        "rows": int(row.get("n_rows", row.get("rows", 0)) or 0),
        "mode": row["mode"],
        "created_at": row["created_at"],
        "last_used": row["last_used"],
        "label": row.get("label") or "",
        "parent_id": row.get("parent_id"),
    }


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------
@app.get("/api/bootstrap")
def bootstrap(user: dict = Depends(require_user)):
    datasets = storage.list_datasets(user["id"])
    sample_id = None
    # Only first-run (empty) accounts get the demo file. Once a user has any
    # dataset of their own, the sample is never re-seeded.
    if not datasets:
        try:
            sample_id = core.ensure_sample(user["id"])
        except Exception:
            sample_id = None
        if sample_id is not None:
            datasets = storage.list_datasets(user["id"])
    return {
        "sample_id": sample_id,
        "datasets": [_dataset_summary(row) for row in datasets],
    }


@app.get("/api/datasets")
def list_datasets(user: dict = Depends(require_user)):
    return [_dataset_summary(row) for row in storage.list_datasets(user["id"])]


@app.get("/api/datasets/{dataset_id}")
def get_dataset(dataset_id: int, user: dict = Depends(require_user)):
    try:
        return core.dataset_detail(user["id"], dataset_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/datasets/sample")
def load_sample(user: dict = Depends(require_user)):
    dataset_id = core.ensure_sample(user["id"])
    if dataset_id is None:
        raise HTTPException(status_code=404, detail="The sample sales.csv file is not available.")
    return core.dataset_detail(user["id"], dataset_id)


@app.post("/api/datasets")
async def upload_dataset(
    user: dict = Depends(require_user),
    file: UploadFile = File(...),
    name: str | None = Form(None),
    mode: str = Form("auto"),
    mapping: str | None = Form(None),
):
    payload = await file.read()
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="This file is larger than 30 MB.")
    try:
        raw = pd.read_csv(io.BytesIO(payload))
    except Exception as error:
        raise HTTPException(status_code=400, detail=f"Could not read this CSV: {error}") from error
    if raw.empty:
        raise HTTPException(status_code=400, detail="This CSV has no data rows.")
    if mode not in {"auto", "sales", "general"}:
        raise HTTPException(status_code=400, detail="Unknown data type.")
    parsed_mapping = None
    if mapping:
        try:
            parsed_mapping = json.loads(mapping)
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=400, detail="The column mapping is not valid JSON.") from error
    dataset_name = name or file.filename or "dataset.csv"
    try:
        dataset_id = core.create_dataset(
            user["id"], raw, dataset_name, mode, parsed_mapping
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    # The user's own file replaces the demo dataset; remove the sample record
    # (and anything derived from it) so the workspace has only their data.
    core.discard_sample(user["id"], keep_id=dataset_id, promote_name=dataset_name)
    return core.dataset_detail(user["id"], dataset_id)


@app.get("/api/datasets/{dataset_id}/download")
def download_dataset(dataset_id: int, user: dict = Depends(require_user)):
    try:
        record = storage.get_dataset(user["id"], dataset_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    filename = re.sub(r"[^A-Za-z0-9._-]+", "-", record["name"]).strip("-") or "dataset"
    return Response(
        content=bytes(record["csv"]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
    )


@app.delete("/api/datasets/{dataset_id}")
def delete_dataset(dataset_id: int, user: dict = Depends(require_user)):
    try:
        storage.get_dataset(user["id"], dataset_id)
        core.invalidate_dataset(dataset_id)
        storage.delete_dataset(user["id"], dataset_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {"ok": True}


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------
def _cleaning_result(user_id: int, dataset_id: int, config: dict):
    df = core.dataset_frame(user_id, dataset_id)
    mode = core.dataset_mode(user_id, dataset_id)
    cleaned, changes = cleaning.apply_cleaning(df, config, mode)
    return df, cleaned, changes


@app.post("/api/cleaning/preview")
def cleaning_preview(request: CleaningRequest, user: dict = Depends(require_user)):
    try:
        df, cleaned, changes = _cleaning_result(user["id"], request.dataset_id, request.config)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {
        "before": {
            "rows": int(len(df)),
            "columns": int(len(df.columns)),
            "missing_cells": int(df.isna().sum().sum()),
        },
        "after": {
            "rows": int(len(cleaned)),
            "columns": int(len(cleaned.columns)),
            "missing_cells": int(cleaned.isna().sum().sum()),
        },
        "changes": changes,
        "preview": core.frame_preview(cleaned),
        "csv_data_url": core.data_url(core.csv_bytes(cleaned)),
    }


@app.post("/api/cleaning/download")
def cleaning_download(request: CleaningRequest, user: dict = Depends(require_user)):
    try:
        _, cleaned, _ = _cleaning_result(user["id"], request.dataset_id, request.config)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return Response(
        content=core.csv_bytes(cleaned),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="cleaned_data.csv"'},
    )


@app.post("/api/cleaning/apply")
def cleaning_apply(request: CleaningRequest, user: dict = Depends(require_user)):
    try:
        _, cleaned, changes = _cleaning_result(user["id"], request.dataset_id, request.config)
        saved = core.save_cleaned(
            user["id"], request.dataset_id, cleaned, request.config, request.conversation_id
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {
        "saved": saved,
        "changes": changes,
        "dataset": core.dataset_detail(user["id"], saved["id"]),
    }


@app.post("/api/cleaning/save-copy")
def cleaning_save_copy(request: CleaningRequest, user: dict = Depends(require_user)):
    try:
        _, cleaned, changes = _cleaning_result(user["id"], request.dataset_id, request.config)
        saved = core.save_cleaned(
            user["id"], request.dataset_id, cleaned, request.config, copy=True
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"saved": saved, "changes": changes}


@app.post("/api/cleaning/reset")
def cleaning_reset(request: ResetRequest, user: dict = Depends(require_user)):
    try:
        versions = storage.list_dataset_versions(user["id"], request.dataset_id)
        if not versions:
            raise ValueError("This dataset has no saved versions.")
        root_id = versions[0]["id"]
        if request.conversation_id:
            storage.set_conversation_dataset(user["id"], request.conversation_id, root_id)
        core.invalidate_thread(user["id"], f"conversation-{request.conversation_id}")
        return {"dataset": core.dataset_detail(user["id"], root_id)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@app.get("/api/dashboard/{dataset_id}")
def dashboard(dataset_id: int, theme: str = "light", user: dict = Depends(require_user)):
    if theme not in {"dark", "light"}:
        raise HTTPException(status_code=400, detail="Theme must be dark or light.")
    try:
        return {"charts": core.dashboard_charts(user["id"], dataset_id, theme)}
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/api/dashboards")
def list_dashboards(user: dict = Depends(require_user)):
    dashboards = []
    for item in storage.list_dashboards(user["id"]):
        charts = storage.get_dashboard_charts(user["id"], item["id"])
        dashboards.append({
            **item,
            "charts": [{"title": title, "data_url": core.data_url(image)} for title, image in charts],
        })
    return dashboards


@app.post("/api/dashboards")
def save_dashboard(request: DashboardRequest, user: dict = Depends(require_user)):
    if not request.name.strip():
        raise HTTPException(status_code=400, detail="Please give the dashboard a name.")
    if not request.charts:
        raise HTTPException(status_code=400, detail="There are no charts to save.")
    charts = [(chart.title, core.decode_data_url(chart.data_url)) for chart in request.charts]
    try:
        dashboard_id = storage.save_dashboard(
            user["id"], request.dataset_id, request.name.strip(), charts
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {"id": dashboard_id, "charts": len(charts)}


@app.delete("/api/dashboards/{dashboard_id}")
def delete_dashboard(dashboard_id: int, user: dict = Depends(require_user)):
    try:
        storage.delete_dashboard(user["id"], dashboard_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {"ok": True}


# ---------------------------------------------------------------------------
# Conversations + chat
# ---------------------------------------------------------------------------
@app.get("/api/conversations")
def list_conversations(user: dict = Depends(require_user)):
    return storage.list_conversations(user["id"])


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: dict = Depends(require_user)):
    try:
        conversation = storage.get_conversation(user["id"], conversation_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {
        "id": conversation["id"],
        "title": conversation["title"],
        "dataset_id": conversation["dataset_id"],
        "messages": core.conversation_messages(user["id"], conversation_id),
    }


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, user: dict = Depends(require_user)):
    try:
        storage.delete_conversation(user["id"], conversation_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    core.invalidate_thread(user["id"], f"conversation-{conversation_id}")
    return {"ok": True}


@app.post("/api/chat")
def chat(request: ChatRequest, user: dict = Depends(require_user)):
    try:
        return core.run_chat(
            user["id"], request.dataset_id, request.thread_id,
            request.conversation_id, request.question,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001 - surfaced to the UI as a readable error
        raise HTTPException(status_code=500, detail=f"Chat failed: {error}") from error


# ---------------------------------------------------------------------------
# Optional single-container mode: serve the exported Next.js UI from FastAPI.
# Enabled by SERVE_WEB=1 (the Dockerfile sets it) and only when web/out exists.
# API routes above always win because this mount is registered last.
# ---------------------------------------------------------------------------
WEB_OUT_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "out"
)

if os.getenv("SERVE_WEB", "").strip().lower() in {"1", "true", "yes"} and os.path.isdir(WEB_OUT_DIR):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=WEB_OUT_DIR, html=True), name="web")
