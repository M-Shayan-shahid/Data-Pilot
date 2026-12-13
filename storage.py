"""
storage.py - Long-term storage for Data Pilot, using SQLite.

SQLite is built into Python, so nothing needs to be installed. Everything is saved in
one file (analyst.db) next to the app:

  users               accounts (email + salted password hash)
  sessions            bearer tokens for signed-in browsers
  datasets            the uploaded CSV files (so they can be loaded again later)
  conversations       one row per chat
  messages            every question and answer of a chat
  message_charts      the chart images that belong to an answer
  dashboards          saved dashboard snapshots
  dashboard_charts    the chart images of a saved dashboard

Every dataset, conversation and dashboard belongs to exactly one user. All queries in
this module take a user_id so one account can never read another account's work.

Short-term memory (the current chat) is handled by LangGraph's MemorySaver.
This file is the long-term memory: it survives closing the app.
"""
import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("ANALYST_DB", os.path.join(BASE_DIR, "analyst.db"))

SCHEMA_VERSION = 2

# Name used by the built-in demo dataset. Older databases have no sample label,
# so the name still identifies their sample record.
SAMPLE_DATASET_NAME = "sales.csv (sample data)"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    mode TEXT NOT NULL,
    mapping TEXT NOT NULL,
    n_rows INTEGER NOT NULL,
    fingerprint TEXT NOT NULL UNIQUE,
    parent_id INTEGER REFERENCES datasets(id) ON DELETE SET NULL,
    label TEXT NOT NULL DEFAULT '',
    cleaning_config TEXT NOT NULL DEFAULT '{}',
    csv BLOB NOT NULL,
    created_at TEXT NOT NULL,
    last_used TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    agents TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS message_charts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    image BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS dashboards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dashboard_charts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dashboard_id INTEGER NOT NULL REFERENCES dashboards(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    title TEXT NOT NULL,
    image BLOB NOT NULL
);
"""

# Created after migrations so an old database can gain user_id first.
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_datasets_user ON datasets(user_id, last_used DESC);
CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_dashboards_user ON dashboards(user_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
"""


@contextmanager
def _db():
    """Open the database, save the changes and close it again."""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # deleting a dataset also deletes its chats and dashboards
    conn.execute("PRAGMA busy_timeout = 30000")  # wait instead of failing when another tab is writing
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _now():
    """Current local time, minute precision (the format shown in the UI)."""
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _future(days: int) -> str:
    """A timestamp `days` from now, formatted so string comparison works in SQL."""
    return (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def _migrate(conn):
    """Upgrade databases created by older versions of the app."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version >= SCHEMA_VERSION:
        return

    # v1 -> v2: dataset versions and the cleaning history.
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(datasets)")}
    if "parent_id" not in columns:
        conn.execute("ALTER TABLE datasets ADD COLUMN parent_id INTEGER REFERENCES datasets(id) ON DELETE SET NULL")
    if "label" not in columns:
        conn.execute("ALTER TABLE datasets ADD COLUMN label TEXT NOT NULL DEFAULT ''")
    if "cleaning_config" not in columns:
        conn.execute("ALTER TABLE datasets ADD COLUMN cleaning_config TEXT NOT NULL DEFAULT '{}'")

    # v2 -> v3: per-user ownership.
    for table in ("datasets", "conversations", "dashboards"):
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if "user_id" not in columns:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
            )

    # Rows created before accounts existed keep user_id = NULL until the first
    # account signs up; that account adopts them (see create_user). This keeps an
    # upgrade from hiding a single-user history behind an unreachable account.
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def init_db():
    """Create the tables if they do not exist yet and apply migrations."""
    with _db() as conn:
        conn.executescript(SCHEMA)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.DatabaseError:
            pass
        _migrate(conn)
        conn.executescript(INDEXES)


# ---------------------------------------------------------------
# USERS + SESSIONS
# ---------------------------------------------------------------
def create_user(email, name, password_hash):
    """Insert an account. Raises ValueError when the email is already registered.

    The very first account adopts any rows created before accounts existed
    (user_id IS NULL), so an upgrade does not hide a single-user history.
    """
    now = _now()
    try:
        with _db() as conn:
            cursor = conn.execute(
                "INSERT INTO users (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (email, name, password_hash, now),
            )
            user_id = cursor.lastrowid
            is_first = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
            if is_first:
                conn.execute("UPDATE datasets SET user_id = ? WHERE user_id IS NULL", (user_id,))
                conn.execute(
                    "UPDATE conversations SET user_id = "
                    "(SELECT user_id FROM datasets WHERE datasets.id = conversations.dataset_id) "
                    "WHERE user_id IS NULL"
                )
                conn.execute(
                    "UPDATE dashboards SET user_id = "
                    "(SELECT user_id FROM datasets WHERE datasets.id = dashboards.dataset_id) "
                    "WHERE user_id IS NULL"
                )
            return {"id": user_id, "email": email, "name": name, "created_at": now}
    except sqlite3.IntegrityError as error:
        raise ValueError("An account with that email already exists.") from error


def find_user_by_email(email):
    with _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def get_user(user_id):
    with _db() as conn:
        row = conn.execute(
            "SELECT id, email, name, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    return dict(row) if row else None


def count_users():
    with _db() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def create_session(user_id, token, expires_at):
    with _db() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token, user_id, _now(), expires_at),
        )
    return token


def session_user(token):
    """The account for a live token, or None when the token is unknown or expired."""
    if not token:
        return None
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _db() as conn:
        row = conn.execute(
            "SELECT u.id, u.email, u.name, u.created_at FROM sessions s "
            "JOIN users u ON u.id = s.user_id "
            "WHERE s.token = ? AND s.expires_at > ?",
            (token, now),
        ).fetchone()
    return dict(row) if row else None


def delete_session(token):
    with _db() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def prune_sessions():
    """Remove expired tokens so the sessions table does not grow forever."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _db() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))


def new_session_expiry(days):
    return _future(days)


# ---------------------------------------------------------------
# DATASETS
# ---------------------------------------------------------------
def owns_dataset(user_id, dataset_id):
    """True when this dataset belongs to the account (cheap, no CSV bytes loaded)."""
    with _db() as conn:
        row = conn.execute(
            "SELECT 1 FROM datasets WHERE id = ? AND user_id = ?", (dataset_id, user_id)
        ).fetchone()
    return row is not None


def list_sample_datasets(user_id):
    """The built-in demo records for this account (new label + legacy name)."""
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, name FROM datasets WHERE user_id = ? "
            "AND (label = 'sample' OR (label = '' AND name = ?)) ORDER BY id",
            (user_id, SAMPLE_DATASET_NAME),
        ).fetchall()
    return [dict(row) for row in rows]


