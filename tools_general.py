"""
tools_general.py - Analysis tools for ANY tabular CSV (not only sales data).

Used when the uploaded file has no sales columns (for example tips.csv or diamonds.csv).
Like tools.py, this file contains no LLM code. The general agents call these tools.
"""
import os
import re

import numpy as np
import pandas as pd

import tools as T  # also sets the matplotlib backend
import matplotlib.pyplot as plt
from tools import safe_tool

MAX_CATEGORIES = 20   # a column with more distinct values than this is not treated as a category
MAX_BARS = 12         # maximum number of bars, boxes or groups drawn in one chart
SCATTER_SAMPLE = 3000  # scatter plots use a random sample so big files stay fast
AGGREGATIONS = ("mean", "sum", "median", "count", "min", "max")
GENERAL_CHART_KINDS = [
    "histogram",            # distribution of one numeric column (x)
    "box",                  # spread of a numeric column (y), optionally by category (x)
    "scatter",              # relationship between two numeric columns (x, y), optional hue
    "bar",                  # average of a numeric column (y) by category (x)
    "count_bar",            # number of rows per category (x)
    "pie",                  # share of each category (x), or sum of y by category
    "correlation_heatmap",  # correlations between all numeric columns
]
PREFERRED_TARGETS = [
    "price", "revenue", "sales", "amount", "total_bill", "total", "income",
    "salary", "profit", "cost", "score", "value",
]


# ---------------------------------------------------------------
# 1. LOADING AND MODE DETECTION
# ---------------------------------------------------------------
def prepare_general(raw):
    """Light cleaning for any CSV: tidy column names, drop empty rows, parse date columns."""
    df = raw.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all").reset_index(drop=True)
    if df.empty:
        raise ValueError("This CSV has no data rows.")
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]) and "date" in col.lower():
            parsed = pd.to_datetime(df[col], errors="coerce")
            if parsed.notna().mean() > 0.8:
                df[col] = parsed
    return df


def detect_mode(raw):
    """'sales' if the CSV has date, product, quantity and price columns, otherwise 'general'."""
    mapping = T.guess_mapping(raw)
    return "sales" if all(key in mapping for key in T.REQUIRED) else "general"


def build_dataset(raw, mapping=None, mode="auto"):
    """Return (mode, dataframe). mode = auto / sales / general."""
    if mode == "auto":
        mode = detect_mode(raw)
    if mode == "sales":
        mapping = mapping or T.guess_mapping(raw)
        return "sales", T.clean_data(T.standardize_columns(raw, mapping))
    return "general", prepare_general(raw)


