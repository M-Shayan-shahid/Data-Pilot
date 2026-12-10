"""Storage: dataset versions, conversations, dashboards, deletion cascade."""
import pytest

import storage


def test_dataset_dedupe_and_versions(temp_db):
    root = storage.save_dataset("a.csv", "general", {}, b"a,b\n1,2\n", 1)
    assert storage.save_dataset("a.csv", "general", {}, b"a,b\n1,2\n", 1) == root

    v2 = storage.save_dataset("a.csv · cleaned v2", "general", {}, b"a,b\n1,2\n3,4\n", 2,
                              parent_id=root, label="cleaned", cleaning_config={"trim_text": True})
    assert [v["id"] for v in storage.list_dataset_versions(root)] == [root, v2]

    record = storage.get_dataset(v2)
    assert record["parent_id"] == root
    assert record["label"] == "cleaned"
    assert record["cleaning_config"] == {"trim_text": True}
    assert record["mapping"] == {}


def test_conversation_dataset_can_be_repointed(temp_db):
    old = storage.save_dataset("a.csv", "sales", {"date": "D"}, b"a\n1\n", 1)
    new = storage.save_dataset("a.csv · cleaned v2", "sales", {"date": "D"}, b"a\n1\n2\n", 2,
                               parent_id=old, label="cleaned")
    conversation = storage.create_conversation(old, "How many rows?")
    storage.add_message(conversation, "user", "How many rows?")
    storage.add_message(conversation, "assistant", "Two rows.", ["overview"], [b"png"])

    storage.set_conversation_dataset(conversation, new)
    assert storage.get_conversation(conversation)["dataset_id"] == new
    assert [m["role"] for m in storage.get_messages(conversation)] == ["user", "assistant"]


def test_deleting_root_deletes_versions_conversations_dashboards(temp_db):
    root = storage.save_dataset("a.csv", "general", {}, b"a\n1\n", 1)
    version = storage.save_dataset("a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                                   parent_id=root, label="cleaned")
    conversation = storage.create_conversation(version, "Q")
    storage.save_dashboard(version, "Board", [("Chart", b"img")])

    storage.delete_dataset(root)

    assert storage.list_datasets() == []
    assert storage.list_dataset_versions(version) == []
    assert storage.list_conversations() == []
    assert storage.list_dashboards() == []


def test_missing_dataset_raises(temp_db):
    with pytest.raises(ValueError):
        storage.get_dataset(9999)


def test_versions_report_rows_and_parent(temp_db):
    root = storage.save_dataset("a.csv", "general", {}, b"a\n1\n", 1)
    v2 = storage.save_dataset("a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                              parent_id=root, label="cleaned")
    versions = storage.list_dataset_versions(root)
    assert versions[0]["parent_id"] is None
    assert versions[1]["n_rows"] == 2
    assert versions[1]["id"] == v2


def test_versions_visible_from_a_cleaned_version(temp_db):
    root = storage.save_dataset("a.csv", "general", {}, b"a\n1\n", 1)
    v2 = storage.save_dataset("a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                              parent_id=root, label="cleaned")
    v3 = storage.save_dataset("a.csv · cleaned v3", "general", {}, b"a\n1\n2\n3\n", 3,
                              parent_id=v2, label="cleaned")
    assert [v["id"] for v in storage.list_dataset_versions(v2)] == [root, v2, v3]
    assert [v["id"] for v in storage.list_dataset_versions(v3)] == [root, v2, v3]


def test_deleting_one_version_keeps_its_siblings(temp_db):
    root = storage.save_dataset("a.csv", "general", {}, b"a\n1\n", 1)
    v2 = storage.save_dataset("a.csv · cleaned v2", "general", {}, b"a\n1\n2\n", 2,
                              parent_id=root, label="cleaned")
    v3 = storage.save_dataset("a.csv · cleaned v3", "general", {}, b"a\n1\n3\n", 2,
                              parent_id=root, label="cleaned")
    storage.delete_dataset(v2)
    assert [v["id"] for v in storage.list_dataset_versions(root)] == [root, v3]
