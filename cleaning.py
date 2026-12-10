"""
cleaning.py - Data quality checks and cleaning actions for any CSV.

The functions here do not use the LLM. They are used by the Data Cleaning view.
"""
from __future__ import annotations

import re
import warnings

import numpy as np
import pandas as pd

import tools as T


DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%m/%d/%Y",
                "%Y/%m/%d", "%d-%m-%Y", "%d.%m.%Y")

# Which missing-value actions make sense for each kind of column
NUMERIC_FILL_KEYS = ["leave", "drop_rows", "zero", "mean", "median", "mode", "custom"]
DATETIME_FILL_KEYS = ["leave", "drop_rows", "mode", "custom"]
TEXT_FILL_KEYS = ["leave", "drop_rows", "mode", "unknown", "custom"]
BOOLEAN_FILL_KEYS = ["leave", "drop_rows", "mode", "custom"]


def _parse_dates(values: pd.Series) -> pd.Series:
    """Parse dates with common formats first, then fall back to inference (no noisy warnings)."""
    values = values.astype(str).str.strip()
    for fmt in DATE_FORMATS:
        parsed = pd.to_datetime(values, format=fmt, errors="coerce")
        if parsed.notna().mean() >= 0.9:
            return parsed
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(values, errors="coerce")


def allowed_fill_keys(series: pd.Series) -> list[str]:
    """Missing-value actions that are safe for this column."""
    kind = _series_kind(series)
    if kind == "empty":
        return NUMERIC_FILL_KEYS + ["unknown"]
    if kind == "boolean":
        return BOOLEAN_FILL_KEYS
    if kind in ("numeric", "numeric_text"):
        return NUMERIC_FILL_KEYS
    if kind in ("datetime", "date_text"):
        return DATETIME_FILL_KEYS
    return TEXT_FILL_KEYS


def _is_blank(series: pd.Series) -> pd.Series:
    """Missing values plus empty/blank strings."""
    missing = series.isna()
    if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
        as_text = series.astype(str).str.strip()
        missing = missing | as_text.isin(["", "nan", "None", "NaT", "<NA>"])
    return missing


