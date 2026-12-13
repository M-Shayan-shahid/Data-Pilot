"""
app.py - Streamlit interface for Data Pilot.
Run with: streamlit run app.py

Works with sales CSVs (sales mode) and with any other CSV such as tips.csv or
diamonds.csv (general mode). The mode is detected automatically.
"""
import hashlib
import io
import os
import secrets
import shutil
import time
import uuid

import pandas as pd
import streamlit as st

import auth
import tools as T
import cleaning
import storage
import tools_general as G
from graph import ask, build_graph, restore_memory

st.set_page_config(page_title="Data Pilot", page_icon="📊", layout="wide")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_CSV = os.path.join(BASE_DIR, "sales.csv")


def prune_charts(max_age_days=7):
    """Remove legacy chart files and per-session folders that nobody opened recently."""
    charts_dir = T.CHARTS_DIR
    if not os.path.isdir(charts_dir):
        return
    cutoff = time.time() - max_age_days * 86400
    for entry in os.scandir(charts_dir):
        try:
            if entry.is_file() and entry.name.endswith(".png"):
                os.remove(entry.path)  # charts from before per-session folders existed
            elif entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry.path, ignore_errors=True)
        except OSError:
            pass


storage.init_db()  # creates analyst.db the first time and applies migrations
prune_charts()


# ---------------------------------------------------------------
# The legacy Streamlit UI is single-user. Give it its own account so the
# multi-user storage layer can stay strict about ownership without rewriting
# every call below. The Next.js app is where real sign-up/sign-in lives.
# ---------------------------------------------------------------
STREAMLIT_USER_EMAIL = "streamlit@data-pilot.invalid"


def _streamlit_user_id():
    account = storage.find_user_by_email(STREAMLIT_USER_EMAIL)
    if account is None:
        account = auth.create_user(
            STREAMLIT_USER_EMAIL, "Streamlit user", secrets.token_urlsafe(24)
        )
    return account["id"]


class _UserScopedStorage:
    """Small adapter that injects the Streamlit account into every storage call."""

    def __init__(self, module, user_id):
        self._module = module
        self._user_id = user_id

    def __getattr__(self, name):
        attribute = getattr(self._module, name)
        if not callable(attribute) or name.startswith("_"):
            return attribute

        def scoped(*args, **kwargs):
            return attribute(self._user_id, *args, **kwargs)

        return scoped


storage = _UserScopedStorage(storage, _streamlit_user_id())

# ---------------------------------------------------------------
# THEMES (light and dark)
# ---------------------------------------------------------------
UI_THEMES = {
    "light": {
        "BG": "#F4F5F7",
        "SURFACE": "#FFFFFF",
        "SURFACE_ALT": "#F1F2F4",
        "TEXT": "#191825",
        "MUTED": "#6C6C7E",
        "BORDER": "#DEE1E6",
        "ACCENT": "#3A3466",
        "ACCENT_SOFT": "#E9E6F2",
        "ACCENT_WARM": "#8B5E76",
        "SHADOW": "rgba(25, 24, 37, 0.07)",
    },
    "dark": {
        "BG": "#141226",
        "SURFACE": "#1B1930",
        "SURFACE_ALT": "#232045",
        "TEXT": "#F4F5F7",
        "MUTED": "#A9AABC",
        "BORDER": "#332F52",
        "ACCENT": "#B4BFD6",
        "ACCENT_SOFT": "#2A2750",
        "ACCENT_WARM": "#C08FA8",
        "SHADOW": "rgba(0, 0, 0, 0.40)",
    },
}

CSS_TEMPLATE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,500;8..60,600;8..60,700&family=Source+Sans+3:wght@400;500;600;700&display=swap');
#MainMenu, footer {visibility: hidden;}
[data-testid="stHeader"] {background: transparent;}
[data-testid="stToolbar"] {right: 1rem;}
.block-container {padding-top: 2.2rem; padding-bottom: 2.5rem; max-width: 1280px;}
.stApp {background: __BG__;}
html, body, .stApp, [data-testid="stAppViewContainer"] {font-family: 'Source Sans 3', -apple-system, BlinkMacSystemFont, sans-serif;}
.stApp p, .stApp li, .stApp label, .stApp span, .stApp div {color: __TEXT__;}
.stApp h1, .stApp h2, .stApp h3 {font-family: 'Source Serif 4', Georgia, serif; color: __TEXT__; letter-spacing: -0.01em;}
.stApp h4, .stApp h5, .stApp h6 {font-family: 'Source Sans 3', sans-serif; color: __TEXT__;}
.stApp [data-testid="stCaptionContainer"] p, .stApp small {color: __MUTED__ !important;}

/* Sidebar */
[data-testid="stSidebar"] {background: __SURFACE__; border-right: 1px solid __BORDER__;}
[data-testid="stSidebar"] .block-container {padding-top: 1.6rem;}
[data-testid="stSidebar"] h3 {font-size: 1.35rem; margin-bottom: 0.25rem;}
[data-testid="stSidebar"] hr {margin: 1rem 0; border-color: __BORDER__;}

/* Metrics */
[data-testid="stMetric"] {
    background: __SURFACE__;
    border: 1px solid __BORDER__;
    border-top: 3px solid __ACCENT_WARM__;
    border-radius: 4px;
    padding: 18px 20px;
    box-shadow: 0 2px 8px __SHADOW__;
}
[data-testid="stMetricLabel"] p {
    color: __MUTED__ !important;
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    font-family: 'Source Sans 3', sans-serif;
}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] div {
    color: __TEXT__ !important;
    font-weight: 600;
    font-family: 'Source Serif 4', Georgia, serif;
    font-size: 1.9rem;
}

