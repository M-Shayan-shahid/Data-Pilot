"""Shared state and helpers for the API layer.

Keeps one in-process cache of built DataFrames and LangGraph instances, turns
DataFrames into JSON-safe payloads, and reuses the same cleaning/storage code as
the Streamlit app.
"""
from __future__ import annotations

import base64
import io
import math
import os
import re
import shutil
import threading
import time
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

import cleaning
import storage
import tools as T
import tools_general as G
from graph import ask, build_graph, restore_memory

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHARTS_ROOT = T.CHARTS_DIR
SAMPLE_CSV = os.path.join(BASE_DIR, "sales.csv")

SALES_EXAMPLES = [
    ("Top products", "What are my top 5 products by revenue?"),
    ("Profit margin", "What is my total profit and profit margin?"),
    ("Revenue forecast", "Forecast next week's revenue"),
    ("Revenue breakdown", "Show a pie chart of revenue by product"),
]

SALES_DASHBOARD = ["revenue_pie", "top_products", "monthly_trend", "weekday_sales"]

CHART_TITLES = {
    "top_products": "Revenue by product",
    "monthly_revenue": "Monthly revenue",
    "revenue_pie": "Revenue share by product",
    "category_pie": "Revenue share by category",
    "profit_by_product": "Profit by product",
    "monthly_trend": "Monthly trend",
    "revenue_vs_profit": "Revenue vs profit",
    "weekday_sales": "Revenue by day of week",
    "forecast": "Revenue forecast",
    "histogram": "Distribution",
    "box": "Spread",
    "scatter": "Relationship",
    "bar": "Average by category",
    "count_bar": "Rows by category",
    "pie": "Share",
    "correlation_heatmap": "Correlation heatmap",
}

FILL_LABELS = {
    "leave": "Leave as is",
    "drop_rows": "Drop rows with missing",
    "zero": "Fill with 0",
    "mean": "Fill with mean",
    "median": "Fill with median",
    "mode": "Fill with mode",
    "unknown": "Fill with Unknown",
    "custom": "Fill with custom value",
}
TYPE_LABELS = {"keep": "Keep", "text": "Text", "number": "Number", "datetime": "Date/time"}

# ---------------------------------------------------------------------------
# In-process caches (keyed by immutable, globally unique dataset version)
# ---------------------------------------------------------------------------
_frames: dict[int, pd.DataFrame] = {}
_frame_lock = threading.Lock()

_graphs: dict[str, dict[str, Any]] = {}
_graph_lock = threading.Lock()

_thread_locks: dict[str, threading.Lock] = {}
_thread_locks_lock = threading.Lock()

_dashboard_cache: dict[tuple[int, str], list[dict]] = {}
_dashboard_lock = threading.Lock()


def prune_charts(max_age_days: int = 7) -> None:
    """Remove per-session folders that nobody opened recently."""
    if not os.path.isdir(CHARTS_ROOT):
        return
    cutoff = time.time() - max_age_days * 86400
    for entry in os.scandir(CHARTS_ROOT):
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry.path, ignore_errors=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# JSON-safe conversions
# ---------------------------------------------------------------------------
def safe_value(value: Any) -> Any:
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (pd.Timestamp, datetime, date)):
        text = str(value)
        return text[:10] if " 00:00:00" in text else text
    if isinstance(value, (bool, int, str)):
        return value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def frame_preview(df: pd.DataFrame, limit: int = 12) -> dict:
    rows = [[safe_value(v) for v in row] for row in df.head(limit).itertuples(index=False, name=None)]
    return {"columns": [str(c) for c in df.columns], "rows": rows}


def csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def decode_data_url(url: str) -> bytes:
    if "," in url:
        url = url.split(",", 1)[1]
    return base64.b64decode(url)


def chart_payload(paths: list[str]) -> list[dict]:
    charts = []
    for path in dict.fromkeys(paths or []):
        if os.path.exists(path):
            with open(path, "rb") as handle:
                charts.append({"name": os.path.basename(path), "data_url": data_url(handle.read())})
    return charts


def chart_title(params: dict) -> str:
    kind = params.get("kind", "")
    base = CHART_TITLES.get(kind, kind.replace("_", " ").capitalize())
    parts = [str(params[key]) for key in ("x", "y", "hue") if params.get(key)]
    return f"{base} — {' / '.join(parts)}" if parts else base


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------
def invalidate_dataset(dataset_id: int) -> None:
    with _frame_lock:
        _frames.pop(dataset_id, None)
    with _graph_lock:
        for thread_id in [k for k, v in _graphs.items() if v["dataset_id"] == dataset_id]:
            _graphs.pop(thread_id, None)
    with _dashboard_lock:
        for key in [k for k in _dashboard_cache if k[0] == dataset_id]:
            _dashboard_cache.pop(key, None)


