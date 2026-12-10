"""
storage.py - Long-term storage for Data Pilot, using SQLite.

SQLite is built into Python, so nothing needs to be installed. Everything is saved in
one file (analyst.db) next to the app:

  datasets            the uploaded CSV files (so they can be loaded again later)
  conversations       one row per chat
  messages            every question and answer of a chat
  message_charts      the chart images that belong to an answer
  dashboards          saved dashboard snapshots
  dashboard_charts    the chart images of a saved dashboard

Short-term memory (the current chat) is handled by LangGraph's MemorySaver.
This file is the long-term memory: it survives closing the app.
"""
import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("ANALYST_DB", os.path.join(BASE_DIR, "analyst.db"))

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _migrate(conn):
    """Upgrade databases created by older versions of the app."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version >= SCHEMA_VERSION:
        return
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(datasets)")}
    if "parent_id" not in columns:
        conn.execute("ALTER TABLE datasets ADD COLUMN parent_id INTEGER REFERENCES datasets(id) ON DELETE SET NULL")
    if "label" not in columns:
        conn.execute("ALTER TABLE datasets ADD COLUMN label TEXT NOT NULL DEFAULT ''")
    if "cleaning_config" not in columns:
        conn.execute("ALTER TABLE datasets ADD COLUMN cleaning_config TEXT NOT NULL DEFAULT '{}'")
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


# ---------------------------------------------------------------
# DATASETS
# ---------------------------------------------------------------
def save_dataset(name, mode, mapping, csv_bytes, n_rows, parent_id=None, label="", cleaning_config=None):
    """Save a dataset once. The same file with the same settings is not saved twice.

    Cleaned data is stored as a new version: parent_id points at the dataset it came from,
    and cleaning_config records the actions that produced it.
    """
    mapping_json = json.dumps(mapping or {}, sort_keys=True)
    config_json = json.dumps(cleaning_config or {}, sort_keys=True)
    fingerprint = hashlib.sha256(csv_bytes + mode.encode() + mapping_json.encode()).hexdigest()
    with _db() as conn:
        row = conn.execute("SELECT id FROM datasets WHERE fingerprint = ?", (fingerprint,)).fetchone()
        if row:
            conn.execute("UPDATE datasets SET last_used = ? WHERE id = ?", (_now(), row["id"]))
            return row["id"]
        cursor = conn.execute(
            "INSERT INTO datasets "
            "(name, mode, mapping, n_rows, fingerprint, parent_id, label, cleaning_config, csv, created_at, last_used) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (name, mode, mapping_json, int(n_rows), fingerprint, parent_id, label, config_json,
             csv_bytes, _now(), _now()),
        )
        return cursor.lastrowid


def list_datasets():
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, name, mode, n_rows, parent_id, label, created_at, last_used "
            "FROM datasets ORDER BY last_used DESC, id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_dataset(dataset_id):
    with _db() as conn:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        if row is None:
            raise ValueError("This dataset is no longer saved.")
        conn.execute("UPDATE datasets SET last_used = ? WHERE id = ?", (_now(), dataset_id))
    data = dict(row)
    data["mapping"] = json.loads(data["mapping"])
    data["cleaning_config"] = json.loads(data.get("cleaning_config") or "{}")
    return data


def _root_id(conn, dataset_id):
    """Follow parent_id upwards until the original (uncleaned) dataset is reached."""
    current = dataset_id
    seen = set()
    while current is not None and current not in seen:
        seen.add(current)
        row = conn.execute("SELECT parent_id FROM datasets WHERE id = ?", (current,)).fetchone()
        if row is None or row["parent_id"] is None:
            return current
        current = row["parent_id"]
    return dataset_id  # broken/cyclic links: treat the given dataset as its own root


def _descendant_ids(conn, dataset_id):
    """The dataset itself plus all the cleaned versions derived from it."""
    rows = conn.execute(
        "WITH RECURSIVE tree(id) AS ("
        "  SELECT id FROM datasets WHERE id = ?"
        "  UNION ALL"
        "  SELECT d.id FROM datasets d JOIN tree t ON d.parent_id = t.id"
        ") SELECT id FROM tree",
        (dataset_id,),
    ).fetchall()
    return [row["id"] for row in rows]


def list_dataset_versions(dataset_id):
    """Every version in this dataset's lineage (root first), whichever version you pass in."""
    with _db() as conn:
        root = _root_id(conn, dataset_id)
        if root is None:
            return []
        ids = _descendant_ids(conn, root)
        placeholders = ", ".join("?" for _ in ids)
        rows = conn.execute(
            f"SELECT id, name, label, n_rows, parent_id, created_at FROM datasets "
            f"WHERE id IN ({placeholders}) ORDER BY id",
            ids,
        ).fetchall()
    return [dict(r) for r in rows]