def mark_uploaded(user_id, dataset_id, name):
    """Turn a sample record into a normal upload (used when the file is identical)."""
    with _db() as conn:
        conn.execute(
            "UPDATE datasets SET name = ?, label = 'upload' WHERE id = ? AND user_id = ?",
            (name, dataset_id, user_id),
        )


def save_dataset(user_id, name, mode, mapping, csv_bytes, n_rows,
                 parent_id=None, label="", cleaning_config=None):
    """Save a dataset once per user. The same file with the same settings is not saved twice.

    Cleaned data is stored as a new version: parent_id points at the dataset it came from,
    and cleaning_config records the actions that produced it.
    """
    mapping_json = json.dumps(mapping or {}, sort_keys=True)
    config_json = json.dumps(cleaning_config or {}, sort_keys=True)
    # The user id is part of the fingerprint so two accounts can upload the same file
    # without sharing (or deduplicating into) one another's dataset.
    fingerprint = hashlib.sha256(
        f"{user_id}\0".encode() + csv_bytes + mode.encode() + mapping_json.encode()
    ).hexdigest()
    with _db() as conn:
        row = conn.execute(
            "SELECT id FROM datasets WHERE fingerprint = ? AND user_id = ?",
            (fingerprint, user_id),
        ).fetchone()
        if row:
            conn.execute("UPDATE datasets SET last_used = ? WHERE id = ?", (_now(), row["id"]))
            return row["id"]
        cursor = conn.execute(
            "INSERT INTO datasets "
            "(user_id, name, mode, mapping, n_rows, fingerprint, parent_id, label, "
            " cleaning_config, csv, created_at, last_used) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, name, mode, mapping_json, int(n_rows), fingerprint, parent_id, label,
             config_json, csv_bytes, _now(), _now()),
        )
        return cursor.lastrowid


def list_datasets(user_id):
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, name, mode, n_rows, parent_id, label, created_at, last_used "
            "FROM datasets WHERE user_id = ? ORDER BY last_used DESC, id DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_dataset(user_id, dataset_id):
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM datasets WHERE id = ? AND user_id = ?", (dataset_id, user_id)
        ).fetchone()
        if row is None:
            raise ValueError("This dataset is no longer saved.")
        conn.execute("UPDATE datasets SET last_used = ? WHERE id = ?", (_now(), dataset_id))
    data = dict(row)
    data["mapping"] = json.loads(data["mapping"])
    data["cleaning_config"] = json.loads(data.get("cleaning_config") or "{}")
    return data


def _root_id(conn, user_id, dataset_id):
    """Follow parent_id upwards until the original (uncleaned) dataset is reached."""
    current = dataset_id
    seen = set()
    while current is not None and current not in seen:
        seen.add(current)
        row = conn.execute(
            "SELECT parent_id FROM datasets WHERE id = ? AND user_id = ?",
            (current, user_id),
        ).fetchone()
        if row is None or row["parent_id"] is None:
            return current
        current = row["parent_id"]
    return dataset_id  # broken/cyclic links: treat the given dataset as its own root


