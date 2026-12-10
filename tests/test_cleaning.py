"""Cleaning engine: profiling, date parsing, fill validation, actual cleaning."""
import numpy as np
import pandas as pd
import pytest

import cleaning


def test_profile_reports_shape_and_quality(general_frame):
    report = cleaning.profile_data(general_frame, "general")
    assert report["rows"] == len(general_frame)
    assert report["columns"] == len(general_frame.columns)
    assert 0 <= report["quality_score"] <= 100
    assert report["missing_pct"] > 0  # the city column has one missing value


def test_parse_dates_handles_several_formats():
    values = pd.Series(["2026-01-02", "2026-03-04", "2026-12-31"])
    assert cleaning._parse_dates(values).notna().all()

    day_first = pd.Series(["02/01/2026", "04/03/2026", "31/12/2026"])
    assert cleaning._parse_dates(day_first).notna().all()

    assert cleaning._parse_dates(pd.Series(["not a date", "still no"])).isna().all()


def test_fill_options_depend_on_column_kind():
    numeric = pd.Series([1.0, 2.0, np.nan])
    text = pd.Series(["a", "b", None])
    dates = pd.to_datetime(pd.Series(["2026-01-01", None]))

    assert "mean" in cleaning.allowed_fill_keys(numeric)
    assert "mean" not in cleaning.allowed_fill_keys(text)
    assert "unknown" in cleaning.allowed_fill_keys(text)
    assert "mean" not in cleaning.allowed_fill_keys(dates)


def test_mean_fill_on_text_is_rejected(general_frame):
    config = {"missing_actions": {"city": "mean"}}
    with pytest.raises(ValueError, match="not a valid missing-value action"):
        cleaning.apply_cleaning(general_frame, config, mode="general")


def test_cleaning_drops_duplicates_and_fills_median(general_frame):
    busy = pd.concat([general_frame, general_frame.iloc[[0]]], ignore_index=True)
    config = {
        "remove_duplicates": True,
        "missing_actions": {"visitors": "median"},
    }
    cleaned, changes = cleaning.apply_cleaning(busy, config, mode="general")

    assert len(cleaned) == len(general_frame)
    assert cleaned["visitors"].isna().sum() == 0
    assert changes


def test_cleaning_can_drop_rows_for_missing(general_frame):
    config = {"missing_actions": {"city": "drop_rows"}}
    cleaned, changes = cleaning.apply_cleaning(general_frame, config, mode="general")
    assert len(cleaned) == len(general_frame) - 1
    assert any("Dropped" in change for change in changes)


def test_sales_required_columns_cannot_be_dropped(sales_frame):
    config = {"drop_columns": ["date"]}
    with pytest.raises(ValueError, match="required sales columns"):
        cleaning.apply_cleaning(sales_frame, config, mode="sales")