def column_types(df):
    """Split columns into numeric, datetime and categorical."""
    numeric = [c for c in df.columns
               if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    dates = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
    categorical = [c for c in df.columns if c not in numeric and c not in dates]
    return {"numeric": numeric, "categorical": categorical, "datetime": dates}


# ---------------------------------------------------------------
# 2. HELPERS
# ---------------------------------------------------------------
def _col(df, name):
    """Find a column by name (not case sensitive)."""
    if not name or not str(name).strip():
        raise ValueError("A column name is required.")
    lookup = {c.lower().strip(): c for c in df.columns}
    key = str(name).lower().strip()
    if key not in lookup:
        raise ValueError(f"Column '{name}' not found. Available columns: {list(df.columns)}")
    return lookup[key]


def _numeric_col(df, name):
    col = _col(df, name)
    if not pd.api.types.is_numeric_dtype(df[col]):
        raise ValueError(f"Column '{col}' is not numeric. Numeric columns: {column_types(df)['numeric']}")
    return col


def _group_labels(df, name):
    """Turn a column into group labels. Continuous numbers become 5 equal-sized ranges."""
    col = _col(df, name)
    series = df[col]
    if pd.api.types.is_datetime64_any_dtype(series):
        labels = series.dt.to_period("M").astype(str)
    elif pd.api.types.is_numeric_dtype(series) and series.nunique() > MAX_CATEGORIES:
        try:
            labels = pd.qcut(series, q=5, duplicates="drop").astype(str)
        except ValueError:
            raise ValueError(f"Column '{col}' cannot be split into groups.")
    else:
        labels = series.astype(str)
    return labels.where(series.notna())


def _apply_filter(df, filter_column, filter_value):
    """Optional single filter, for example smoker = Yes, or carat > 2."""
    if not filter_column:
        return df
    col = _col(df, filter_column)
    value = str(filter_value).strip()
    if value == "":
        raise ValueError("filter_value is required when filter_column is given.")

    if pd.api.types.is_numeric_dtype(df[col]):
        match = re.match(r"^(>=|<=|>|<|=)?\s*(-?\d+(\.\d+)?)$", value)
        if not match:
            raise ValueError(f"filter_value for numeric column '{col}' must be a number, "
                             f"optionally with >, <, >= or <= (for example '>2').")
        operator, number = match.group(1) or "=", float(match.group(2))
        series = df[col]
        mask = {
            ">": series > number, "<": series < number, ">=": series >= number,
            "<=": series <= number, "=": series == number,
        }[operator]
        result = df[mask]
    else:
        result = df[df[col].astype(str).str.lower() == value.lower()]

    if result.empty:
        examples = sorted(df[col].dropna().astype(str).unique())[:15]
        raise ValueError(f"No rows match {col} {value}. Example values in this column: {examples}")
    return result


def _category_columns(df):
    """Columns that make good categories: text columns first, then numbers with few distinct values."""
    types = column_types(df)
    text = [c for c in types["categorical"] if df[c].nunique() <= MAX_CATEGORIES]
    small_numbers = [c for c in types["numeric"] if df[c].nunique() <= 10]
    return text + small_numbers


def _pick_target(df, numeric):
    """Choose the most likely 'main' numeric column (price, total, revenue...)."""
    lower = {c.lower(): c for c in numeric}
    for name in PREFERRED_TARGETS:
        if name in lower:
            return lower[name]
    return numeric[0]


def _num(value):
    """Short label for chart numbers."""
    value = float(value)
    if abs(value) >= 1000:
        return T._fmt(value)
    return f"{value:,.2f}".rstrip("0").rstrip(".") or "0"


def _axis_numbers(ax, axis, values):
    """Use K/M number format only when the values are large."""
    values = np.asarray(values, dtype=float)
    if values.size and np.nanmax(np.abs(values)) >= 1000:
        T._money_axis(ax, axis)


def _axis_labels(ax, th, x=None, y=None):
    if x:
        ax.set_xlabel(x, color=th["muted"], fontsize=9)
    if y:
        ax.set_ylabel(y, color=th["muted"], fontsize=9)


def _rotate_labels(ax, labels):
    if labels and max(len(str(label)) for label in labels) > 8:
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")


# ---------------------------------------------------------------
# 3. ANALYSIS TOOLS (called by the general agents)
# ---------------------------------------------------------------
@safe_tool
def dataset_overview(df):
    """Rows, columns, types, missing values, duplicates and summary statistics."""
    types = column_types(df)
    missing = df.isna().sum()
    numeric_summary = {
        c: {
            "mean": round(float(df[c].mean()), 3),
            "median": round(float(df[c].median()), 3),
            "min": round(float(df[c].min()), 3),
            "max": round(float(df[c].max()), 3),
        }
        for c in types["numeric"]
    }
    categorical_summary = {
        c: {
            "unique_values": int(df[c].nunique()),
            "top_values": {str(k): int(v) for k, v in df[c].value_counts().head(5).items()},
        }
        for c in types["categorical"]
    }
    return {
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "column_types": types,
        "missing_values": {c: int(n) for c, n in missing.items() if n > 0} or "none",
        "duplicate_rows": int(df.duplicated().sum()),
        "numeric_summary": numeric_summary,
        "categorical_summary": categorical_summary,
    }


@safe_tool
def column_stats(df, column, filter_column="", filter_value=""):
    """Statistics of one column (numeric statistics or category counts), with an optional filter."""
    col = _col(df, column)
    data = _apply_filter(df, filter_column, filter_value)
    series = data[col].dropna()
    result = {"column": col, "rows_used": int(len(series))}
    if filter_column:
        result["filter"] = f"{filter_column} {filter_value}"

    if pd.api.types.is_numeric_dtype(series):
        result.update({
            "type": "numeric",
            "mean": round(float(series.mean()), 3),
            "median": round(float(series.median()), 3),
            "std": round(float(series.std()), 3),
            "min": round(float(series.min()), 3),
            "q25": round(float(series.quantile(0.25)), 3),
            "q75": round(float(series.quantile(0.75)), 3),
            "max": round(float(series.max()), 3),
            "skewness": round(float(series.skew()), 3),
        })
    else:
        counts = series.astype(str).value_counts()
        result.update({
            "type": "categorical",
            "unique_values": int(counts.size),
            "top_values": {k: int(v) for k, v in counts.head(10).items()},
            "top_values_percent": {k: round(v / len(series) * 100, 1) for k, v in counts.head(10).items()},
        })
    return result


@safe_tool
def group_summary(df, group_by, metric="", agg="mean", top_n=10, filter_column="", filter_value=""):
    """Compare groups: average, sum, median, count, min or max of a numeric column by category."""
    if agg not in AGGREGATIONS:
        raise ValueError(f"'agg' must be one of: {', '.join(AGGREGATIONS)}")
    data = _apply_filter(df, filter_column, filter_value)
    group_col = _col(data, group_by)
    labels = _group_labels(data, group_by)

    if agg == "count" and not metric:
        values = labels.value_counts()
        counts = values
        metric_name = "rows"
    else:
        metric_col = _numeric_col(data, metric)
        frame = pd.DataFrame({"g": labels, "v": data[metric_col]}).dropna()
        values = frame.groupby("g")["v"].agg(agg)
        counts = frame.groupby("g")["v"].count()
        metric_name = metric_col

    values = values.sort_values(ascending=False)
    top = values.head(int(top_n))
    result = {
        "group_by": group_col,
        "metric": metric_name,
        "aggregation": agg,
        "total_groups": int(values.size),
        "groups": {str(k): round(float(v), 3) for k, v in top.items()},
        "rows_in_group": {str(k): int(counts[k]) for k in top.index},
    }
    if filter_column:
        result["filter"] = f"{filter_column} {filter_value}"
    return result


@safe_tool
def correlation(df, column=""):
    """Correlations between numeric columns (all pairs, or one column against the others)."""
    numeric = column_types(df)["numeric"]
    if len(numeric) < 2:
        raise ValueError("At least two numeric columns are needed to calculate correlations.")
    matrix = df[numeric].corr()

    if column:
        col = _numeric_col(df, column)
        series = matrix[col].drop(col).dropna()
        ranked = series.reindex(series.abs().sort_values(ascending=False).index)
        return {
            "column": col,
            "correlations": {k: round(float(v), 3) for k, v in ranked.items()},
            "note": "Correlation shows association, not causation.",
        }

    pairs = []
    for i, a in enumerate(numeric):
        for b in numeric[i + 1:]:
            value = matrix.loc[a, b]
            if pd.notna(value):
                pairs.append((abs(float(value)), a, b, float(value)))
    pairs.sort(reverse=True)
    return {
        "top_correlated_pairs": [
            {"columns": [a, b], "correlation": round(v, 3)} for _, a, b, v in pairs[:10]
        ],
        "note": "Correlation shows association, not causation.",
    }


@safe_tool
def find_outliers(df, column):
    """Find outliers in a numeric column with the IQR rule."""
    col = _numeric_col(df, column)
    series = df[col].dropna()
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    iqr = q3 - q1
    low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    outliers = series[(series < low) | (series > high)]
    return {
        "column": col,
        "method": "IQR rule (1.5 x IQR)",
        "lower_bound": round(float(low), 3),
        "upper_bound": round(float(high), 3),
        "outlier_count": int(outliers.size),
        "outlier_percent": round(outliers.size / len(series) * 100, 2),
        "largest_outliers": [round(float(v), 3) for v in outliers.sort_values(ascending=False).head(5)],
        "smallest_outliers": [round(float(v), 3) for v in outliers.sort_values().head(5)],
    }


# ---------------------------------------------------------------
# 4. CHARTS (same light and dark styling as tools.py)
# ---------------------------------------------------------------
def _make_general_chart(df, kind="histogram", x="", y="", hue="", out_dir=None):
    """Create a chart for any dataset, save it as a PNG file and return the file path."""
    if kind not in GENERAL_CHART_KINDS:
        raise ValueError(f"kind must be one of: {', '.join(GENERAL_CHART_KINDS)}")

    th = T._theme()
    c = T.CHART_COLORS
    fig, ax = plt.subplots(figsize=(8, 4.8))
    T._style(fig, ax, th)
    parts = []

    try:
        if kind == "histogram":
            col = _numeric_col(df, x)
            values = df[col].dropna()
            ax.hist(values, bins=30, color=c[0], edgecolor=th["bg"], alpha=0.95)
            ax.axvline(values.mean(), color=c[2], linestyle="--", linewidth=2, label=f"Mean: {_num(values.mean())}")
            _axis_numbers(ax, "x", values)
            T._grid(ax, th, "y")
            _axis_labels(ax, th, col, "Count")
            T._title(ax, th, f"Distribution of {col}")
            T._legend(ax, th)
            parts = [kind, col]

        elif kind == "box":
            ycol = _numeric_col(df, y)
            if x:
                frame = pd.DataFrame({"g": _group_labels(df, x), "v": df[ycol]}).dropna()
                order = frame.groupby("g")["v"].median().sort_values(ascending=False).head(MAX_BARS).index
                groups = [frame.loc[frame["g"] == g, "v"].values for g in order]
                names = [str(g) for g in order]
                title = f"{ycol} by {_col(df, x)}"
                parts = [kind, x, ycol]
            else:
                groups, names, title = [df[ycol].dropna().values], [ycol], f"Spread of {ycol}"
                parts = [kind, ycol]
            ax.boxplot(
                groups,
                patch_artist=True,
                boxprops={"facecolor": c[0], "edgecolor": th["fg"], "alpha": 0.75},
                medianprops={"color": c[2], "linewidth": 2},
                whiskerprops={"color": th["muted"]},
                capprops={"color": th["muted"]},
                flierprops={"marker": "o", "markersize": 2.5, "markerfacecolor": th["muted"],
                            "markeredgecolor": "none", "alpha": 0.4},
            )
            ax.set_xticks(range(1, len(names) + 1))
            ax.set_xticklabels(names)
            _rotate_labels(ax, names)
            _axis_numbers(ax, "y", np.concatenate(groups))
            T._grid(ax, th, "y")
            _axis_labels(ax, th, None if not x else _col(df, x), ycol)
            T._title(ax, th, title)

        elif kind == "scatter":
            xcol, ycol = _numeric_col(df, x), _numeric_col(df, y)
            frame = pd.DataFrame({"x": df[xcol], "y": df[ycol]})
            if hue:
                frame["g"] = _group_labels(df, hue)
            frame = frame.dropna()
            if len(frame) > SCATTER_SAMPLE:
                frame = frame.sample(SCATTER_SAMPLE, random_state=0)
            if hue:
                for i, group in enumerate(frame["g"].value_counts().head(8).index):
                    part = frame[frame["g"] == group]
                    ax.scatter(part["x"], part["y"], s=14, alpha=0.55, color=c[i % len(c)],
                               label=str(group), edgecolors="none")
                legend = ax.legend(frameon=False, fontsize=8, markerscale=1.6)
                for text in legend.get_texts():
                    text.set_color(th["fg"])
                title = f"{ycol} vs {xcol} by {_col(df, hue)}"
                parts = [kind, xcol, ycol, hue]
            else:
                ax.scatter(frame["x"], frame["y"], s=14, alpha=0.5, color=c[0], edgecolors="none")
                title = f"{ycol} vs {xcol}"
                parts = [kind, xcol, ycol]
            _axis_numbers(ax, "x", frame["x"])
            _axis_numbers(ax, "y", frame["y"])
            T._grid(ax, th, "both")
            _axis_labels(ax, th, xcol, ycol)
            T._title(ax, th, title)

        elif kind in ("bar", "count_bar"):
            xcol = _col(df, x)
            labels = _group_labels(df, x)
            if kind == "bar" and y:
                ycol = _numeric_col(df, y)
                frame = pd.DataFrame({"g": labels, "v": df[ycol]}).dropna()
                values = frame.groupby("g")["v"].mean()
                title, ylabel = f"Average {ycol} by {xcol}", f"Average {ycol}"
                parts = [kind, xcol, ycol]
            else:
                values = labels.dropna().value_counts()
                title, ylabel = f"Number of rows by {xcol}", "Count"
                parts = [kind, xcol]
            values = values.sort_values(ascending=False).head(MAX_BARS)
            names = [str(k) for k in values.index]
            bars = ax.bar(names, values.values, color=c[0], width=0.6)
            ax.bar_label(bars, labels=[_num(v) for v in values.values], color=th["fg"], padding=4, fontsize=8)
            ax.margins(y=0.12)
            _rotate_labels(ax, names)
            _axis_numbers(ax, "y", values.values)
            T._grid(ax, th, "y")
            _axis_labels(ax, th, xcol, ylabel)
            T._title(ax, th, title)

        elif kind == "pie":
            xcol = _col(df, x)
            labels = _group_labels(df, x)
            if y:
                ycol = _numeric_col(df, y)
                frame = pd.DataFrame({"g": labels, "v": df[ycol]}).dropna()
                series = frame.groupby("g")["v"].sum()
                title = f"Share of total {ycol} by {xcol}"
                parts = [kind, xcol, ycol]
            else:
                series = labels.dropna().value_counts()
                title = f"Share of rows by {xcol}"
                parts = [kind, xcol]
            T._donut(ax, series, th, title)

        elif kind == "correlation_heatmap":
            numeric = column_types(df)["numeric"]
            if len(numeric) < 2:
                raise ValueError("At least two numeric columns are needed for a correlation heatmap.")
            cols = numeric[:12]
            matrix = df[cols].corr()
            fig.set_size_inches(7.2, 6)
            image = ax.imshow(matrix.values, cmap="coolwarm", vmin=-1, vmax=1)
            ax.set_xticks(range(len(cols)))
            ax.set_xticklabels(cols, rotation=40, ha="right")
            ax.set_yticks(range(len(cols)))
            ax.set_yticklabels(cols)
            for i in range(len(cols)):
                for j in range(len(cols)):
                    value = matrix.values[i, j]
                    ax.text(j, i, f"{value:.2f}", ha="center", va="center", fontsize=8,
                            color="#FFFFFF" if abs(value) > 0.6 else "#191825")
            colorbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
            colorbar.ax.tick_params(colors=th["muted"], labelsize=8)
            colorbar.outline.set_visible(False)
            for side in ax.spines.values():
                side.set_visible(False)
            T._title(ax, th, "Correlation Heatmap")
            parts = [kind]

        fig.tight_layout()
        out_dir = out_dir or T.CHARTS_DIR
        os.makedirs(out_dir, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", "_".join(str(p) for p in parts).lower()).strip("-")
        path = os.path.join(out_dir, f"g_{slug}_{T._chart_state['mode']}.png")
        fig.savefig(path, dpi=140, facecolor=fig.get_facecolor())
    finally:
        plt.close(fig)

    return {"chart_path": path}


@safe_tool
def make_general_chart(df, kind="histogram", x="", y="", hue="", out_dir=None):
    """Create a chart for any dataset, save it in out_dir and return the file path."""
    with T._CHART_LOCK:
        return _make_general_chart(df, kind=kind, x=x, y=y, hue=hue, out_dir=out_dir)


# ---------------------------------------------------------------
# 5. SUGGESTIONS FOR THE UI (example questions and dashboard charts)
# ---------------------------------------------------------------
def suggest_questions(df):
    """Example questions that fit the columns of this dataset."""
    numeric = column_types(df)["numeric"]
    cats = _category_columns(df)
    questions = [("📋 Overview", "Give me an overview of this dataset")]
    if len(numeric) >= 2:
        questions.append(("🔗 Correlations", "Which columns are most correlated?"))
    if numeric:
        target = _pick_target(df, numeric)
        questions.append(("📊 Distribution", f"Show the distribution of {target}"))
        group = next((c for c in cats if c != target), None)
        if group:
            questions.append(("🧮 Group average", f"What is the average {target} by {group}?"))
    return questions[:4]


def suggest_dashboard(df, limit=6):
    """Automatic dashboard charts for any dataset. Returns a list of make_general_chart arguments."""
    numeric = column_types(df)["numeric"]
    cats = _category_columns(df)
    charts = []
    if not numeric and not cats:
        return charts

    if numeric:
        target = _pick_target(df, numeric)
        charts.append({"kind": "histogram", "x": target})
        if len(numeric) >= 2:
            charts.append({"kind": "correlation_heatmap"})
        main_cats = [c for c in cats if c != target]
        if main_cats:
            charts.append({"kind": "bar", "x": main_cats[0], "y": target})
            charts.append({"kind": "pie", "x": main_cats[0]})
            box_group = main_cats[1] if len(main_cats) > 1 else main_cats[0]
            charts.append({"kind": "box", "x": box_group, "y": target})
        others = [c for c in numeric if c != target]
        if others:
            matrix = df[numeric].corr()[target].drop(target).abs()
            best = matrix.idxmax() if matrix.notna().any() else others[0]
            scatter = {"kind": "scatter", "x": best, "y": target}
            if main_cats:
                scatter["hue"] = main_cats[0]
            charts.append(scatter)
    else:
        charts.append({"kind": "count_bar", "x": cats[0]})
        charts.append({"kind": "pie", "x": cats[0]})
    return charts[:limit]


# ---------------------------------------------------------------
# 6. SELF TEST: python tools_general.py tips.csv
# ---------------------------------------------------------------
if __name__ == "__main__":
    import sys

    path = sys.argv[1] if len(sys.argv) > 1 else "tips.csv"
    raw = pd.read_csv(path)
    mode, data = build_dataset(raw)
    print("Detected mode:", mode, "| shape:", data.shape)
    if mode == "general":
        print("\nOverview:", dataset_overview(data))
        print("\nCorrelation:", correlation(data))
        print("\nSuggested questions:", suggest_questions(data))
        for params in suggest_dashboard(data):
            for theme in ("light", "dark"):
                T.set_chart_theme(theme)
                print(f"Chart [{theme}] {params}:", make_general_chart(data, **params))
        print("\nError test (unknown column):", group_summary(data, group_by="nope", metric="x"))