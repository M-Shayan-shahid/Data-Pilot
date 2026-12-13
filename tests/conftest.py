"""Shared test setup: project on sys.path, isolated SQLite, sample frames."""
import os
import sys

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import storage  # noqa: E402  (import after sys.path setup)


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    """Point storage at a fresh database for every test."""
    db_file = tmp_path / "test.db"
    monkeypatch.setattr(storage, "DB_PATH", str(db_file))
    storage.init_db()

    # These module-level caches are keyed by dataset id, which restarts at 1 in
    # every test database. Clear them so one test can never see another's frames.
    from api import core

    core._frames.clear()
    core._graphs.clear()
    core._dashboard_cache.clear()
    return str(db_file)


@pytest.fixture()
def owner(temp_db):
    """A registered account; storage calls are scoped to its id."""
    import auth

    return auth.create_user("owner@example.com", "Owner", "password123")


@pytest.fixture()
def other_user(temp_db):
    """A second account, used to prove data is not shared between users."""
    import auth

    return auth.create_user("other@example.com", "Other", "password123")


@pytest.fixture()
def raw_sales():
    """Small raw sales CSV-shaped frame with the standard column names."""
    rows = []
    products = ["Alpha", "Beta"]
    for day in pd.date_range("2026-01-01", periods=40, freq="D"):
        for product in products:
            rows.append({
                "date": day.strftime("%Y-%m-%d"),
                "product": product,
                "quantity": 2 if product == "Alpha" else 3,
                "unit_price": 10.0,
                "unit_cost": 6.0,
                "category": "Hardware" if product == "Alpha" else "Software",
            })
    return pd.DataFrame(rows)


@pytest.fixture()
def sales_frame(raw_sales):
    """Raw sales data run through the same clean-up the app uses."""
    import tools as T

    mapping = T.guess_mapping(raw_sales)
    return T.clean_data(T.standardize_columns(raw_sales, mapping))


@pytest.fixture()
def general_frame():
    """A small non-sales dataset with numbers, categories and missing values."""
    return pd.DataFrame({
        "city": ["Paris", "London", "Paris", "Berlin", "London", "Berlin", None],
        "visitors": [120, 90, 130, 70, 95, 60, 80],
        "spend": [12.5, 10.0, 13.2, 8.5, 9.8, 7.1, 8.0],
        "season": ["summer", "winter", "summer", "winter", "summer", "winter", "summer"],
    })