def dataset_frame(user_id: int, dataset_id: int) -> pd.DataFrame:
    # Cache keys are the globally unique dataset id, so ownership must be checked
    # before a cache hit; otherwise a second account could read a cached frame.
    if not storage.owns_dataset(user_id, dataset_id):
        raise ValueError("This dataset is no longer saved.")
    with _frame_lock:
        if dataset_id in _frames:
            return _frames[dataset_id]
    record = storage.get_dataset(user_id, dataset_id)  # raises ValueError when gone/foreign
    raw = pd.read_csv(io.BytesIO(record["csv"]))
    _, df = G.build_dataset(raw, record["mapping"], record["mode"])
    with _frame_lock:
        _frames[dataset_id] = df
    return df


def dataset_mode(user_id: int, dataset_id: int) -> str:
    return storage.get_dataset(user_id, dataset_id)["mode"]


def _fmt(value: float) -> str:
    return f"{value:,.0f}"


def dataset_kpis(df: pd.DataFrame, mode: str) -> tuple[list[dict], str]:
    if mode == "sales" and "revenue" in df.columns:
        revenue = float(df["revenue"].sum())
        kpis = [{"label": "Total revenue", "value": _fmt(revenue)}]
        if "profit" in df.columns:
            profit = float(df["profit"].sum())
            margin = profit / revenue * 100 if revenue else 0
            kpis.append({"label": "Total profit", "value": _fmt(profit), "hint": f"{margin:.1f}% margin"})
        else:
            kpis.append({"label": "Total profit", "value": "Not available"})
        kpis.append({"label": "Units sold", "value": _fmt(float(df["quantity"].sum()))})
        kpis.append({"label": "Products", "value": _fmt(float(df["product"].nunique()))})
        start, end = df["date"].min().date(), df["date"].max().date()
        subtitle = f"Sales analysis · {len(df):,} clean rows · {start} to {end}"
        return kpis, subtitle

    types = G.column_types(df)
    missing_pct = df.isna().sum().sum() / df.size * 100 if df.size else 0
    kpis = [
        {"label": "Rows", "value": f"{len(df):,}"},
        {"label": "Columns", "value": str(len(df.columns))},
        {"label": "Numeric / categorical", "value": f"{len(types['numeric'])} / {len(types['categorical'])}"},
        {"label": "Missing values", "value": f"{missing_pct:.1f}%"},
    ]
    return kpis, "General analysis"


def dataset_suggestions(df: pd.DataFrame, mode: str) -> list[dict]:
    if mode == "sales":
        pairs = SALES_EXAMPLES
    else:
        pairs = G.suggest_questions(df)
    suggestions = []
    for label, question in pairs:
        clean_label = re.sub(r"^[^\w]+\s*", "", label)  # drop emoji prefixes from general suggestions
        suggestions.append({"label": clean_label, "question": question})
    return suggestions


def columns_meta(df: pd.DataFrame) -> list[dict]:
    meta = []
    for column in df.columns:
        series = df[column]
        kind = cleaning._series_kind(series)
        allowed = cleaning.allowed_fill_keys(series)
        meta.append({
            "name": str(column),
            "kind": kind,
            "dtype": str(series.dtype),
            "missing": int(cleaning._is_blank(series).sum()),
            "fill_options": [{"value": key, "label": FILL_LABELS[key]} for key in allowed],
            "type_options": [{"value": key, "label": label} for key, label in TYPE_LABELS.items()],
        })
    return meta


def dataset_detail(user_id: int, dataset_id: int) -> dict:
    record = storage.get_dataset(user_id, dataset_id)
    df = dataset_frame(user_id, dataset_id)
    mode = record["mode"]
    versions = storage.list_dataset_versions(user_id, dataset_id)
    root_id = versions[0]["id"] if versions else dataset_id
    kpis, subtitle = dataset_kpis(df, mode)
    return {
        "id": record["id"],
        "name": record["name"],
        "mode": mode,
        "label": record.get("label") or "",
        "parent_id": record.get("parent_id"),
        "root_id": root_id,
        "rows": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "mapping": record["mapping"],
        "created_at": record["created_at"],
        "last_used": record["last_used"],
        "versions": [
            {"id": v["id"], "name": v["name"], "label": v["label"], "rows": v["n_rows"], "created_at": v["created_at"]}
            for v in versions
        ],
        "preview": frame_preview(df),
        "profile": cleaning.profile_data(df, mode),
        "columns_meta": columns_meta(df),
        "kpis": kpis,
        "subtitle": subtitle,
        "suggestions": dataset_suggestions(df, mode),
    }


