"""Accounts, bearer sessions and tenant isolation."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api.core as core
import api.main as api_main
import auth
import storage

SAMPLE_CSV = Path(__file__).resolve().parents[1] / "sales.csv"


@pytest.fixture()
def client(temp_db):
    with TestClient(api_main.app) as test_client:
        yield test_client


def _signup(client, email="alice@example.com", name="Alice", password="password123"):
    response = client.post(
        "/api/auth/signup", json={"email": email, "name": name, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_password_hashing_round_trip():
    encoded = auth.hash_password("password123")
    assert encoded.startswith("pbkdf2_sha256$")
    assert auth.verify_password("password123", encoded)
    assert not auth.verify_password("wrong-password", encoded)
    assert not auth.verify_password("password123", "not-a-hash")


def test_signup_login_and_session_lifecycle(owner, client):
    assert owner["email"] == "owner@example.com"

    # Weak passwords and duplicate emails are rejected.
    assert client.post(
        "/api/auth/signup",
        json={"email": "weak@example.com", "name": "Weak", "password": "short"},
    ).status_code == 400
    assert client.post(
        "/api/auth/signup",
        json={"email": "OWNER@example.com", "name": "Dup", "password": "password123"},
    ).status_code == 400

    # Correct credentials return a token; wrong ones do not.
    ok = client.post(
        "/api/auth/login",
        json={"email": "owner@example.com", "password": "password123"},
    )
    assert ok.status_code == 200
    token = ok.json()["token"]
    assert client.post(
        "/api/auth/login",
        json={"email": "owner@example.com", "password": "nope-nope"},
    ).status_code == 401

    me = client.get("/api/auth/me", headers=_headers(token))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "owner@example.com"

    assert client.post("/api/auth/logout", headers=_headers(token)).status_code == 200
    assert client.get("/api/auth/me", headers=_headers(token)).status_code == 401


def test_protected_routes_require_a_token(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/bootstrap").status_code == 401
    assert client.get("/api/datasets").status_code == 401
    assert client.get("/api/conversations").status_code == 401
    assert client.post("/api/chat", json={
        "dataset_id": 1, "thread_id": "t", "conversation_id": None, "question": "hi",
    }).status_code == 401


def test_api_keys_data_to_the_signed_in_user(client):
    alice = _signup(client)

    # Alice can load the bundled sample and see only her datasets.
    boot = client.get("/api/bootstrap", headers=_headers(alice["token"]))
    assert boot.status_code == 200
    assert boot.json()["sample_id"] is not None
    alice_datasets = client.get("/api/datasets", headers=_headers(alice["token"])).json()
    alice_ids = {row["id"] for row in alice_datasets}
    assert alice_ids

    # Bob starts with an empty (but working) workspace.
    bob = _signup(client, "bob@example.com", "Bob")
    bob_datasets = client.get("/api/datasets", headers=_headers(bob["token"])).json()
    assert bob_datasets == []

    # Bob cannot read or delete Alice's dataset, and cannot chat against it.
    dataset_id = sorted(alice_ids)[0]
    assert client.get(
        f"/api/datasets/{dataset_id}", headers=_headers(bob["token"])
    ).status_code == 404
    assert client.delete(
        f"/api/datasets/{dataset_id}", headers=_headers(bob["token"])
    ).status_code == 404
    assert client.post("/api/chat", headers=_headers(bob["token"]), json={
        "dataset_id": dataset_id, "thread_id": "bob", "conversation_id": None,
        "question": "How many rows?",
    }).status_code == 400

    # Alice still has her data.
    assert client.get(
        f"/api/datasets/{dataset_id}", headers=_headers(alice["token"])
    ).status_code == 200


def test_cached_charts_and_frames_stay_private(client):
    """A warm in-process cache must never bypass the ownership check."""
    alice = _signup(client)
    dataset_id = client.get(
        "/api/bootstrap", headers=_headers(alice["token"])
    ).json()["sample_id"]
    assert dataset_id is not None

    # Prime the frame cache through Alice's own request.
    preview = client.post(
        "/api/cleaning/preview",
        headers=_headers(alice["token"]),
        json={"dataset_id": dataset_id, "config": {}},
    )
    assert preview.status_code == 200, preview.text

    # Simulate an already-generated dashboard payload for Alice's dataset.
    core._dashboard_cache[(dataset_id, "light")] = [
        {"title": "Alice only", "data_url": "data:image/png;base64,AA=="}
    ]

    bob = _signup(client, "bob@example.com", "Bob")
    assert client.post(
        "/api/cleaning/preview",
        headers=_headers(bob["token"]),
        json={"dataset_id": dataset_id, "config": {}},
    ).status_code == 400
    assert client.get(
        f"/api/dashboard/{dataset_id}", headers=_headers(bob["token"])
    ).status_code == 404

    # Alice's cached dashboard still works for Alice.
    mine = client.get(f"/api/dashboard/{dataset_id}", headers=_headers(alice["token"]))
    assert mine.status_code == 200
    assert mine.json()["charts"][0]["title"] == "Alice only"


def test_upload_replaces_the_sample_dataset(client):
    alice = _signup(client)
    boot = client.get("/api/bootstrap", headers=_headers(alice["token"])).json()
    sample_id = boot["sample_id"]
    assert sample_id is not None
    assert [d["id"] for d in boot["datasets"]] == [sample_id]

    upload = client.post(
        "/api/datasets",
        headers=_headers(alice["token"]),
        files={"file": ("mine.csv", b"city,visitors\nParis,10\nLondon,20\n", "text/csv")},
        data={"mode": "general"},
    )
    assert upload.status_code == 200, upload.text
    uploaded_id = upload.json()["id"]
    assert uploaded_id != sample_id

    # The sample record disappears, leaving only the uploaded dataset.
    datasets = client.get("/api/datasets", headers=_headers(alice["token"])).json()
    assert [d["id"] for d in datasets] == [uploaded_id]
    assert datasets[0]["name"] == "mine.csv"

    # Reloading the app must not re-seed the sample for this account.
    again = client.get("/api/bootstrap", headers=_headers(alice["token"])).json()
    assert again["sample_id"] is None
    assert [d["id"] for d in again["datasets"]] == [uploaded_id]

    # A different account still gets the demo on its own first run.
    bob = _signup(client, "bob@example.com", "Bob")
    bob_boot = client.get("/api/bootstrap", headers=_headers(bob["token"])).json()
    assert bob_boot["sample_id"] is not None
    assert bob_boot["sample_id"] != uploaded_id


def test_uploading_the_sample_file_turns_its_record_into_an_upload(client):
    alice = _signup(client)
    sample_id = client.get(
        "/api/bootstrap", headers=_headers(alice["token"])
    ).json()["sample_id"]

    upload = client.post(
        "/api/datasets",
        headers=_headers(alice["token"]),
        files={"file": ("my-sales.csv", SAMPLE_CSV.read_bytes(), "text/csv")},
        data={"mode": "auto"},
    )
    assert upload.status_code == 200, upload.text
    assert upload.json()["id"] == sample_id
    assert upload.json()["name"] == "my-sales.csv"

    datasets = client.get("/api/datasets", headers=_headers(alice["token"])).json()
    assert [d["id"] for d in datasets] == [sample_id]
    assert datasets[0]["label"] == "upload"


def test_upload_is_private_to_the_uploader(client):
    alice = _signup(client)
    bob = _signup(client, "bob@example.com", "Bob")
    csv = b"city,visitors\nParis,10\nLondon,20\n"

    upload = client.post(
        "/api/datasets",
        headers=_headers(alice["token"]),
        files={"file": ("cities.csv", csv, "text/csv")},
        data={"mode": "general"},
    )
    assert upload.status_code == 200, upload.text
    dataset_id = upload.json()["id"]

    bob_list = client.get("/api/datasets", headers=_headers(bob["token"])).json()
    assert bob_list == []
    assert client.get(
        f"/api/datasets/{dataset_id}", headers=_headers(bob["token"])
    ).status_code == 404
    assert client.get(
        f"/api/datasets/{dataset_id}/download", headers=_headers(bob["token"])
    ).status_code == 404
    assert client.post(
        "/api/cleaning/preview",
        headers=_headers(bob["token"]),
        json={"dataset_id": dataset_id, "config": {}},
    ).status_code == 400


def test_expired_sessions_are_rejected(temp_db):
    user = auth.create_user("expired@example.com", "Expired", "password123")
    token = storage.create_session(user["id"], "expired-token", "2000-01-01 00:00:00")
    assert auth.user_for_token(token) is None
    assert auth.user_for_token("unknown-token") is None