def delete_dataset(dataset_id):
    """Delete a dataset together with the cleaned versions derived from it.

    Deleting the original removes the whole family; deleting one cleaned version leaves
    the versions it did not create untouched.
    """
    with _db() as conn:
        ids = _descendant_ids(conn, dataset_id)
        conn.executemany("DELETE FROM datasets WHERE id = ?", [(i,) for i in ids])


# ---------------------------------------------------------------
# CONVERSATIONS
# ---------------------------------------------------------------
def create_conversation(dataset_id, first_question):
    title = " ".join(first_question.split())[:60] or "New conversation"
    with _db() as conn:
        cursor = conn.execute(
            "INSERT INTO conversations (dataset_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (dataset_id, title, _now(), _now()),
        )
        return cursor.lastrowid


def add_message(conversation_id, role, content, agents=None, charts=None):
    with _db() as conn:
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


def list_conversations(limit=50):
    with _db() as conn:
        rows = conn.execute(
            "SELECT c.id, c.title, c.created_at, c.updated_at, d.name AS dataset_name, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count "
            "FROM conversations c JOIN datasets d ON d.id = c.dataset_id "
            "ORDER BY c.updated_at DESC, c.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_conversation(conversation_id):
    with _db() as conn:
        row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if row is None:
        raise ValueError("This conversation is no longer saved.")
    return dict(row)


def set_conversation_dataset(conversation_id, dataset_id):
    """Point a conversation at the dataset version that is currently active."""
    with _db() as conn:
        conn.execute(
            "UPDATE conversations SET dataset_id = ?, updated_at = ? WHERE id = ?",
            (dataset_id, _now(), conversation_id),
        )


def get_messages(conversation_id):
    """All messages of a conversation, oldest first, with their chart images."""
    with _db() as conn:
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


def delete_conversation(conversation_id):
    with _db() as conn:
        conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))


# ---------------------------------------------------------------
# DASHBOARDS
# ---------------------------------------------------------------
def save_dashboard(dataset_id, name, charts):
    """charts = list of (title, png_bytes)."""
    name = " ".join(name.split()) or "Dashboard"
    with _db() as conn:
        cursor = conn.execute(
            "INSERT INTO dashboards (dataset_id, name, created_at) VALUES (?, ?, ?)",
            (dataset_id, name, _now()),
        )
        dashboard_id = cursor.lastrowid
        for position, (title, image) in enumerate(charts):
            conn.execute(
                "INSERT INTO dashboard_charts (dashboard_id, position, title, image) VALUES (?, ?, ?, ?)",
                (dashboard_id, position, title, image),
            )
    return dashboard_id


def list_dashboards():
    with _db() as conn:
        rows = conn.execute(
            "SELECT b.id, b.name, b.created_at, d.name AS dataset_name, "
            "(SELECT COUNT(*) FROM dashboard_charts c WHERE c.dashboard_id = b.id) AS chart_count "
            "FROM dashboards b JOIN datasets d ON d.id = b.dataset_id ORDER BY b.id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_dashboard_charts(dashboard_id):
    with _db() as conn:
        rows = conn.execute(
            "SELECT title, image FROM dashboard_charts WHERE dashboard_id = ? ORDER BY position",
            (dashboard_id,),
        ).fetchall()
    return [(r["title"], bytes(r["image"])) for r in rows]


def delete_dashboard(dashboard_id):
    with _db() as conn:
        conn.execute("DELETE FROM dashboards WHERE id = ?", (dashboard_id,))


# ---------------------------------------------------------------
# SELF TEST: python storage.py
# ---------------------------------------------------------------
if __name__ == "__main__":
    import tempfile

    DB_PATH = os.path.join(tempfile.mkdtemp(), "test.db")
    init_db()
    dataset = save_dataset("demo.csv", "general", {}, b"a,b\n1,2\n", 1)
    assert dataset == save_dataset("demo.csv", "general", {}, b"a,b\n1,2\n", 1), "same file must not be saved twice"
    version = save_dataset("demo.csv (cleaned)", "general", {}, b"a,b\n1,2\n3,4\n", 2,
                           parent_id=dataset, label="cleaned")
    assert [v["id"] for v in list_dataset_versions(dataset)] == [dataset, version]
    conversation = create_conversation(version, "What is the average tip by day?")
    add_message(conversation, "user", "What is the average tip by day?")
    add_message(conversation, "assistant", "Sunday is highest.", ["compare"], [b"png-bytes"])
    set_conversation_dataset(conversation, dataset)
    assert get_conversation(conversation)["dataset_id"] == dataset
    print("Conversations:", list_conversations())
    print("Messages:", get_messages(conversation))
    print("Versions:", list_dataset_versions(dataset))
    dashboard = save_dashboard(dataset, "My dashboard", [("Chart 1", b"img1"), ("Chart 2", b"img2")])
    print("Dashboards:", list_dashboards(), get_dashboard_charts(dashboard))
    delete_dataset(dataset)
    print("After deleting the dataset:", list_conversations(), list_dashboards(), list_datasets())
    assert list_dataset_versions(dataset) == [], "deleting a dataset must delete its versions"
    print("Storage self test passed.")