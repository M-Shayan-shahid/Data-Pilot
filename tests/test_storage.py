"""Storage: dataset versions, conversations, dashboards, deletion cascade, isolation."""
import sqlite3

import pytest

import auth
import storage


def test_upgrade_keeps_pre_account_data_for_the_first_signup(tmp_path, monkeypatch):
    """A single-user database from before accounts existed is adopted, not hidden."""
    legacy = tmp_path / "legacy.db"
    with sqlite3.connect(legacy) as conn:
        conn.executescript("""
            CREATE TABLE datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                mode TEXT NOT NULL,
                mapping TEXT NOT NULL,
                n_rows INTEGER NOT NULL,
                fingerprint TEXT NOT NULL UNIQUE,
                csv BLOB NOT NULL,
                created_at TEXT NOT NULL,
                last_used TEXT NOT NULL
            );
            CREATE TABLE conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE dashboards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            INSERT INTO datasets (name, mode, mapping, n_rows, fingerprint, csv, created_at, last_used)
            VALUES ('old.csv', 'general', '{}', 1, 'old-fingerprint', X'610a310a',
                    '2026-01-01 00:00', '2026-01-01 00:00');
            INSERT INTO conversations (dataset_id, title, created_at, updated_at)
            VALUES (1, 'Old question', '2026-01-01 00:00', '2026-01-01 00:00');
            INSERT INTO dashboards (dataset_id, name, created_at)
            VALUES (1, 'Old board', '2026-01-01 00:00');
            PRAGMA user_version = 1;
        """)

    monkeypatch.setattr(storage, "DB_PATH", str(legacy))
    storage.init_db()

    first = auth.create_user("first@example.com", "First", "password123")
    assert [d["name"] for d in storage.list_datasets(first["id"])] == ["old.csv"]
    assert [c["title"] for c in storage.list_conversations(first["id"])] == ["Old question"]
    assert [b["name"] for b in storage.list_dashboards(first["id"])] == ["Old board"]

    second = auth.create_user("second@example.com", "Second", "password123")
    assert storage.list_datasets(second["id"]) == []
    assert storage.list_conversations(second["id"]) == []
    assert storage.list_dashboards(second["id"]) == []


def test_dataset_dedupe_and_versions(owner):
    user = owner["id"]
    root = storage.save_dataset(user, "a.csv", "general", {}, b"a,b\n1,2\n", 1)
    assert storage.save_dataset(user, "a.csv", "general", {}, b"a,b\n1,2\n", 1) == root

    v2 = storage.save_dataset(user, "a.csv · cleaned v2", "general", {}, b"a,b\n1,2\n3,4\n", 2,
                              parent_id=root, label="cleaned", cleaning_config={"trim_text": True})
    assert [v["id"] for v in storage.list_dataset_versions(user, root)] == [root, v2]

    record = storage.get_dataset(user, v2)
    assert record["parent_id"] == root
    assert record["label"] == "cleaned"
    assert record["cleaning_config"] == {"trim_text": True}
    assert record["mapping"] == {}


def test_conversation_dataset_can_be_repointed(owner):
    user = owner["id"]
    old = storage.save_dataset(user, "a.csv", "sales", {"date": "D"}, b"a\n1\n", 1)
    new = storage.save_dataset(user, "a.csv · cleaned v2", "sales", {"date": "D"}, b"a\n1\n2\n", 2,
                               parent_id=old, label="cleaned")
    conversation = storage.create_conversation(user, old, "How many rows?")
    storage.add_message(user, conversation, "user", "How many rows?")
    storage.add_message(user, conversation, "assistant", "Two rows.", ["overview"], [b"png"])

    storage.set_conversation_dataset(user, conversation, new)
    assert storage.get_conversation(user, conversation)["dataset_id"] == new
    assert [m["role"] for m in storage.get_messages(user, conversation)] == ["user", "assistant"]


