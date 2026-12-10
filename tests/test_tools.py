"""Sales tools: numbers are right and charts land in the requested folder."""
import os

import pandas as pd

import tools as T


def test_clean_data_adds_revenue_and_profit(sales_frame):
    assert "revenue" in sales_frame.columns
    assert "profit" in sales_frame.columns
    row = sales_frame.iloc[0]
    assert row["revenue"] == row["quantity"] * row["unit_price"]
    assert row["profit"] == row["revenue"] - row["quantity"] * row["unit_cost"]


def test_top_products_ranks_by_revenue(sales_frame):
    result = T.top_products(sales_frame, n=2)
    assert "error" not in result
    assert list(result["results"])[0] == "Beta"  # 3 x 10 per day beats 2 x 10


def test_revenue_and_profit_summaries(sales_frame):
    revenue = T.revenue_summary(sales_frame, by="month")
    assert "error" not in revenue
    assert revenue["total_revenue"] > 0

    profit = T.profit_summary(sales_frame)
    assert "error" not in profit
    assert profit["total_profit"] > 0


def test_forecast_includes_caveat(sales_frame):
    result = T.forecast_sales(sales_frame, days=7)
    assert "error" not in result
    assert result["forecast_days"] == 7
    assert "moving average" in result["caveat"]
    assert result["forecast_total"] > 0


def test_make_chart_writes_into_given_folder(sales_frame, tmp_path):
    out_dir = tmp_path / "charts"
    result = T.make_chart(sales_frame, kind="top_products", out_dir=str(out_dir))
    assert "error" not in result
    assert os.path.dirname(result["chart_path"]) == str(out_dir)
    assert os.path.getsize(result["chart_path"]) > 0
    assert len(list(out_dir.glob("*.png"))) == 1


def test_make_chart_rejects_unknown_kind(sales_frame):
    result = T.make_chart(sales_frame, kind="does_not_exist")
    assert "error" in result


def test_clean_data_rejects_rows_without_required_values():
    raw = pd.DataFrame({
        "date": ["2026-01-01", "bad-date"],
        "product": ["A", "B"],
        "quantity": [1, 2],
        "unit_price": [5, 5],
    })
    cleaned = T.clean_data(T.standardize_columns(raw, T.guess_mapping(raw)))
    assert len(cleaned) == 1