def _series_kind(series: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    # try to detect dates/numbers in object columns
    sample = series.dropna().astype(str).str.strip()
    sample = sample[sample != ""]
    if len(sample) == 0:
        return "empty"
    num = pd.to_numeric(sample, errors="coerce")
    if num.notna().mean() >= 0.9:
        return "numeric_text"
    if _parse_dates(sample).notna().mean() >= 0.9:
        return "date_text"
    return "text"


def profile_data(df: pd.DataFrame, mode: str = "general") -> dict:
    """Return a data-quality report for the dataframe."""
    total_cells = int(df.size)
    missing_mask = df.apply(_is_blank)
    missing_cells = int(missing_mask.sum().sum())
    duplicate_rows = int(df.duplicated().sum())
    columns = []

    for col in df.columns:
        series = df[col]
        missing = int(_is_blank(series).sum())
        non_missing = series[~_is_blank(series)]
        unique = int(non_missing.nunique(dropna=True))
        kind = _series_kind(series)
        sample_values = [str(v) for v in non_missing.head(3).tolist()]

        issue = ""
        suggested = "Leave as is"
        numeric_parse = None
        date_parse = None

        if kind == "numeric_text":
            parsed = pd.to_numeric(non_missing.astype(str).str.strip(), errors="coerce")
            bad = int(parsed.isna().sum())
            numeric_parse = {"invalid": bad, "valid": int(parsed.notna().sum())}
            if bad > 0:
                issue = f"{bad} value(s) do not look numeric"
                suggested = "Convert to number"
        elif kind == "date_text":
            parsed = _parse_dates(non_missing)
            bad = int(parsed.isna().sum())
            date_parse = {"invalid": bad, "valid": int(parsed.notna().sum())}
            if bad > 0:
                issue = f"{bad} value(s) do not look like dates"
                suggested = "Convert to date"
        elif pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            stripped = non_missing.astype(str)
            extra_spaces = int((stripped != stripped.str.strip()).sum())
            if extra_spaces > 0:
                issue = f"{extra_spaces} value(s) have extra spaces"
                suggested = "Trim spaces"

        if missing > 0:
            missing_issue = f"{missing} missing value(s)"
            issue = f"{issue}; {missing_issue}" if issue else missing_issue
            if suggested == "Leave as is":
                if pd.api.types.is_numeric_dtype(series) or kind == "numeric_text":
                    suggested = "Fill missing (median)"
                else:
                    suggested = "Fill missing (mode/Unknown)"

        columns.append({
            "column": col,
            "dtype": str(series.dtype),
            "kind": kind,
            "missing": missing,
            "missing_pct": (missing / len(df) * 100) if len(df) else 0.0,
            "unique": unique,
            "sample": ", ".join(sample_values[:3]),
            "issue": issue or "No obvious issue",
            "suggested": suggested,
            "numeric_parse_invalid": (numeric_parse or {}).get("invalid", 0),
            "date_parse_invalid": (date_parse or {}).get("invalid", 0),
        })

    # Sales-mode required column check
    required_missing = []
    if mode == "sales":
        for col in T.REQUIRED:
            if col not in df.columns:
                required_missing.append(col)

    score = 100.0
    if total_cells:
        score -= (missing_cells / total_cells) * 45
    if len(df):
        score -= (duplicate_rows / len(df)) * 20
    issue_cols = sum(1 for c in columns if c["issue"] != "No obvious issue")
    if columns:
        score -= (issue_cols / len(columns)) * 20
    score = max(0.0, min(100.0, round(score, 1)))

    return {
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "duplicate_rows": duplicate_rows,
        "missing_cells": missing_cells,
        "missing_pct": (missing_cells / total_cells * 100) if total_cells else 0.0,
        "quality_score": score,
        "issue_columns": issue_cols,
        "required_missing": required_missing,
        "column_report": columns,
    }


def _fill_value(series: pd.Series, strategy: str, custom_value: str = ""):
    if strategy == "leave":
        return None
    if strategy == "drop_rows":
        return "__DROP_ROWS__"
    if strategy == "custom":
        return custom_value
    if strategy == "zero":
        return 0
    non_missing = series[~_is_blank(series)]
    if strategy == "mean":
        values = pd.to_numeric(non_missing, errors="coerce")
        return float(values.mean()) if values.notna().any() else custom_value
    if strategy == "median":
        values = pd.to_numeric(non_missing, errors="coerce")
        return float(values.median()) if values.notna().any() else custom_value
    if strategy == "mode":
        if non_missing.empty:
            return custom_value
        mode = non_missing.mode(dropna=True)
        return mode.iloc[0] if not mode.empty else custom_value
    if strategy == "unknown":
        return "Unknown"
    return None


def apply_cleaning(df: pd.DataFrame, config: dict, mode: str = "general") -> tuple[pd.DataFrame, list[str]]:
    """Apply selected cleaning actions and return (cleaned_df, changes)."""
    cleaned = df.copy()
    changes = []

    # 1) Trim text
    if config.get("trim_text"):
        trimmed_cols = []
        for col in cleaned.columns:
            if pd.api.types.is_object_dtype(cleaned[col]) or pd.api.types.is_string_dtype(cleaned[col]):
                before = cleaned[col].astype(str)
                cleaned[col] = cleaned[col].astype(str).str.strip()
                # keep real missing values as missing
                cleaned.loc[df[col].isna(), col] = np.nan
                after = cleaned[col].astype(str)
                if (before != after).any():
                    trimmed_cols.append(col)
        if trimmed_cols:
            changes.append(f"Trimmed text spaces in {len(trimmed_cols)} column(s).")

    if config.get("empty_to_missing"):
        affected = 0
        for col in cleaned.columns:
            if pd.api.types.is_object_dtype(cleaned[col]) or pd.api.types.is_string_dtype(cleaned[col]):
                mask = cleaned[col].astype(str).str.strip().isin(["", "nan", "None", "NaT", "<NA>"])
                mask = mask & cleaned[col].notna()
                affected += int(mask.sum())
                cleaned.loc[mask, col] = np.nan
        if affected:
            changes.append(f"Converted {affected} blank text value(s) to missing.")

    # 2) Drop selected columns
    drop_columns = [c for c in config.get("drop_columns", []) if c in cleaned.columns]
    if drop_columns:
        if mode == "sales":
            protected = [c for c in drop_columns if c in T.REQUIRED]
            if protected:
                raise ValueError(
                    "Cannot drop required sales columns: " + ", ".join(protected) + "."
                )
        cleaned = cleaned.drop(columns=drop_columns)
        changes.append(f"Dropped {len(drop_columns)} column(s): {', '.join(drop_columns)}.")

    # 3) Type conversions
    for col, target_type in (config.get("type_conversions") or {}).items():
        if col not in cleaned.columns or not target_type or target_type == "keep":
            continue
        if target_type == "text":
            cleaned[col] = cleaned[col].where(cleaned[col].isna(), cleaned[col].astype(str))
            changes.append(f"Converted '{col}' to text.")
        elif target_type == "number":
            original_missing = _is_blank(cleaned[col]).sum()
            converted = pd.to_numeric(cleaned[col], errors="coerce")
            cleaned[col] = converted
            new_missing = _is_blank(cleaned[col]).sum()
            changes.append(
                f"Converted '{col}' to number ({max(0, int(new_missing - original_missing))} new missing value(s) from invalid entries)."
            )
        elif target_type == "datetime":
            original_missing = _is_blank(cleaned[col]).sum()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                converted = pd.to_datetime(cleaned[col], errors="coerce")
            cleaned[col] = converted
            new_missing = _is_blank(cleaned[col]).sum()
            changes.append(
                f"Converted '{col}' to date/time ({max(0, int(new_missing - original_missing))} new missing value(s) from invalid entries)."
            )

    # 4) Missing values
    missing_actions = config.get("missing_actions") or {}
    drop_rows_mask = pd.Series(False, index=cleaned.index)
    filled_cols = []
    for col in list(cleaned.columns):
        action = (missing_actions.get(col) or "leave").strip()
        if action == "leave":
            continue
        allowed = allowed_fill_keys(cleaned[col])
        if action not in allowed:
            raise ValueError(
                f"'{action}' is not a valid missing-value action for column '{col}'. "
                f"Allowed actions: {', '.join(allowed)}."
            )
        if action == "drop_rows":
            drop_rows_mask = drop_rows_mask | _is_blank(cleaned[col])
            continue
        fill = _fill_value(cleaned[col], action, custom_value=str(config.get("custom_fill_values", {}).get(col, "")))
        if fill is None:
            continue
        mask = _is_blank(cleaned[col])
        if mask.any():
            cleaned.loc[mask, col] = fill
            filled_cols.append(col)
    if drop_rows_mask.any():
        before = len(cleaned)
        cleaned = cleaned.loc[~drop_rows_mask].copy()
        changes.append(f"Dropped {before - len(cleaned)} row(s) with missing values in selected columns.")
    if filled_cols:
        changes.append(f"Filled missing values in {len(filled_cols)} column(s).")

    # 5) Remove duplicates
    if config.get("remove_duplicates"):
        before = len(cleaned)
        subset = config.get("dedupe_subset") or None
        if subset:
            subset = [c for c in subset if c in cleaned.columns] or None
        cleaned = cleaned.drop_duplicates(subset=subset).reset_index(drop=True)
        removed = before - len(cleaned)
        changes.append(f"Removed {removed} duplicate row(s).")

    # 6) Outlier handling (numeric IQR)
    outlier_cols = [c for c in config.get("outlier_columns", []) if c in cleaned.columns]
    if outlier_cols and config.get("outlier_action") in {"cap", "remove"}:
        outlier_action = config["outlier_action"]
        total_affected = 0
        removed_rows = 0
        for col in outlier_cols:
            series = pd.to_numeric(cleaned[col], errors="coerce")
            if series.notna().sum() < 4:
                continue
            q1 = series.quantile(0.25)
            q3 = series.quantile(0.75)
            iqr = q3 - q1
            if pd.isna(iqr) or iqr == 0:
                continue
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            mask = (series < lower) | (series > upper)
            count = int(mask.fillna(False).sum())
            if count == 0:
                continue
            total_affected += count
            if outlier_action == "cap":
                cleaned.loc[series < lower, col] = lower
                cleaned.loc[series > upper, col] = upper
            else:
                cleaned = cleaned.loc[~mask.fillna(False)].copy()
                series = pd.to_numeric(cleaned[col], errors="coerce")
        if outlier_action == "cap" and total_affected:
            changes.append(f"Capped outliers in {len(outlier_cols)} selected column(s) ({total_affected} value(s)).")
        if outlier_action == "remove" and len(df) - len(cleaned) > 0:
            changes.append(f"Removed {len(df) - len(cleaned)} row(s) containing outliers in selected columns.")

    # 7) Rename columns (last, so earlier steps use the original names)
    rename_map = {}
    for old, new in (config.get("rename_columns") or {}).items():
        if old not in cleaned.columns:
            continue
        new_name = str(new).strip()
        if not new_name or new_name == old:
            continue
        if mode == "sales" and old in T.REQUIRED:
            raise ValueError(f"Cannot rename required sales column '{old}'.")
        rename_map[old] = new_name
    if rename_map:
        taken = set(cleaned.columns) - set(rename_map)
        for old, new in rename_map.items():
            if new in taken:
                raise ValueError(f"Cannot rename '{old}' to '{new}': that column already exists.")
            taken.add(new)
        cleaned = cleaned.rename(columns=rename_map)
        changes.append(f"Renamed {len(rename_map)} column(s).")

    cleaned = cleaned.dropna(how="all").reset_index(drop=True)

    # 8) Sales-mode validation/rebuild safety
    if mode == "sales":
        missing_required = [c for c in T.REQUIRED if c not in cleaned.columns]
        if missing_required:
            raise ValueError(
                "Cleaning would remove required sales columns: " + ", ".join(missing_required)
            )
        # Re-apply sales normalization to keep derived columns/types consistent.
        cleaned = T.clean_data(cleaned)

    if not changes:
        changes.append("No cleaning changes were applied.")

    return cleaned, changes