def test_deleting_root_deletes_versions_conversations_dashboards(owner):
    user = owner["id"]
    root = storage.save_dataset(user, "a.csv", "general", {}, b"a\n1\n", 1)
    version = storage.save_dataset(user, "a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                                   parent_id=root, label="cleaned")
    storage.create_conversation(user, version, "Q")
    storage.save_dashboard(user, version, "Board", [("Chart", b"img")])

    storage.delete_dataset(user, root)

    assert storage.list_datasets(user) == []
    assert storage.list_dataset_versions(user, version) == []
    assert storage.list_conversations(user) == []
    assert storage.list_dashboards(user) == []


def test_missing_dataset_raises(owner):
    with pytest.raises(ValueError):
        storage.get_dataset(owner["id"], 9999)


def test_versions_report_rows_and_parent(owner):
    user = owner["id"]
    root = storage.save_dataset(user, "a.csv", "general", {}, b"a\n1\n", 1)
    v2 = storage.save_dataset(user, "a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                              parent_id=root, label="cleaned")
    versions = storage.list_dataset_versions(user, root)
    assert versions[0]["parent_id"] is None
    assert versions[1]["n_rows"] == 2
    assert versions[1]["id"] == v2


def test_versions_visible_from_a_cleaned_version(owner):
    user = owner["id"]
    root = storage.save_dataset(user, "a.csv", "general", {}, b"a\n1\n", 1)
    v2 = storage.save_dataset(user, "a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                              parent_id=root, label="cleaned")
    v3 = storage.save_dataset(user, "a.csv · cleaned v3", "general", {}, b"a\n1\n2\n3\n", 3,
                              parent_id=v2, label="cleaned")
    assert [v["id"] for v in storage.list_dataset_versions(user, v2)] == [root, v2, v3]
    assert [v["id"] for v in storage.list_dataset_versions(user, v3)] == [root, v2, v3]


def test_deleting_one_version_keeps_its_siblings(owner):
    user = owner["id"]
    root = storage.save_dataset(user, "a.csv", "general", {}, b"a\n1\n", 1)
    v2 = storage.save_dataset(user, "a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                              parent_id=root, label="cleaned")
    v3 = storage.save_dataset(user, "a.csv · cleaned v3", "general", {}, b"a\n1\n3\n", 2,
                              parent_id=root, label="cleaned")
    storage.delete_dataset(user, v2)
    assert [v["id"] for v in storage.list_dataset_versions(user, root)] == [root, v3]


def test_users_cannot_see_or_delete_each_others_data(owner, other_user):
    mine = storage.save_dataset(owner["id"], "mine.csv", "general", {}, b"a\n1\n", 1)
    theirs = storage.save_dataset(other_user["id"], "theirs.csv", "general", {}, b"a\n1\n", 1)

    # Same bytes still produce separate datasets, one per account.
    assert mine != theirs
    assert [d["id"] for d in storage.list_datasets(owner["id"])] == [mine]
    assert [d["id"] for d in storage.list_datasets(other_user["id"])] == [theirs]

    with pytest.raises(ValueError):
        storage.get_dataset(other_user["id"], mine)
    with pytest.raises(ValueError):
        storage.delete_dataset(other_user["id"], mine)
    with pytest.raises(ValueError):
        storage.create_conversation(other_user["id"], mine, "Q")

    conversation = storage.create_conversation(owner["id"], mine, "Q")
    storage.add_message(owner["id"], conversation, "user", "Q")
    dashboard = storage.save_dashboard(owner["id"], mine, "Board", [("Chart", b"img")])

    with pytest.raises(ValueError):
        storage.get_conversation(other_user["id"], conversation)
    with pytest.raises(ValueError):
        storage.get_messages(other_user["id"], conversation)
    with pytest.raises(ValueError):
        storage.delete_conversation(other_user["id"], conversation)
    with pytest.raises(ValueError):
        storage.get_dashboard_charts(other_user["id"], dashboard)
    with pytest.raises(ValueError):
        storage.delete_dashboard(other_user["id"], dashboard)

    # ...and the owner's data is still intact.
    assert storage.get_dataset(owner["id"], mine)["id"] == mine
    assert storage.get_conversation(owner["id"], conversation)["id"] == conversation
    assert storage.get_dashboard_charts(owner["id"], dashboard)