def create_dataset(user_id: int, raw: pd.DataFrame, name: str,
                   mode: str = "auto", mapping: dict | None = None) -> int:
    data_mode, df = G.build_dataset(raw, mapping, mode)
    if data_mode == "sales" and not mapping:
        mapping = T.guess_mapping(raw)
    if data_mode == "general":
        mapping = None
    return storage.save_dataset(
        user_id, name, data_mode, mapping, csv_bytes(raw), len(df), label="upload"
    )


def ensure_sample(user_id: int) -> int | None:
    """Save the bundled sample CSV once per user and return its dataset id."""
    if not os.path.exists(SAMPLE_CSV):
        return None
    raw = pd.read_csv(SAMPLE_CSV)
    mode = G.detect_mode(raw)
    mapping = T.guess_mapping(raw) if mode == "sales" else None
    _, df = G.build_dataset(raw, mapping, mode)
    return storage.save_dataset(
        user_id, storage.SAMPLE_DATASET_NAME, mode, mapping, csv_bytes(raw), len(df),
        label="sample",
    )


def discard_sample(user_id: int, keep_id: int | None = None,
                   promote_name: str | None = None) -> None:
    """Delete the demo dataset (and its versions/chats/dashboards) for this user.

    Called after a successful upload so the workspace contains only the user's data.
    If the upload is byte-identical to the sample, its record is kept but promoted
    to a normal upload instead of being deleted.
    """
    for row in storage.list_sample_datasets(user_id):
        if row["id"] == keep_id:
            if promote_name:
                storage.mark_uploaded(user_id, keep_id, promote_name)
            continue
        invalidate_dataset(row["id"])
        try:
            storage.delete_dataset(user_id, row["id"])
        except ValueError:
            pass  # already removed by a concurrent request


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------
def _version_name(user_id: int, dataset_id: int, copy: bool = False) -> tuple[str, int | None, str]:
    record = storage.get_dataset(user_id, dataset_id)
    base = record["name"].split(" · cleaned")[0]
    versions = storage.list_dataset_versions(user_id, dataset_id)
    if copy:
        return f"{base} (cleaned copy)", None, "copy"
    return f"{base} · cleaned v{len(versions) + 1}", dataset_id, "cleaned"


def save_cleaned(user_id: int, dataset_id: int, cleaned_df: pd.DataFrame, config: dict,
                 conversation_id: int | None = None, copy: bool = False) -> dict:
    record = storage.get_dataset(user_id, dataset_id)
    mode = record["mode"]
    name, parent_id, label = _version_name(user_id, dataset_id, copy=copy)
    mapping = {str(c): str(c) for c in cleaned_df.columns} if mode == "sales" else None
    new_id = storage.save_dataset(
        user_id, name, mode, mapping, csv_bytes(cleaned_df), len(cleaned_df),
        parent_id=parent_id, label=label, cleaning_config=config,
    )
    stored = storage.get_dataset(user_id, new_id)
    if conversation_id and not copy:
        storage.set_conversation_dataset(user_id, conversation_id, new_id)
    return {"id": new_id, "name": stored["name"], "rows": int(len(cleaned_df)), "label": stored.get("label") or ""}