/* Inputs */
.stApp button p {color: inherit !important;}
.stButton > button, .stDownloadButton > button {
    background: __SURFACE__;
    color: __TEXT__ !important;
    border: 1px solid __BORDER__;
    border-radius: 4px;
    font-weight: 600;
    font-family: 'Source Sans 3', sans-serif;
    padding: 0.45rem 0.9rem;
    transition: all 0.15s ease;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    border-color: __ACCENT__;
    color: __ACCENT__ !important;
    background: __ACCENT_SOFT__;
}
.stButton > button[kind="primary"], .stButton > button[data-testid="stBaseButton-primary"] {
    background: __ACCENT__ !important;
    border-color: __ACCENT__ !important;
    color: #FFFFFF !important;
    box-shadow: none;
}
.stButton > button[kind="primary"] p, .stButton > button[data-testid="stBaseButton-primary"] p {color: #FFFFFF !important;}
.stButton > button[kind="primary"]:hover, .stButton > button[data-testid="stBaseButton-primary"]:hover {
    background: __ACCENT_WARM__ !important;
    border-color: __ACCENT_WARM__ !important;
    color: #FFFFFF !important;
}
[data-baseweb="select"] > div {
    background: __SURFACE__;
    border-color: __BORDER__;
    border-radius: 4px;
    min-height: 42px;
}
[data-baseweb="select"] div, [data-baseweb="select"] span {color: __TEXT__ !important;}
[data-baseweb="popover"] ul, [data-baseweb="popover"] li {background: __SURFACE__ !important; color: __TEXT__ !important;}
[data-baseweb="popover"] li:hover {background: __ACCENT_SOFT__ !important;}
[data-testid="stFileUploaderDropzone"] {
    background: __SURFACE_ALT__;
    border: 1px dashed __BORDER__;
    border-radius: 4px;
    padding: 0.75rem;
}
[data-testid="stFileUploaderDropzone"] div, [data-testid="stFileUploaderDropzone"] small, [data-testid="stFileUploaderDropzone"] span {color: __MUTED__ !important;}

/* Containers */
[data-testid="stExpander"] {
    background: __SURFACE__;
    border: 1px solid __BORDER__;
    border-radius: 4px;
    box-shadow: 0 1px 3px __SHADOW__;
}
[data-testid="stAlert"], [data-testid="stAlertContainer"] {
    background: __ACCENT_SOFT__;
    border: 1px solid __BORDER__;
    border-radius: 4px;
}
[data-testid="stChatMessage"] {
    background: __SURFACE__;
    border: 1px solid __BORDER__;
    border-radius: 4px;
    padding: 16px 18px;
    margin-bottom: 12px;
    box-shadow: 0 1px 3px __SHADOW__;
}
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p {line-height: 1.65;}
[data-testid="stBottom"], [data-testid="stBottom"] > div {background: __BG__;}
[data-testid="stChatInput"] {
    background: __SURFACE__;
    border: 1px solid __BORDER__;
    border-radius: 4px;
    box-shadow: 0 1px 4px __SHADOW__;
}
[data-testid="stChatInput"] textarea {color: __TEXT__ !important; background: transparent; font-family: 'Source Sans 3', sans-serif;}
[data-testid="stTable"] table {background: __SURFACE__; border-radius: 4px; border: 1px solid __BORDER__;}
[data-testid="stTable"] th {
    color: __MUTED__ !important;
    border-color: __BORDER__ !important;
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    background: __SURFACE_ALT__ !important;
}
[data-testid="stTable"] td {color: __TEXT__ !important; border-color: __BORDER__ !important;}
[data-testid="stImage"] img {border-radius: 4px; border: 1px solid __BORDER__; box-shadow: 0 2px 8px __SHADOW__;}
hr {border-color: __BORDER__;}

/* Hero */
.hero {
    background: __SURFACE__;
    border: 1px solid __BORDER__;
    border-top: 4px solid __ACCENT__;
    border-radius: 4px;
    padding: 28px 32px 24px 32px;
    margin-bottom: 22px;
    box-shadow: 0 2px 10px __SHADOW__;
}
.hero-eyebrow {
    color: __ACCENT_WARM__;
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    margin-bottom: 10px;
    font-family: 'Source Sans 3', sans-serif;
}
.hero-title {
    color: __TEXT__;
    font-size: 2.2rem;
    font-weight: 600;
    font-family: 'Source Serif 4', Georgia, serif;
    line-height: 1.2;
    margin: 0;
}
.hero-sub {
    color: __MUTED__;
    font-size: 1.02rem;
    margin-top: 10px;
    max-width: 760px;
    line-height: 1.7;
    font-family: 'Source Sans 3', sans-serif;
}
.hero-divider {height: 1px; background: __BORDER__; margin: 18px 0 14px 0;}
.hero-badge {
    display: inline-block;
    background: transparent;
    color: __MUTED__;
    border: 1px solid __BORDER__;
    border-radius: 3px;
    padding: 4px 10px;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.03em;
    margin: 0 8px 6px 0;
    font-family: 'Source Sans 3', sans-serif;
}

/* Step cards */
.step-card {
    background: __SURFACE__;
    border: 1px solid __BORDER__;
    border-radius: 4px;
    padding: 22px 20px;
    height: 100%;
    box-shadow: 0 1px 4px __SHADOW__;
    min-height: 150px;
}
.step-num {
    color: __ACCENT_WARM__;
    font-weight: 700;
    font-size: 0.74rem;
    letter-spacing: 0.1em;
    font-family: 'Source Sans 3', sans-serif;
    margin-bottom: 10px;
}
.step-title {
    color: __TEXT__;
    font-weight: 600;
    font-size: 1.2rem;
    margin: 0 0 8px 0;
    font-family: 'Source Serif 4', Georgia, serif;
    line-height: 1.3;
}
.step-text {color: __MUTED__; font-size: 0.94rem; line-height: 1.65; font-family: 'Source Sans 3', sans-serif;}

/* Section labels */
.section-label {
    color: __MUTED__;
    font-size: 0.76rem;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    margin: 6px 0 10px 0;
    font-family: 'Source Sans 3', sans-serif;
}
</style>
"""


def apply_theme(theme):
    css = CSS_TEMPLATE
    for key, value in UI_THEMES[theme].items():
        css = css.replace(f"__{key}__", value)
    st.markdown(css, unsafe_allow_html=True)


# ---------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------
LABELS = {
    "date": "Date column",
    "product": "Product column",
    "quantity": "Quantity column",
    "unit_price": "Unit price column",
    "unit_cost": "Unit cost column (optional)",
    "category": "Category column (optional)",
}

DATA_TYPES = {"Auto-detect": "auto", "Sales data": "sales", "General data": "general"}

FILL_ACTIONS = {
    "Leave as is": "leave",
    "Drop rows with missing": "drop_rows",
    "Fill with 0": "zero",
    "Fill with mean": "mean",
    "Fill with median": "median",
    "Fill with mode": "mode",
    "Fill with Unknown": "unknown",
    "Fill with custom value": "custom",
}
TYPE_ACTIONS = {"Keep": "keep", "Text": "text", "Number": "number", "Date/time": "datetime"}
FILL_LABELS = {value: label for label, value in FILL_ACTIONS.items()}

CHAT_VIEW = "Chat assistant"
DASHBOARD_VIEW = "Dashboard"
CLEANING_VIEW = "Data cleaning"
HISTORY_VIEW = "History"
VIEWS = [CHAT_VIEW, DASHBOARD_VIEW, CLEANING_VIEW, HISTORY_VIEW]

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


def new_thread_id():
    return str(uuid.uuid4())


def chart_dir_for(thread_id):
    return os.path.join(T.CHARTS_DIR, thread_id)


def activate(df, data_mode, graph, name, dataset_id, original_df=None,
             root_dataset_id=None, thread_id=None, base_name=None):
    """Make a dataset the active one and start with an empty conversation."""
    thread_id = thread_id or new_thread_id()
    st.session_state.df = df
    st.session_state.original_df = df.copy() if original_df is None else original_df.copy()
    st.session_state.mode = data_mode
    st.session_state.graph = graph
    st.session_state.source_name = name
    st.session_state.base_name = base_name or name
    st.session_state.dataset_id = dataset_id
    st.session_state.root_dataset_id = root_dataset_id or dataset_id
    st.session_state.thread_id = thread_id
    st.session_state.chart_dir = chart_dir_for(thread_id)
    st.session_state.dataset_label = ""
    st.session_state.conversation_id = None  # saved in the database after the first question
    st.session_state.chat = []
    st.session_state.cleaning_log = []
    # Never carry a preview, question or cached chart to another dataset.
    for key in ("cleaning_preview", "cleaning_changes", "pending_question", "dashboard_cache"):
        st.session_state.pop(key, None)


def load_dataset(raw, mapping, name, mode="auto"):
    """Clean the data, build the LangGraph agent, save the dataset in the database and activate it."""
    data_mode, df = G.build_dataset(raw, mapping, mode)
    thread_id = new_thread_id()
    graph = build_graph(df, data_mode, chart_dir_for(thread_id))  # build first, so a failure keeps the old dataset
    if data_mode == "sales" and not mapping:
        mapping = T.guess_mapping(raw)
    dataset_id = storage.save_dataset(name, data_mode, mapping, raw.to_csv(index=False).encode("utf-8"), len(df))
    activate(df, data_mode, graph, name, dataset_id, original_df=df, thread_id=thread_id, base_name=name)


def identity_mapping(df):
    return {str(c): str(c) for c in df.columns}


def save_cleaned_version(cleaned_df, cleaning_config):
    """Persist cleaned data as a new dataset version and point the session (and its chat) at it."""
    data_mode = st.session_state.mode
    base = st.session_state.get("base_name") or st.session_state.source_name
    root_id = st.session_state.get("root_dataset_id") or st.session_state.dataset_id
    try:
        versions = storage.list_dataset_versions(root_id)
    except Exception:
        versions = []
    name = f"{base} · cleaned v{len(versions) + 1}"
    mapping = identity_mapping(cleaned_df) if data_mode == "sales" else None
    new_id = storage.save_dataset(
        name,
        data_mode,
        mapping,
        cleaned_df.to_csv(index=False).encode("utf-8"),
        len(cleaned_df),
        parent_id=st.session_state.dataset_id,
        label="cleaned",
        cleaning_config=cleaning_config,
    )
    # save_dataset does not store the same content twice: reuse the existing version's name
    try:
        saved_name = storage.get_dataset(new_id)["name"]
    except Exception:
        saved_name = name
    if st.session_state.get("conversation_id"):
        storage.set_conversation_dataset(st.session_state.conversation_id, new_id)
    st.session_state.dataset_id = new_id
    st.session_state.dataset_label = saved_name
    return new_id


def root_snapshot(dataset_id, current_df):
    """The original (uncleaned) data for a dataset version, plus the lineage root id.

    Opening a cleaned version must not make Reset to original point at the cleaned data.
    """
    try:
        versions = storage.list_dataset_versions(dataset_id)
    except Exception:
        versions = []
    if not versions:
        return current_df, dataset_id
    root_id = versions[0]["id"]
    if root_id == dataset_id:
        return current_df, root_id
    record = storage.get_dataset(root_id)
    raw = pd.read_csv(io.BytesIO(record["csv"]))
    _, root_df = G.build_dataset(raw, record["mapping"], record["mode"])
    return root_df, root_id


def notify(kind, text):
    st.session_state.notice = (kind, text)


def open_dataset(dataset_id):
    """Button callback: load a saved dataset again."""
    try:
        record = storage.get_dataset(dataset_id)
        raw = pd.read_csv(io.BytesIO(record["csv"]))
        data_mode, df = G.build_dataset(raw, record["mapping"], record["mode"])
        thread_id = new_thread_id()
        graph = build_graph(df, data_mode, chart_dir_for(thread_id))
        base_name = record["name"].split(" · cleaned")[0]
        original_df, root_id = root_snapshot(dataset_id, df)
        activate(df, data_mode, graph, record["name"], dataset_id, original_df=original_df,
                 root_dataset_id=root_id, thread_id=thread_id, base_name=base_name)
        st.session_state.dataset_label = record["name"] if record.get("label") == "cleaned" else ""
        st.session_state.view = CHAT_VIEW
        notify("success", f"Loaded {record['name']}.")
    except Exception as e:
        notify("error", f"Could not load the dataset: {e}")


def open_conversation(conversation_id):
    """Button callback: reopen a saved conversation with its charts and its memory."""
    try:
        conversation = storage.get_conversation(conversation_id)
        record = storage.get_dataset(conversation["dataset_id"])
        raw = pd.read_csv(io.BytesIO(record["csv"]))
        data_mode, df = G.build_dataset(raw, record["mapping"], record["mode"])
        thread_id = f"conversation-{conversation_id}"
        graph = build_graph(df, data_mode, chart_dir_for(thread_id))
        messages = storage.get_messages(conversation_id)
        base_name = record["name"].split(" · cleaned")[0]
        original_df, root_id = root_snapshot(conversation["dataset_id"], df)
        activate(df, data_mode, graph, record["name"], conversation["dataset_id"], original_df=original_df,
                 root_dataset_id=root_id, thread_id=thread_id, base_name=base_name)
        st.session_state.dataset_label = record["name"] if record.get("label") == "cleaned" else ""
        st.session_state.conversation_id = conversation_id
        st.session_state.chat = messages
        restore_memory(graph, st.session_state.thread_id, messages)  # the agents remember the old chat
        st.session_state.view = CHAT_VIEW
    except Exception as e:
        notify("error", f"Could not open the conversation: {e}")


def ask_remove(kind, item_id, label):
    """Button callback: ask for confirmation before deleting anything."""
    st.session_state.confirm_delete = {"kind": kind, "id": item_id, "label": label}


def remove(kind, item_id):
    """Button callback: delete a saved conversation, dashboard or dataset."""
    try:
        if kind == "conversation":
            storage.delete_conversation(item_id)
            if st.session_state.get("conversation_id") == item_id:
                st.session_state.conversation_id = None
                st.session_state.chat = []
        elif kind == "dashboard":
            storage.delete_dashboard(item_id)
        elif kind == "dataset":
            storage.delete_dataset(item_id)
    except Exception as e:
        notify("error", f"Could not delete it: {e}")


def save_turn(question, answer, agents, charts):
    """Save one question and its answer in the database."""
    try:
        if st.session_state.get("conversation_id") is None:
            st.session_state.conversation_id = storage.create_conversation(st.session_state.dataset_id, question)
        conversation_id = st.session_state.conversation_id
        storage.add_message(conversation_id, "user", question)
        storage.add_message(conversation_id, "assistant", answer, agents, charts)
    except Exception as e:
        st.warning(f"This message could not be saved to the history: {e}")


def apply_cleaned_dataframe(cleaned_df, note="Applied data cleaning."):
    """Replace the active dataframe and rebuild the agent graph to use it."""
    data_mode = st.session_state.mode
    graph = build_graph(cleaned_df, data_mode, st.session_state.get("chart_dir"))
    st.session_state.df = cleaned_df
    st.session_state.graph = graph
    # Rebuild resets in-memory graph state; restore chat context for follow-up questions.
    restore_memory(graph, st.session_state.thread_id, st.session_state.chat)
    log = st.session_state.get("cleaning_log") or []
    st.session_state.cleaning_log = log + [note]


def chart_title(params):
    """Readable title for a dashboard chart, for example 'Relationship — carat / price'."""
    kind = params.get("kind", "")
    base = CHART_TITLES.get(kind, kind.replace("_", " ").capitalize())
    parts = [str(params[key]) for key in ("x", "y", "hue") if params.get(key)]
    return f"{base} — {' / '.join(parts)}" if parts else base


def show_images(items):
    """Show (title, image) pairs in two columns."""
    for i in range(0, len(items), 2):
        for col, (title, image) in zip(st.columns(2), items[i:i + 2]):
            with col:
                if image:
                    st.image(image)
                else:
                    st.info(f"Chart '{title}' is not available for this data.")


def _chart_bytes(result):
    if "error" in result:
        return None
    with open(result["chart_path"], "rb") as f:
        return f.read()


@st.cache_data(show_spinner=False)
def to_csv_bytes(data):
    return data.to_csv(index=False).encode("utf-8")


def dashboard_images(df, data_mode, theme):
    """Draw the dashboard charts once per dataset version and theme."""
    cache_key = (st.session_state.dataset_id, theme)
    cached = st.session_state.get("dashboard_cache")
    if cached and cached.get("key") == cache_key:
        return cached["images"]

    T.set_chart_theme(theme)
    out_dir = os.path.join(st.session_state.chart_dir, "dashboard")
    images = []
    if data_mode == "sales":
        kinds = list(SALES_DASHBOARD)
        if "profit" in df.columns:
            kinds += ["profit_by_product", "revenue_vs_profit"]
        if "category" in df.columns:
            kinds.append("category_pie")
        for kind in kinds:
            images.append((chart_title({"kind": kind}),
                           _chart_bytes(T.make_chart(df, kind=kind, out_dir=out_dir))))
    else:
        for params in G.suggest_dashboard(df):
            images.append((chart_title(params),
                           _chart_bytes(G.make_general_chart(df, out_dir=out_dir, **params))))
    st.session_state.dashboard_cache = {"key": cache_key, "images": images}
    return images


def hero():
    st.markdown(
        '<div class="hero">'
        '<div class="hero-eyebrow">Business Intelligence Workspace</div>'
        '<div class="hero-title">Data Pilot</div>'
        '<div class="hero-sub">A clear, reliable workspace for exploring your data. Upload a CSV, ask questions in plain English, and review answers, charts, and forecasts in one place.</div>'
        '<div class="hero-divider"></div>'
        '<span class="hero-badge">LangGraph</span><span class="hero-badge">Multi-agent analysis</span>'
        '<span class="hero-badge">Tool-assisted</span><span class="hero-badge">Conversation memory</span>'
        '<span class="hero-badge">Guardrails</span><span class="hero-badge">Automatic data detection</span>'
        '</div>',
        unsafe_allow_html=True,
    )


def onboarding():
    steps = [
        ("01", "Upload your data", "Provide a sales CSV or any other table, such as tips, diamonds, or customer records."),
        ("02", "Confirm the data type", "The app detects sales data automatically. You can review or adjust the selection in the sidebar."),
        ("03", "Ask and review", "Use the chat for guided analysis, or open the dashboard for a clear visual overview."),
    ]
    for col, (num, title, text) in zip(st.columns(3), steps):
        col.markdown(
            f'<div class="step-card"><div class="step-num">STEP {num}</div>'
            f'<div class="step-title">{title}</div><div class="step-text">{text}</div></div>',
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------
# SIDEBAR: theme, data loading, data type, column mapping
# ---------------------------------------------------------------
with st.sidebar:
    st.markdown("### Analyst Workspace")
    st.caption("Configure your data and analysis settings.")
    dark = st.toggle("Dark mode", value=False, key="dark_mode")

theme = "dark" if dark else "light"
apply_theme(theme)
T.set_chart_theme(theme)

# Auto-load the sample data on the first run
if "df" not in st.session_state and os.path.exists(SAMPLE_CSV):
    try:
        load_dataset(pd.read_csv(SAMPLE_CSV), None, "sales.csv (sample data)")
    except Exception as e:
        st.sidebar.error(f"Could not load the sample data: {e}")

with st.sidebar:
    st.divider()
    st.markdown("#### 1. Data")
    uploaded = st.file_uploader("Upload a CSV file", type=["csv"])

    source, source_name = None, None
    if uploaded is not None:
        source, source_name = uploaded, uploaded.name
    elif os.path.exists(SAMPLE_CSV):
        source, source_name = SAMPLE_CSV, "sales.csv (sample data)"

    raw = None
    if source is not None:
        try:
            if hasattr(source, "seek"):
                source.seek(0)
            raw = pd.read_csv(source)
        except Exception as e:
            st.error(f"Could not read this CSV: {e}")
    else:
        st.warning("Please upload a CSV file.")

    if raw is not None:
        st.markdown("#### 2. Data type")
        choice = st.selectbox(
            "Data type", list(DATA_TYPES), key=f"dtype_{source_name}", label_visibility="collapsed"
        )
        chosen = DATA_TYPES[choice]
        effective = G.detect_mode(raw) if chosen == "auto" else chosen
        st.caption("Sales analysis mode" if effective == "sales" else "General data analysis mode")

        mapping = None
        if effective == "sales":
            with st.expander("Column mapping", expanded=uploaded is not None):
                guess = T.guess_mapping(raw)
                columns = list(raw.columns)
                mapping = {}
                for std in T.REQUIRED + T.OPTIONAL:
                    options = columns if std in T.REQUIRED else ["(none)"] + columns
                    default = guess.get(std)
                    index = options.index(default) if default in options else 0
                    picked = st.selectbox(LABELS[std], options, index=index, key=f"map_{std}_{source_name}")
                    if picked != "(none)":
                        mapping[std] = picked

        if st.button("Load data", type="primary"):
            if mapping is not None and len(set(mapping.values())) != len(mapping):
                st.error("Each CSV column can be used only once. Please check your mapping.")
            else:
                try:
                    load_dataset(raw, mapping, source_name, effective)
                    st.success("Data loaded.")
                except Exception as e:
                    st.error(str(e))

    if "df" in st.session_state:
        st.divider()
        st.markdown("#### Workspace")
        st.caption(f"Active dataset: {st.session_state.source_name}")
        if st.session_state.get("dataset_label"):
            st.caption(f"Version: {st.session_state.dataset_label}")
        if st.button("New conversation", width="stretch"):
            thread_id = new_thread_id()
            st.session_state.thread_id = thread_id  # new thread means fresh memory
            st.session_state.chart_dir = chart_dir_for(thread_id)
            st.session_state.graph = build_graph(
                st.session_state.df, st.session_state.mode, st.session_state.chart_dir
            )
            st.session_state.conversation_id = None
            st.session_state.chat = []
            st.session_state.pop("dashboard_cache", None)
            st.rerun()

# ---------------------------------------------------------------
# MAIN AREA
# ---------------------------------------------------------------
hero()

notice = st.session_state.pop("notice", None)
if notice:
    (st.error if notice[0] == "error" else st.success)(notice[1])

if "df" not in st.session_state:
    onboarding()
    st.stop()

df = st.session_state.df
data_mode = st.session_state.mode

# KPI cards
st.markdown('<div class="section-label">Overview</div>', unsafe_allow_html=True)
k1, k2, k3, k4 = st.columns(4)
if data_mode == "sales":
    revenue = df["revenue"].sum()
    k1.metric("Total revenue", f"{revenue:,.0f}")
    if "profit" in df.columns:
        margin = df["profit"].sum() / revenue * 100 if revenue else 0
        k2.metric("Total profit", f"{df['profit'].sum():,.0f}", delta=f"{margin:.1f}% margin", delta_color="off")
    else:
        k2.metric("Total profit", "Not available")
    k3.metric("Units sold", f"{df['quantity'].sum():,.0f}")
    k4.metric("Products", df["product"].nunique())
    st.caption(f"Sales analysis  ·  {len(df):,} clean rows  ·  {df['date'].min().date()} to {df['date'].max().date()}")
else:
    types = G.column_types(df)
    missing_percent = df.isna().sum().sum() / df.size * 100 if df.size else 0
    k1.metric("Rows", f"{len(df):,}")
    k2.metric("Columns", len(df.columns))
    k3.metric("Numeric / categorical", f"{len(types['numeric'])} / {len(types['categorical'])}")
    k4.metric("Missing values", f"{missing_percent:.1f}%")
    st.caption(f"General analysis  ·  {st.session_state.source_name}")

st.markdown("<div style='height: 0.35rem'></div>", unsafe_allow_html=True)
view = st.radio(
    "View",
    VIEWS,
    horizontal=True,
    label_visibility="collapsed",
    key="view",
)

# ---------------------------------------------------------------
# CHAT VIEW
# ---------------------------------------------------------------
if view == CHAT_VIEW:
    examples = SALES_EXAMPLES if data_mode == "sales" else G.suggest_questions(df)
    st.markdown('<div class="section-label">Suggested questions</div>', unsafe_allow_html=True)
    for col, (label, example) in zip(st.columns(len(examples)), examples):
        if col.button(label, key=f"example_{label}", width="stretch"):
            st.session_state.pending_question = example

    for message in st.session_state.chat:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            for image_bytes in message.get("charts", []):
                st.image(image_bytes)
            if message.get("agents"):
                st.caption("Agents used: " + ", ".join(message["agents"]))

    typed = st.chat_input("Ask about your data...")
    question = typed or st.session_state.pop("pending_question", None)

    if question:
        st.session_state.chat.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Analysing your data..."):
                result = ask(st.session_state.graph, question, st.session_state.thread_id)
            st.markdown(result["answer"])

            chart_bytes = []
            for path in result["charts"]:
                if os.path.exists(path):
                    with open(path, "rb") as f:
                        chart_bytes.append(f.read())
            for image_bytes in chart_bytes:
                st.image(image_bytes)
            if any("forecast" in os.path.basename(path) for path in result["charts"]):
                st.caption("Forecast = 14-day moving average projection. Treat it as a rough estimate, not a guarantee.")
            if result["agents"]:
                st.caption("Agents used: " + ", ".join(result["agents"]))

        st.session_state.chat.append({
            "role": "assistant",
            "content": result["answer"],
            "charts": chart_bytes,
            "agents": result["agents"],
        })
        save_turn(question, result["answer"], result["agents"], chart_bytes)

# ---------------------------------------------------------------
# DASHBOARD VIEW
# ---------------------------------------------------------------
elif view == DASHBOARD_VIEW:
    images = dashboard_images(df, data_mode, theme)

    if not images:
        st.info("There are not enough numeric or categorical columns to build a dashboard.")
    show_images(images)

    st.divider()
    st.markdown('<div class="section-label">Save and export</div>', unsafe_allow_html=True)
    dashboard_name = st.text_input(
        "Dashboard name",
        value=f"{st.session_state.source_name} dashboard",
        key=f"dashboard_name_{st.session_state.dataset_id}",
    )
    action_col, download_col = st.columns([1, 1])
    if action_col.button("Save dashboard", width="stretch"):
        charts_to_save = [(title, image) for title, image in images if image]
        if not charts_to_save:
            st.warning("There are no charts to save.")
        else:
            try:
                storage.save_dashboard(st.session_state.dataset_id, dashboard_name, charts_to_save)
                st.success("Dashboard saved. You can find it in the History view.")
            except Exception as e:
                st.error(f"Could not save the dashboard: {e}")

    download_col.download_button(
        "Download cleaned data",
        to_csv_bytes(df),
        file_name="cleaned_data.csv",
        mime="text/csv",
        width="stretch",
    )
    with st.expander("Preview data"):
        preview = df.head(10).copy()
        for col in preview.columns:
            if pd.api.types.is_datetime64_any_dtype(preview[col]):
                preview[col] = preview[col].dt.date
        st.table(preview.reset_index(drop=True))

# ---------------------------------------------------------------
# DATA CLEANING VIEW
# ---------------------------------------------------------------
elif view == CLEANING_VIEW:
    st.markdown('<div class="section-label">Data quality</div>', unsafe_allow_html=True)
    report = cleaning.profile_data(df, data_mode)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Rows", f"{report['rows']:,}")
    c2.metric("Columns", f"{report['columns']:,}")
    c3.metric("Duplicate rows", f"{report['duplicate_rows']:,}")
    c4.metric("Missing values", f"{report['missing_pct']:.1f}%")
    c5.metric("Quality score", f"{report['quality_score']:.0f}/100")

    if data_mode == "sales":
        st.caption("Sales mode: required columns (date, product, quantity, unit_price) are protected during cleaning.")

    report_df = pd.DataFrame(report["column_report"])
    display_report = report_df[[
        "column", "dtype", "missing", "missing_pct", "unique", "issue", "suggested"
    ]].copy()
    display_report["missing_pct"] = display_report["missing_pct"].map(lambda v: f"{v:.1f}%")
    display_report = display_report.rename(columns={
        "column": "Column",
        "dtype": "Type",
        "missing": "Missing",
        "missing_pct": "Missing %",
        "unique": "Unique values",
        "issue": "Issue",
        "suggested": "Suggestion",
    })
    st.dataframe(display_report, width="stretch", hide_index=True)

    st.divider()
    st.markdown('<div class="section-label">Cleaning actions</div>', unsafe_allow_html=True)

    action_a, action_b, action_c = st.columns(3)
    remove_duplicates = action_a.checkbox("Remove duplicate rows", value=report["duplicate_rows"] > 0)
    trim_text = action_b.checkbox("Trim extra spaces in text", value=True)
    empty_to_missing = action_c.checkbox("Convert blank text to missing", value=True)

    drop_columns = st.multiselect(
        "Columns to drop (optional)",
        options=list(df.columns),
        default=[],
        key=f"drop_cols_{st.session_state.dataset_id}",
    )
    if data_mode == "sales":
        blocked = [c for c in drop_columns if c in T.REQUIRED]
        if blocked:
            st.warning("Required sales columns cannot be dropped: " + ", ".join(blocked))

    st.markdown("**Missing values and type conversion (per column)**")
    config_df = pd.DataFrame({
        "Column": df.columns,
        "Missing action": ["Leave as is"] * len(df.columns),
        "Convert to": ["Keep"] * len(df.columns),
        "Custom fill value": [""] * len(df.columns),
    })
    # sensible defaults, only using actions that fit the column type
    allowed_by_column = {}
    for i, col in enumerate(df.columns):
        series = df[col]
        allowed = cleaning.allowed_fill_keys(series)
        allowed_by_column[col] = allowed
        if int(cleaning._is_blank(series).sum()) > 0:
            if "median" in allowed:
                config_df.at[i, "Missing action"] = FILL_LABELS["median"]
            elif "mode" in allowed:
                config_df.at[i, "Missing action"] = FILL_LABELS["mode"]

    columns_hash = hashlib.md5("|".join(str(c) for c in df.columns).encode("utf-8")).hexdigest()[:8]
    try:
        edited_config = st.data_editor(
            config_df,
            width="stretch",
            hide_index=True,
            key=f"clean_config_{st.session_state.dataset_id}_{columns_hash}",
            column_config={
                "Column": st.column_config.TextColumn("Column", disabled=True),
                "Missing action": st.column_config.SelectboxColumn(
                    "Missing action",
                    options=list(FILL_ACTIONS),
                ),
                "Convert to": st.column_config.SelectboxColumn(
                    "Convert to",
                    options=list(TYPE_ACTIONS),
                ),
                "Custom fill value": st.column_config.TextColumn("Custom fill value"),
            },
        )
    except Exception:
        # Fallback for older Streamlit versions without data_editor
        st.info("Interactive table editor is not available in this Streamlit version. Using default cleaning options.")
        edited_config = config_df

    with st.expander("Rename columns (optional)"):
        rename_map = {}
        rename_cols = st.multiselect("Columns to rename", options=list(df.columns), key=f"rename_cols_{st.session_state.dataset_id}")
        for col in rename_cols:
            new_name = st.text_input(f"New name for '{col}'", value=col, key=f"rename_{st.session_state.dataset_id}_{col}")
            if new_name.strip() and new_name.strip() != col:
                rename_map[col] = new_name.strip()

    with st.expander("Outlier handling (optional)"):
        numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
        outlier_columns = st.multiselect(
            "Numeric columns to check for outliers (IQR method)",
            options=numeric_cols,
            default=[],
            key=f"outlier_cols_{st.session_state.dataset_id}",
        )
        outlier_action = st.selectbox(
            "Outlier action",
            options=["Do nothing", "Cap outliers", "Remove outlier rows"],
            key=f"outlier_action_{st.session_state.dataset_id}",
        )

    missing_actions = {}
    type_conversions = {}
    custom_fill_values = {}
    invalid_fills = []
    for _, row in edited_config.iterrows():
        col = row["Column"]
        action = FILL_ACTIONS.get(row.get("Missing action", "Leave as is"), "leave")
        target = TYPE_ACTIONS.get(row.get("Convert to", "Keep"), "keep")
        if action != "leave":
            allowed = set(cleaning.allowed_fill_keys(df[col]))
            if target == "number":
                allowed |= {"zero", "mean", "median", "mode"}
            elif target == "datetime":
                allowed |= {"mode"}
            if action not in allowed:
                invalid_fills.append(f"{col} → {row.get('Missing action')}")
                action = "leave"
        missing_actions[col] = action
        type_conversions[col] = target
        custom_fill_values[col] = str(row.get("Custom fill value", "") or "")
    if invalid_fills:
        st.warning("These missing-value actions do not fit the column type and were ignored: "
                   + "; ".join(invalid_fills))

    clean_config = {
        "remove_duplicates": remove_duplicates,
        "trim_text": trim_text,
        "empty_to_missing": empty_to_missing,
        "drop_columns": drop_columns,
        "rename_columns": rename_map,
        "missing_actions": missing_actions,
        "type_conversions": type_conversions,
        "custom_fill_values": custom_fill_values,
        "outlier_columns": outlier_columns,
        "outlier_action": {"Do nothing": "none", "Cap outliers": "cap", "Remove outlier rows": "remove"}[outlier_action],
    }

    st.divider()
    b1, b2, b3, b4 = st.columns(4)
    preview_clicked = b1.button("Preview cleaning", width="stretch")
    apply_clicked = b2.button("Apply cleaning", type="primary", width="stretch")
    reset_clicked = b3.button("Reset to original", width="stretch")
    save_cleaned_clicked = b4.button("Save as new dataset", width="stretch")

    preview = st.session_state.get("cleaning_preview")
    if preview is not None and preview.get("dataset_id") != st.session_state.dataset_id:
        # A preview from another dataset must never be applied here.
        st.session_state.pop("cleaning_preview", None)
        preview = None

    if preview_clicked or apply_clicked or save_cleaned_clicked:
        try:
            cleaned_preview, changes = cleaning.apply_cleaning(df, clean_config, mode=data_mode)
            preview = {
                "dataset_id": st.session_state.dataset_id,
                "df": cleaned_preview,
                "changes": changes,
                "config": clean_config,
            }
            st.session_state["cleaning_preview"] = preview
        except Exception as e:
            st.error(f"Cleaning could not be applied: {e}")
            preview = None

    if reset_clicked:
        try:
            original = st.session_state.get("original_df")
            root_id = st.session_state.get("root_dataset_id")
            if original is None:
                st.warning("No original dataset snapshot is available.")
            else:
                if st.session_state.get("conversation_id") and root_id:
                    storage.set_conversation_dataset(st.session_state.conversation_id, root_id)
                if root_id:
                    st.session_state.dataset_id = root_id
                st.session_state.dataset_label = ""
                apply_cleaned_dataframe(original.copy(), "Reset to original dataset.")
                st.session_state.pop("cleaning_preview", None)
                notify("success", "Dataset reset to the original loaded version.")
                st.rerun()
        except Exception as e:
            st.error(f"Could not reset dataset: {e}")

    if apply_clicked and preview is not None:
        try:
            cleaned_df = preview["df"]
            changes = preview.get("changes", [])
            save_cleaned_version(cleaned_df, preview.get("config"))
            apply_cleaned_dataframe(cleaned_df, "Applied cleaning: " + " ".join(changes[:2]))
            st.session_state.pop("cleaning_preview", None)
            notify("success", "Cleaning applied. Chat, dashboard and forecasts now use the cleaned version.")
            st.rerun()
        except Exception as e:
            st.error(f"Could not apply cleaning: {e}")

    if save_cleaned_clicked and preview is not None:
        try:
            cleaned_df = preview["df"]
            base_name = st.session_state.get("base_name") or st.session_state.source_name
            new_name = f"{base_name} (cleaned copy)"
            mapping = identity_mapping(cleaned_df) if data_mode == "sales" else None
            new_id = storage.save_dataset(
                new_name,
                data_mode,
                mapping,
                cleaned_df.to_csv(index=False).encode("utf-8"),
                len(cleaned_df),
                label="copy",
                cleaning_config=preview.get("config"),
            )
            st.success(f"Saved cleaned dataset as '{new_name}' (ID {new_id}). "
                       "Load it from History > Saved datasets.")
        except Exception as e:
            st.error(f"Could not save cleaned dataset: {e}")

    if preview is not None:
        preview_df = preview["df"]
        changes = preview.get("changes", [])
        st.markdown('<div class="section-label">Preview result</div>', unsafe_allow_html=True)
        p1, p2, p3 = st.columns(3)
        p1.metric("Rows (before → after)", f"{len(df):,} → {len(preview_df):,}")
        p2.metric("Columns (before → after)", f"{len(df.columns):,} → {len(preview_df.columns):,}")
        p3.metric("Missing cells (after)", f"{int(preview_df.isna().sum().sum()):,}")
        if changes:
            st.markdown("**Planned/applied changes**")
            for change in changes:
                st.write(f"- {change}")
        preview_table = preview_df.head(12).copy()
        for col in preview_table.columns:
            if pd.api.types.is_datetime64_any_dtype(preview_table[col]):
                preview_table[col] = preview_table[col].dt.date
        st.dataframe(preview_table.reset_index(drop=True), width="stretch")

        st.download_button(
            "Download cleaned preview CSV",
            to_csv_bytes(preview_df),
            file_name="cleaned_preview.csv",
            mime="text/csv",
        )

    if st.session_state.get("cleaning_log"):
        with st.expander("Cleaning history (this session)"):
            for item in st.session_state["cleaning_log"][-10:]:
                st.write(f"- {item}")

# ---------------------------------------------------------------
# HISTORY VIEW (everything saved in the SQLite database)
# ---------------------------------------------------------------
else:
    pending = st.session_state.get("confirm_delete")
    if pending:
        st.warning(f"Delete “{pending['label']}”? This cannot be undone.")
        yes_col, no_col = st.columns([1, 1])
        if yes_col.button("Confirm delete", type="primary", key="confirm_delete_yes"):
            remove(pending["kind"], pending["id"])
            st.session_state.pop("confirm_delete", None)
            st.rerun()
        if no_col.button("Cancel", key="confirm_delete_no"):
            st.session_state.pop("confirm_delete", None)
            st.rerun()

    st.subheader("Past conversations")
    conversations = storage.list_conversations()
    if not conversations:
        st.info("No saved conversations yet. Ask a question in the chat and it will appear here.")
    for item in conversations:
        left, open_col, delete_col = st.columns([6, 1, 1])
        left.markdown(f"**{item['title']}**")
        left.caption(f"{item['dataset_name']}  |  {item['message_count']} messages  |  {item['updated_at']}")
        open_col.button("Open", key=f"open_conversation_{item['id']}",
                        on_click=open_conversation, args=(item["id"],))
        delete_col.button("Delete", key=f"delete_conversation_{item['id']}",
                          on_click=ask_remove, args=("conversation", item["id"], item["title"]))

    st.divider()
    st.subheader("Saved dashboards")
    dashboards = storage.list_dashboards()
    if not dashboards:
        st.info("No saved dashboards yet. Open the Dashboard view and click 'Save dashboard'.")
    for item in dashboards:
        with st.expander(f"{item['name']}  ({item['chart_count']} charts, saved {item['created_at']})"):
            show_images(storage.get_dashboard_charts(item["id"]))
            st.button("Delete this dashboard", key=f"delete_dashboard_{item['id']}",
                      on_click=ask_remove, args=("dashboard", item["id"], item["name"]))

    st.divider()
    st.subheader("Saved datasets")
    for item in storage.list_datasets():
        left, load_col, delete_col = st.columns([6, 1, 1])
        left.markdown(f"**{item['name']}**")
        kind = "Sales" if item["mode"] == "sales" else "General"
        details = f"{kind} data  |  {item['n_rows']:,} rows  |  last used {item['last_used']}"
        if item.get("label"):
            details += f"  |  {item['label']} version"
        left.caption(details)
        load_col.button("Load", key=f"open_dataset_{item['id']}", on_click=open_dataset, args=(item["id"],))
        if item["id"] == st.session_state.dataset_id:
            delete_col.caption("active")
        else:
            delete_col.button("Delete", key=f"delete_dataset_{item['id']}",
                              on_click=ask_remove, args=("dataset", item["id"], item["name"]))
    st.caption("Deleting a dataset also deletes its conversations and dashboards and all cleaned versions.")

st.caption("Built with LangGraph, LangChain, Groq and Streamlit")