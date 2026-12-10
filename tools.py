"""
tools.py - Pandas tools for the Business Analyst Agent.
This file contains no LLM code. It only cleans data, runs calculations and draws charts.
The agents call these tools.
"""
import functools
import os
import re
import threading

import matplotlib
matplotlib.use("Agg")  # Save charts to files without opening a window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHARTS_DIR = os.getenv("CHARTS_DIR", os.path.join(BASE_DIR, "charts"))
_CHART_LOCK = threading.RLock()  # matplotlib is not thread-safe across Streamlit sessions

REQUIRED = ["date", "product", "quantity", "unit_price"]
# Optional columns (if missing, profit/category questions return a safe error)
OPTIONAL = ["unit_cost", "category"]

# Common column names used by different businesses, used to auto-detect the mapping
SYNONYMS = {
    "date": ["date", "sale date", "order date", "day", "timestamp", "invoice date"],
    "product": ["product", "item", "product name", "item name", "sku", "description"],
    "quantity": ["quantity", "qty", "units", "units sold", "count"],
    "unit_price": ["unit_price", "price", "unit price", "selling price", "rate", "sale price"],
    "unit_cost": ["unit_cost", "cost", "unit cost", "cost price", "purchase price"],
    "category": ["category", "type", "group", "department"],
}

# All chart types supported by make_chart
CHART_KINDS = [
    "top_products",       # horizontal bars: revenue by product
    "monthly_revenue",    # bars: revenue by month
    "revenue_pie",        # donut: revenue share by product
    "category_pie",       # donut: revenue share by category
    "profit_by_product",  # horizontal bars: profit by product
    "monthly_trend",      # lines: revenue (and profit) by month
    "revenue_vs_profit",  # grouped bars: revenue vs profit by month
    "weekday_sales",      # bars: revenue by day of week
    "forecast",           # line: recent daily revenue + 7 day forecast
]