# ---------------------------------------------------------------------------
# Graph + charts
# ---------------------------------------------------------------------------
def _safe_thread_id(thread_id: str) -> str:
    """Keep client-provided thread ids inside the charts directory."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "", thread_id or "")[:64]
    return cleaned or "default"


def thread_lock(user_id: int, thread_id: str) -> threading.Lock:
    key = f"{user_id}:{thread_id}"
    with _thread_locks_lock:
        if key not in _thread_locks:
            _thread_locks[key] = threading.Lock()
        return _thread_locks[key]


def graph_for(user_id: int, thread_id: str, dataset_id: int, history: list[dict] | None = None):
    cache_key = f"{user_id}:{thread_id}"
    with _graph_lock:
        entry = _graphs.get(cache_key)
        if entry and entry["dataset_id"] == dataset_id:
            return entry["graph"]
        df = dataset_frame(user_id, dataset_id)
        mode = dataset_mode(user_id, dataset_id)
        chart_dir = os.path.join(CHARTS_ROOT, f"web-{user_id}-{_safe_thread_id(thread_id)}")
        graph = build_graph(df, mode, chart_dir)
        if history:
            restore_memory(graph, thread_id, history)
        _graphs[cache_key] = {"graph": graph, "dataset_id": dataset_id}
        return graph


def invalidate_thread(user_id: int, thread_id: str) -> None:
    with _graph_lock:
        _graphs.pop(f"{user_id}:{thread_id}", None)


def dashboard_charts(user_id: int, dataset_id: int, theme: str = "light") -> list[dict]:
    # The cache is keyed by dataset id only; verify ownership before returning it.
    if not storage.owns_dataset(user_id, dataset_id):
        raise ValueError("This dataset is no longer saved.")
    key = (dataset_id, theme)
    with _dashboard_lock:
        if key in _dashboard_cache:
            return _dashboard_cache[key]

    df = dataset_frame(user_id, dataset_id)
    mode = dataset_mode(user_id, dataset_id)
    out_dir = os.path.join(CHARTS_ROOT, f"dashboard-{dataset_id}-{theme}")
    charts: list[dict] = []
    with T._CHART_LOCK:
        T.set_chart_theme(theme)
        try:
            if mode == "sales":
                kinds = list(SALES_DASHBOARD)
                if "profit" in df.columns:
                    kinds += ["profit_by_product", "revenue_vs_profit"]
                if "category" in df.columns:
                    kinds.append("category_pie")
                for kind in kinds:
                    result = T.make_chart(df, kind=kind, out_dir=out_dir)
                    if "chart_path" in result:
                        charts.append({"title": chart_title({"kind": kind}), "path": result["chart_path"]})
            else:
                for params in G.suggest_dashboard(df):
                    result = G.make_general_chart(df, out_dir=out_dir, **params)
                    if "chart_path" in result:
                        charts.append({"title": chart_title(params), "path": result["chart_path"]})
        finally:
            T.set_chart_theme("light")  # chat charts always match the app's light theme

    payload = [
        {"title": item["title"], "data_url": data_url(open(item["path"], "rb").read())}
        for item in charts if os.path.exists(item["path"])
    ]
    with _dashboard_lock:
        _dashboard_cache[key] = payload
    return payload


def conversation_messages(user_id: int, conversation_id: int) -> list[dict]:
    messages = []
    for message in storage.get_messages(user_id, conversation_id):
        messages.append({
            "role": message["role"],
            "content": message["content"],
            "agents": message.get("agents") or [],
            "charts": [{"name": f"chart-{i}", "data_url": data_url(image)}
                       for i, image in enumerate(message.get("charts") or [])],
        })
    return messages


def save_turn(user_id: int, conversation_id: int | None, dataset_id: int, question: str,
              answer: str, agents: list[str], chart_bytes: list[bytes]) -> int:
    if conversation_id is None:
        conversation_id = storage.create_conversation(user_id, dataset_id, question)
    else:
        storage.set_conversation_dataset(user_id, conversation_id, dataset_id)
    storage.add_message(user_id, conversation_id, "user", question)
    storage.add_message(user_id, conversation_id, "assistant", answer, agents, chart_bytes)
    return conversation_id


def run_chat(user_id: int, dataset_id: int, thread_id: str,
             conversation_id: int | None, question: str) -> dict:
    question = (question or "").strip()
    if not question:
        raise ValueError("Please type a question.")
    if len(question) > 2000:
        raise ValueError("That question is too long. Please keep it under 2000 characters.")

    lock = thread_lock(user_id, thread_id)
    with lock:
        history = None
        if conversation_id:
            history = [{"role": m["role"], "content": m["content"]}
                       for m in storage.get_messages(user_id, conversation_id)]
        graph = graph_for(user_id, thread_id, dataset_id, history=history)
        result = ask(graph, question, thread_id)

        pairs: list[tuple[str, bytes]] = []
        for path in result["charts"]:
            if os.path.exists(path):
                with open(path, "rb") as handle:
                    pairs.append((os.path.basename(path), handle.read()))

        saved_id = save_turn(user_id, conversation_id, dataset_id, question,
                             result["answer"], result["agents"],
                             [image for _, image in pairs])

    return {
        "conversation_id": saved_id,
        "answer": result["answer"],
        "agents": result["agents"],
        "charts": [{"name": name, "data_url": data_url(image)} for name, image in pairs],
    }
