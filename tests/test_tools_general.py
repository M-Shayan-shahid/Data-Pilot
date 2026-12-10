"""General-data tools: mode detection, profiling, grouping, charts."""
import os

import pandas as pd

import tools_general as G


def test_build_dataset_detects_sales(raw_sales):
    mode, df = G.build_dataset(raw_sales)
    assert mode == "sales"
    assert "revenue" in df.columns


def test_build_dataset_detects_general(general_frame):
    mode, df = G.build_dataset(general_frame)
    assert mode == "general"
    assert len(df) == len(general_frame)


def test_forced_sales_mode_rejects_non_sales(general_frame):
    try:
        G.build_dataset(general_frame, mode="sales")
    except ValueError as error:
        assert "mapped" in str(error).lower()
    else:  # pragma: no cover - the call must fail
        raise AssertionError("general data must not pass as sales data")


def test_overview_and_group_summary(general_frame):
    overview = G.dataset_overview(general_frame)
    assert "error" not in overview
    assert overview["rows"] == len(general_frame)

    summary = G.group_summary(general_frame, group_by="city", metric="spend", agg="mean")
    assert "error" not in summary
    assert summary["total_groups"] >= 1


def test_column_stats_and_correlation(general_frame):
    stats = G.column_stats(general_frame, "visitors")
    assert "error" not in stats
    assert stats["rows_used"] == general_frame["visitors"].notna().sum()

    corr = G.correlation(general_frame)
    assert "error" not in corr


def test_suggest_dashboard_returns_known_chart_kinds(general_frame):
    charts = G.suggest_dashboard(general_frame)
    assert charts
    for params in charts:
        assert params["kind"] in G.GENERAL_CHART_KINDS


def test_general_chart_writes_into_given_folder(general_frame, tmp_path):
    out_dir = tmp_path / "charts"
    result = G.make_general_chart(general_frame, kind="histogram", x="spend", out_dir=str(out_dir))
    assert "error" not in result
    assert os.path.dirname(result["chart_path"]) == str(out_dir)
    assert os.path.getsize(result["chart_path"]) > 0


def test_general_chart_rejects_unknown_kind(general_frame):
    result = G.make_general_chart(general_frame, kind="nope")
    assert "error" in result


def test_suggest_questions_mentions_real_columns(general_frame):
    questions = G.suggest_questions(general_frame)
    assert len(questions) >= 3
    joined = " ".join(label + " " + example for label, example in questions)
    assert "city" in joined or "spend" in joined