# ---------------------------------------------------------------
# 1. ERROR HANDLING (guardrail): tools return a safe error instead of crashing
# ---------------------------------------------------------------
def safe_tool(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValueError as e:
            return {"error": str(e)}
        except Exception as e:
            return {"error": f"Unexpected problem: {e}"}
    return wrapper


# ---------------------------------------------------------------
# 2. COLUMN MAPPING + CLEANING
# ---------------------------------------------------------------
def guess_mapping(df):
    """Guess which CSV column matches each standard column."""
    lower = {c.lower().strip(): c for c in df.columns}
    mapping = {}
    for standard, names in SYNONYMS.items():
        for name in names:
            if name in lower:
                mapping[standard] = lower[name]
                break
    return mapping


def standardize_columns(df, mapping):
    """
    mapping example: {"date": "Sale Date", "product": "Item", ...}
    Renames columns to the standard names so every tool works on any CSV.
    """
    missing = [c for c in REQUIRED if not mapping.get(c) or mapping[c] not in df.columns]
    if missing:
        raise ValueError(f"These required columns are not mapped: {missing}")
    rename = {v: k for k, v in mapping.items() if v and v in df.columns}
    df = df.rename(columns=rename)
    keep = [c for c in REQUIRED + OPTIONAL if c in df.columns]
    return df[keep].copy()


def clean_data(df):
    """Fix dates and numbers, drop bad rows, and add revenue/profit columns."""
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for col in ["quantity", "unit_price", "unit_cost"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=REQUIRED)                          # remove missing values
    df["product"] = df["product"].astype(str).str.strip()    # remove extra spaces
    df = df[(df["quantity"] > 0) & (df["unit_price"] >= 0)]  # remove invalid rows
    df = df.drop_duplicates()                                # remove duplicate rows

    if df.empty:
        raise ValueError("No valid rows left after cleaning. Please check the CSV and column mapping.")

    df["revenue"] = df["quantity"] * df["unit_price"]
    if "unit_cost" in df.columns:
        df["profit"] = df["revenue"] - df["quantity"] * df["unit_cost"]
    df["month"] = df["date"].dt.to_period("M").astype(str)
    return df.reset_index(drop=True)


def load_sales(path, mapping=None):
    """Read a CSV, standardize the columns and clean it. Auto-detects the mapping if none is given."""
    raw = pd.read_csv(path)
    mapping = mapping or guess_mapping(raw)
    return clean_data(standardize_columns(raw, mapping))


# ---------------------------------------------------------------
# 3. HELPERS
# ---------------------------------------------------------------
def _filter_month(df, month):
    if not month:
        return df
    if month not in set(df["month"]):
        raise ValueError(f"Month '{month}' not found. Available months: {sorted(df['month'].unique())}")
    return df[df["month"] == month]


def _filter_product(df, product):
    if not product:
        return df
    names = df["product"].unique()
    exact = [p for p in names if p.lower() == product.lower().strip()]
    partial = [p for p in names if product.lower().strip() in p.lower()]
    match = exact or partial
    if not match:
        raise ValueError(f"Product '{product}' not found. Available products: {sorted(names)}")
    return df[df["product"].isin(match)]


# ---------------------------------------------------------------
# 4. ANALYSIS TOOLS (called by the agents)
# ---------------------------------------------------------------
@safe_tool
def top_products(df, n=5, by="revenue", month=None):
    """Best selling products. by = revenue / quantity / profit."""
    if by not in ("revenue", "quantity", "profit"):
        raise ValueError("'by' must be one of: revenue, quantity, profit")
    if by == "profit" and "profit" not in df.columns:
        raise ValueError("No cost data in this CSV, so profit cannot be calculated.")
    data = _filter_month(df, month)
    top = data.groupby("product")[by].sum().sort_values(ascending=False).head(int(n))
    return {
        "ranked_by": by,
        "period": month or "all time",
        "results": {k: round(float(v), 2) for k, v in top.items()},
    }


@safe_tool
def revenue_summary(df, by="month"):
    """Revenue and quantity summary. by = month / category / product."""
    if by not in ("month", "category", "product"):
        raise ValueError("'by' must be one of: month, category, product")
    if by == "category" and "category" not in df.columns:
        raise ValueError("No category column in this CSV.")
    cols = ["revenue", "quantity"] + (["profit"] if "profit" in df.columns else [])
    table = df.groupby(by)[cols].sum().round(2)
    return {
        "grouped_by": by,
        "total_revenue": round(float(df["revenue"].sum()), 2),
        "table": table.to_dict(orient="index"),
    }


@safe_tool
def profit_summary(df, month=None):
    """Total profit, margin percentage, best and worst product."""
    if "profit" not in df.columns:
        raise ValueError("No cost data (unit_cost) in this CSV, so profit cannot be calculated.")
    data = _filter_month(df, month)
    revenue = float(data["revenue"].sum())
    profit = float(data["profit"].sum())
    by_product = data.groupby("product")["profit"].sum().sort_values(ascending=False)
    return {
        "period": month or "all time",
        "total_revenue": round(revenue, 2),
        "total_profit": round(profit, 2),
        "profit_margin_percent": round(profit / revenue * 100, 2) if revenue else 0,
        "best_product": by_product.index[0],
        "worst_product": by_product.index[-1],
    }


def _daily_series(df, metric, product=None):
    data = _filter_product(df, product)
    daily = data.groupby("date")[metric].sum()
    full_range = pd.date_range(daily.index.min(), daily.index.max())
    return daily.reindex(full_range, fill_value=0)  # days with no sales count as 0


@safe_tool
def forecast_sales(df, days=7, product=None, metric="revenue"):
    """Forecast the next `days` days using a 14-day moving average."""
    if metric not in ("revenue", "quantity", "profit"):
        raise ValueError("'metric' must be revenue, quantity or profit")
    if metric == "profit" and "profit" not in df.columns:
        raise ValueError("No cost data in this CSV, so profit cannot be forecast.")
    days = int(days)
    if not 1 <= days <= 90:
        raise ValueError("'days' must be between 1 and 90")
    daily = _daily_series(df, metric, product)
    if len(daily) < 14:
        raise ValueError("Need at least 14 days of data to forecast.")
    avg_per_day = float(daily.tail(14).mean())
    forecast_total = avg_per_day * days
    last_total = float(daily.tail(days).sum())
    change = (forecast_total - last_total) / last_total * 100 if last_total else 0
    return {
        "product": product or "all products",
        "metric": metric,
        "method": "14-day moving average",
        "forecast_days": days,
        "avg_per_day": round(avg_per_day, 2),
        "forecast_total": round(forecast_total, 2),
        "last_period_total": round(last_total, 2),
        "change_vs_last_period_percent": round(change, 2),
        "caveat": "Simple 14-day moving average estimate, not a guarantee.",
    }


# ---------------------------------------------------------------
# 5. CHART STYLING (supports light and dark themes)
# ---------------------------------------------------------------
CHART_THEMES = {
    # Data Pilot palette: charts sit on the same white card as the UI so the
    # artwork blends into the dashboard instead of showing a beige rectangle.
    "light": {"bg": "#FFFFFF", "fg": "#191825", "muted": "#6C6C7E", "grid": "#E9EBEF"},
    "dark": {"bg": "#1B1930", "fg": "#F4F5F7", "muted": "#A9AABC", "grid": "#332F52"},
}
CHART_COLORS = [
    "#3A3466",  # indigo (primary)
    "#8B5E76",  # plum
    "#3F8F8B",  # teal
    "#D9A24A",  # amber
    "#5C6DB5",  # periwinkle blue
    "#B5635A",  # terracotta
    "#7D6FA6",  # violet
    "#4F7A5A",  # sage
]
_chart_state = {"mode": "light"}


def set_chart_theme(mode):
    """Choose 'light' or 'dark' for all charts created after this call."""
    _chart_state["mode"] = mode if mode in CHART_THEMES else "light"


def _theme():
    return CHART_THEMES[_chart_state["mode"]]


def _fmt(value):
    """Short number format: 1250000 -> 1.2M."""
    value = float(value)
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= limit:
            return f"{value / limit:.1f}{suffix}"
    return f"{value:,.0f}"


def _style(fig, ax, th):
    fig.patch.set_facecolor(th["bg"])
    ax.set_facecolor(th["bg"])
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(th["grid"])
    ax.tick_params(colors=th["muted"], labelsize=9)


def _title(ax, th, text):
    ax.set_title(text, color=th["fg"], fontsize=13, fontweight="bold", loc="left", pad=14)


def _grid(ax, th, axis):
    ax.grid(axis=axis, color=th["grid"], linewidth=0.8)
    ax.set_axisbelow(True)


def _money_axis(ax, axis):
    formatter = FuncFormatter(lambda v, _: _fmt(v))
    (ax.xaxis if axis == "x" else ax.yaxis).set_major_formatter(formatter)


def _legend(ax, th):
    legend = ax.legend(frameon=False)
    for text in legend.get_texts():
        text.set_color(th["fg"])


def _group_other(series, keep=7):
    """Keep the biggest slices and merge the rest into 'Other'."""
    series = series.sort_values(ascending=False)
    if len(series) <= keep:
        return series
    other = pd.Series({"Other": series.iloc[keep:].sum()})
    return pd.concat([series.iloc[:keep], other])


def _contrast_text(hex_color):
    """Return dark or light label text for a filled chart color."""
    value = hex_color.lstrip("#")
    r, g, b = (int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#FFFFFF" if luminance < 0.62 else "#191825"


def _donut(ax, series, th, title):
    series = series[series > 0]
    if series.empty:
        raise ValueError("There is nothing to show in this chart.")
    series = _group_other(series)
    colors = [CHART_COLORS[i % len(CHART_COLORS)] for i in range(len(series))]
    _, _, percent_labels = ax.pie(
        series.values,
        labels=series.index,
        colors=colors,
        autopct="%1.1f%%",
        startangle=90,
        counterclock=False,
        pctdistance=0.78,
        wedgeprops={"width": 0.45, "edgecolor": th["bg"], "linewidth": 2},
        textprops={"color": th["fg"], "fontsize": 9},
    )
    for label, color in zip(percent_labels, colors):
        label.set_color(_contrast_text(color))
        label.set_fontsize(8)
        label.set_fontweight("bold")
    ax.text(0, 0, f"Total\n{_fmt(series.sum())}", ha="center", va="center",
            color=th["fg"], fontsize=12, fontweight="bold")
    ax.set_aspect("equal")
    _title(ax, th, title)


def _make_chart(df, kind="top_products", product=None, out_dir=None):
    """Create a chart, save it as a PNG file and return the file path."""
    if kind not in CHART_KINDS:
        raise ValueError(f"kind must be one of: {', '.join(CHART_KINDS)}")
    if kind in ("profit_by_product", "revenue_vs_profit") and "profit" not in df.columns:
        raise ValueError("No cost data in this CSV, so profit charts are not available.")
    if kind == "category_pie" and "category" not in df.columns:
        raise ValueError("No category column in this CSV.")

    th = _theme()
    c = CHART_COLORS
    fig, ax = plt.subplots(figsize=(8, 4.8))
    _style(fig, ax, th)

    try:
        if kind == "top_products":
            data = df.groupby("product")["revenue"].sum().sort_values()
            bars = ax.barh(data.index, data.values, color=c[0], height=0.6)
            ax.bar_label(bars, labels=[_fmt(v) for v in data.values], color=th["fg"], padding=4, fontsize=8)
            ax.margins(x=0.15)
            _money_axis(ax, "x")
            _grid(ax, th, "x")
            _title(ax, th, "Revenue by Product")

        elif kind == "monthly_revenue":
            data = df.groupby("month")["revenue"].sum()
            bars = ax.bar(data.index, data.values, color=c[0], width=0.6)
            ax.bar_label(bars, labels=[_fmt(v) for v in data.values], color=th["fg"], padding=4, fontsize=8)
            ax.margins(y=0.12)
            _money_axis(ax, "y")
            _grid(ax, th, "y")
            _title(ax, th, "Monthly Revenue")

        elif kind == "revenue_pie":
            _donut(ax, df.groupby("product")["revenue"].sum(), th, "Revenue Share by Product")

        elif kind == "category_pie":
            _donut(ax, df.groupby("category")["revenue"].sum(), th, "Revenue Share by Category")

        elif kind == "profit_by_product":
            data = df.groupby("product")["profit"].sum().sort_values()
            bars = ax.barh(data.index, data.values, color=c[3], height=0.6)
            ax.bar_label(bars, labels=[_fmt(v) for v in data.values], color=th["fg"], padding=4, fontsize=8)
            ax.margins(x=0.15)
            _money_axis(ax, "x")
            _grid(ax, th, "x")
            _title(ax, th, "Profit by Product")

        elif kind == "monthly_trend":
            revenue = df.groupby("month")["revenue"].sum()
            x = np.arange(len(revenue))
            ax.plot(x, revenue.values, marker="o", linewidth=2.4, color=c[0], label="Revenue")
            ax.fill_between(x, revenue.values, alpha=0.08, color=c[0])
            if "profit" in df.columns:
                profit = df.groupby("month")["profit"].sum()
                ax.plot(x, profit.values, marker="o", linewidth=2.4, color=c[3], label="Profit")
            ax.set_xticks(x)
            ax.set_xticklabels(revenue.index)
            _money_axis(ax, "y")
            _grid(ax, th, "y")
            _title(ax, th, "Monthly Trend")
            _legend(ax, th)

        elif kind == "revenue_vs_profit":
            grouped = df.groupby("month")[["revenue", "profit"]].sum()
            x = np.arange(len(grouped))
            width = 0.38
            ax.bar(x - width / 2, grouped["revenue"].values, width, color=c[0], label="Revenue")
            ax.bar(x + width / 2, grouped["profit"].values, width, color=c[3], label="Profit")
            ax.set_xticks(x)
            ax.set_xticklabels(grouped.index)
            _money_axis(ax, "y")
            _grid(ax, th, "y")
            _title(ax, th, "Revenue vs Profit by Month")
            _legend(ax, th)

        elif kind == "weekday_sales":
            order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            data = df.groupby(df["date"].dt.day_name())["revenue"].sum().reindex(order).fillna(0)
            colors = [c[2] if v == data.max() else c[1] for v in data.values]
            bars = ax.bar([d[:3] for d in order], data.values, color=colors, width=0.6)
            ax.bar_label(bars, labels=[_fmt(v) for v in data.values], color=th["fg"], padding=4, fontsize=8)
            ax.margins(y=0.12)
            _money_axis(ax, "y")
            _grid(ax, th, "y")
            _title(ax, th, "Revenue by Day of Week")

        elif kind == "forecast":
            daily = _daily_series(df, "revenue", product)
            if len(daily) < 14:
                raise ValueError("Need at least 14 days of data to forecast.")
            average = daily.tail(14).mean()
            recent = daily.tail(30)
            future = pd.date_range(daily.index.max() + pd.Timedelta(days=1), periods=7)
            ax.plot(recent.index, recent.values, color=c[0], linewidth=2, label="Actual")
            ax.plot(future, [average] * 7, color=c[2], linestyle="--", linewidth=2, label="Forecast (next 7 days)")
            _money_axis(ax, "y")
            _grid(ax, th, "y")
            _title(ax, th, f"Daily Revenue Forecast - {product or 'all products'}")
            _legend(ax, th)
            fig.autofmt_xdate()

        fig.tight_layout()
        out_dir = out_dir or CHARTS_DIR
        os.makedirs(out_dir, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", (product or "").lower()).strip("-")
        suffix = f"_{slug}" if (slug and kind == "forecast") else ""
        path = os.path.join(out_dir, f"{kind}{suffix}_{_chart_state['mode']}.png")
        fig.savefig(path, dpi=140, facecolor=fig.get_facecolor())
    finally:
        plt.close(fig)

    return {"chart_path": path}


@safe_tool
def make_chart(df, kind="top_products", product=None, out_dir=None):
    """Create a chart, save it as a PNG file in out_dir and return the file path."""
    with _CHART_LOCK:
        return _make_chart(df, kind=kind, product=product, out_dir=out_dir)


# ---------------------------------------------------------------
# 6. SELF TEST: run `python tools.py` in the terminal
# ---------------------------------------------------------------
if __name__ == "__main__":
    df = load_sales("sales.csv")
    print("Rows after cleaning:", len(df))
    print("\n1. Top 3 products:", top_products(df, n=3))
    print("\n2. Profit:", profit_summary(df))
    print("\n3. Forecast (Oud):", forecast_sales(df, days=7, product="oud"))
    print("\n4. Profit forecast:", forecast_sales(df, days=7, metric="profit"))
    for mode in ("light", "dark"):
        set_chart_theme(mode)
        for kind in CHART_KINDS:
            print(f"\nChart [{mode}] {kind}:", make_chart(df, kind=kind, product="Oud Perfume" if kind == "forecast" else None))
    print("\nError test (unknown product):", forecast_sales(df, product="laptop"))
    print("Error test (unknown month):", profit_summary(df, month="2020-01"))
    print("Error test (unknown chart):", make_chart(df, kind="radar"))