def _descendant_ids(conn, user_id, dataset_id):
    """The dataset itself plus all the cleaned versions derived from it."""
    rows = conn.execute(
        "WITH RECURSIVE tree(id) AS ("
        "  SELECT id FROM datasets WHERE id = ? AND user_id = ?"
        "  UNION ALL"
        "  SELECT d.id FROM datasets d JOIN tree t ON d.parent_id = t.id "
        "  WHERE d.user_id = ?"
        ") SELECT id FROM tree",
        (dataset_id, user_id, user_id),
    ).fetchall()
    return [row["id"] for row in rows]


def list_dataset_versions(user_id, dataset_id):
    """Every version in this dataset's lineage (root first), whichever version you pass in."""
    with _db() as conn:
        root = _root_id(conn, user_id, dataset_id)
        if root is None:
            return []
        ids = _descendant_ids(conn, user_id, root)
        if not ids:
            return []
        placeholders = ", ".join("?" for _ in ids)
        rows = conn.execute(
            f"SELECT id, name, label, n_rows, parent_id, created_at FROM datasets "
            f"WHERE id IN ({placeholders}) AND user_id = ? ORDER BY id",
            (*ids, user_id),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_dataset(user_id, dataset_id):
    """Delete a dataset together with the cleaned versions derived from it.

    Deleting the original removes the whole family; deleting one cleaned version leaves
    the versions it did not create untouched.
    """
    with _db() as conn:
        ids = _descendant_ids(conn, user_id, dataset_id)
        if not ids:
            raise ValueError("This dataset is no longer saved.")
        conn.executemany("DELETE FROM datasets WHERE id = ? AND user_id = ?",
                         [(i, user_id) for i in ids])


# ---------------------------------------------------------------
# CONVERSATIONS
# ---------------------------------------------------------------
def _owns_dataset(conn, user_id, dataset_id):
    return conn.execute(
        "SELECT 1 FROM datasets WHERE id = ? AND user_id = ?", (dataset_id, user_id)
    ).fetchone() is not None


def create_conversation(user_id, dataset_id, first_question):
    title = " ".join(first_question.split())[:60] or "New conversation"
    with _db() as conn:
        if not _owns_dataset(conn, user_id, dataset_id):
            raise ValueError("This dataset is no longer saved.")
        cursor = conn.execute(
            "INSERT INTO conversations (user_id, dataset_id, title, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, dataset_id, title, _now(), _now()),
        )
        return cursor.lastrowid


def add_message(user_id, conversation_id, role, content, agents=None, charts=None):
    with _db() as conn:
        owned = conn.execute(
            "SELECT 1 FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if owned is None:
            raise ValueError("This conversation is no longer saved.")
        cursor = conn.execute(
            "INSERT INTO messages (conversation_id, role, content, agents, created_at) VALUES (?, ?, ?, ?, ?)",
            (conversation_id, role, content, json.dumps(agents or []), _now()),
        )
        message_id = cursor.lastrowid
        for position, image in enumerate(charts or []):
            conn.execute(
                "INSERT INTO message_charts (message_id, position, image) VALUES (?, ?, ?)",
                (message_id, position, image),
            )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (_now(), conversation_id))
    return message_id


def list_conversations(user_id, limit=50):
    with _db() as conn:
        rows = conn.execute(
            "SELECT c.id, c.title, c.created_at, c.updated_at, d.name AS dataset_name, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count "
            "FROM conversations c JOIN datasets d ON d.id = c.dataset_id "
            "WHERE c.user_id = ? "
            "ORDER BY c.updated_at DESC, c.id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def get_conversation(user_id, conversation_id):
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
    if row is None:
        raise ValueError("This conversation is no longer saved.")
    return dict(row)


def set_conversation_dataset(user_id, conversation_id, dataset_id):
    """Point a conversation at the dataset version that is currently active."""
    with _db() as conn:
        if not _owns_dataset(conn, user_id, dataset_id):
            raise ValueError("This dataset is no longer saved.")
        cursor = conn.execute(
            "UPDATE conversations SET dataset_id = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (dataset_id, _now(), conversation_id, user_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("This conversation is no longer saved.")


def get_messages(user_id, conversation_id):
    """All messages of a conversation, oldest first, with their chart images."""
    with _db() as conn:
        owned = conn.execute(
            "SELECT 1 FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if owned is None:
            raise ValueError("This conversation is no longer saved.")
        rows = conn.execute(
            "SELECT id, role, content, agents FROM messages WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()
        messages = []
        for row in rows:
            images = conn.execute(
                "SELECT image FROM message_charts WHERE message_id = ? ORDER BY position", (row["id"],)
            ).fetchall()
            messages.append({
                "role": row["role"],
                "content": row["content"],
                "agents": json.loads(row["agents"]),
                "charts": [bytes(i["image"]) for i in images],
            })
    return messages


def delete_conversation(user_id, conversation_id):
    with _db() as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("This conversation is no longer saved.")


# ---------------------------------------------------------------
# DASHBOARDS
# ---------------------------------------------------------------
def save_dashboard(user_id, dataset_id, name, charts):
    """charts = list of (title, png_bytes)."""
    name = " ".join(name.split()) or "Dashboard"
    with _db() as conn:
        if not _owns_dataset(conn, user_id, dataset_id):
            raise ValueError("This dataset is no longer saved.")
        cursor = conn.execute(
            "INSERT INTO dashboards (user_id, dataset_id, name, created_at) VALUES (?, ?, ?, ?)",
            (user_id, dataset_id, name, _now()),
        )
        dashboard_id = cursor.lastrowid
        for position, (title, image) in enumerate(charts):
            conn.execute(
                "INSERT INTO dashboard_charts (dashboard_id, position, title, image) VALUES (?, ?, ?, ?)",
                (dashboard_id, position, title, image),
            )
    return dashboard_id


def list_dashboards(user_id):
    with _db() as conn:
        rows = conn.execute(
            "SELECT b.id, b.name, b.created_at, d.name AS dataset_name, "
            "(SELECT COUNT(*) FROM dashboard_charts c WHERE c.dashboard_id = b.id) AS chart_count "
            "FROM dashboards b JOIN datasets d ON d.id = b.dataset_id "
            "WHERE b.user_id = ? ORDER BY b.id DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_dashboard_charts(user_id, dashboard_id):
    with _db() as conn:
        owned = conn.execute(
            "SELECT 1 FROM dashboards WHERE id = ? AND user_id = ?",
            (dashboard_id, user_id),
        ).fetchone()
        if owned is None:
            raise ValueError("This dashboard is no longer saved.")
        rows = conn.execute(
            "SELECT title, image FROM dashboard_charts WHERE dashboard_id = ? ORDER BY position",
            (dashboard_id,),
        ).fetchall()
    return [(r["title"], bytes(r["image"])) for r in rows]


def delete_dashboard(user_id, dashboard_id):
    with _db() as conn:
        cursor = conn.execute(
            "DELETE FROM dashboards WHERE id = ? AND user_id = ?",
            (dashboard_id, user_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("This dashboard is no longer saved.")


# ---------------------------------------------------------------
# SELF TEST: python storage.py
# ---------------------------------------------------------------
if __name__ == "__main__":
    import tempfile

    DB_PATH = os.path.join(tempfile.mkdtemp(), "test.db")
    init_db()
    alice = create_user("alice@example.com", "Alice", "hash")["id"]
    bob = create_user("bob@example.com", "Bob", "hash")["id"]
    dataset = save_dataset(alice, "demo.csv", "general", {}, b"a,b\n1,2\n", 1)
    assert save_dataset(alice, "demo.csv", "general", {}, b"a,b\n1,2\n", 1) == dataset, \
        "same file must not be saved twice"
    assert save_dataset(bob, "demo.csv", "general", {}, b"a,b\n1,2\n", 1) != dataset, \
        "another user must get their own copy"
    version = save_dataset(alice, "demo.csv (cleaned)", "general", {}, b"a,b\n1,2\n3,4\n", 2,
                           parent_id=dataset, label="cleaned")
    assert [v["id"] for v in list_dataset_versions(alice, dataset)] == [dataset, version]
    conversation = create_conversation(alice, version, "What is the average tip by day?")
    add_message(alice, conversation, "user", "What is the average tip by day?")
    add_message(alice, conversation, "assistant", "Sunday is highest.", ["compare"], [b"png-bytes"])
    set_conversation_dataset(alice, conversation, dataset)
    assert get_conversation(alice, conversation)["dataset_id"] == dataset
    token = create_session(alice, "tok", new_session_expiry(30))
    assert session_user(token)["id"] == alice
    delete_session(token)
    assert session_user(token) is None
    print("Conversations:", list_conversations(alice))
    print("Messages:", get_messages(alice, conversation))
    print("Versions:", list_dataset_versions(alice, dataset))
    dashboard = save_dashboard(alice, dataset, "My dashboard", [("Chart 1", b"img1"), ("Chart 2", b"img2")])
    print("Dashboards:", list_dashboards(alice), get_dashboard_charts(alice, dashboard))
    delete_dataset(alice, dataset)
    print("After deleting the dataset:", list_conversations(alice), list_dashboards(alice),
          list_datasets(alice))
    assert list_dataset_versions(alice, dataset) == [], "deleting a dataset must delete its versions"
    print("Storage self test passed.")
