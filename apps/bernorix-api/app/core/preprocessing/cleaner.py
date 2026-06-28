from __future__ import annotations

import enum
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from scipy.stats import shapiro
from scipy.stats import spearmanr


class MissingValueStrategy(str, enum.Enum):
    MEAN_IMPUTATION = "mean_imputation"
    LISTWISE_DELETION = "listwise_deletion"


class VariableReport(BaseModel):
    column: str = Field(..., description="Column name")
    dtype: str = Field(..., description="Detected pandas dtype")
    total_rows: int = Field(..., description="Number of rows in the column")
    missing_count: int = Field(..., description="Number of missing (NaN) values")
    missing_pct: float = Field(..., description="Percentage of missing values (0–100)")
    is_likert: bool = Field(..., description="Whether the column appears to be Likert-scale")
    likert_min: Optional[int] = Field(default=None, description="Likert minimum value if detected")
    likert_max: Optional[int] = Field(default=None, description="Likert maximum value if detected")
    unique_values: int = Field(..., description="Number of unique non-null values")
    mean: Optional[float] = Field(default=None, description="Column mean (numeric only)")
    std: Optional[float] = Field(default=None, description="Column std (numeric only)")
    normality_stat: Optional[float] = Field(default=None, description="Shapiro-Wilk W statistic")
    normality_p: Optional[float] = Field(default=None, description="Shapiro-Wilk p-value")
    normality_verdict: Optional[str] = Field(default=None, description="'normal' if p >= 0.05, else 'non-normal'")
    vif: Optional[float] = Field(default=None, description="Variance Inflation Factor (NaN for reference/constant cols)")


class PreprocessingReport(BaseModel):
    model_config = ConfigDict(extra="allow")

    original_shape: Tuple[int, int] = Field(..., description="(rows, cols) before cleaning")
    cleaned_shape: Tuple[int, int] = Field(..., description="(rows, cols) after cleaning")
    missing_strategy: MissingValueStrategy = Field(..., description="Strategy applied for missing values")
    total_missing_cells: int = Field(..., description="Total missing cells in original data")
    rows_removed: int = Field(..., description="Rows removed (listwise deletion only)")
    likert_columns: List[str] = Field(default_factory=list, description="Columns flagged as Likert")
    non_normal_columns: List[str] = Field(default_factory=list, description="Columns failing normality at α=0.05")
    high_vif_columns: List[str] = Field(default_factory=list, description="Columns with VIF >= 5 (multicollinearity)")
    variables: List[VariableReport] = Field(default_factory=list, description="Per-variable statistics")


# ── helpers ─────────────────────────────────────────────────────


def _detect_likert(series: pd.Series) -> Tuple[bool, Optional[int], Optional[int]]:
    """Detect whether a numeric series looks like a Likert scale.

    Criteria: values are integers in a small contiguous range (length 3–11),
    with no more than 10 unique integer values, and at least 50% of values
    are within {1..7}.
    """
    clean = series.dropna()
    if clean.empty or not np.issubdtype(clean.dtype, np.number):
        return False, None, None

    vals = clean.values
    int_vals = vals[~np.isnan(vals)]
    if len(int_vals) == 0:
        return False, None, None

    lo, hi = int(math.floor(int_vals.min())), int(math.ceil(int_vals.max()))
    spread = hi - lo
    if spread < 2 or spread > 10:
        return False, None, None

    unique = np.unique(int_vals)
    if len(unique) > spread + 2:
        return False, None, None

    fraction_in_range = np.mean((int_vals >= lo) & (int_vals <= hi))
    if fraction_in_range < 0.5:
        return False, None, None

    if lo < 0:
        return False, None, None

    return True, lo, hi


def _compute_vif(df: pd.DataFrame) -> pd.Series:
    """Compute Variance Inflation Factor for each numeric column.

    Uses the inverse of the correlation matrix.  Columns with zero
    variance or fewer than 3 rows yield NaN.
    """
    numeric = df.select_dtypes(include=[np.number]).dropna(how="any", axis=0)
    if numeric.shape[1] < 2 or numeric.shape[0] < 3:
        return pd.Series(index=df.columns, dtype=float)

    corr = numeric.corr().values
    try:
        inv_corr = np.linalg.inv(corr)
    except np.linalg.LinAlgError:
        return pd.Series(index=numeric.columns, dtype=float).reindex(df.columns).fillna(float("nan"))

    vif = pd.Series(np.diag(inv_corr), index=numeric.columns)
    return vif.reindex(df.columns).fillna(float("nan"))


# ── public API ──────────────────────────────────────────────────


def clean_dataframe(
    df: pd.DataFrame,
    missing_strategy: MissingValueStrategy = MissingValueStrategy.MEAN_IMPUTATION,
    vif_threshold: float = 5.0,
    normality_alpha: float = 0.05,
) -> PreprocessingReport:
    """Inspect and clean a DataFrame for statistical analysis.

    Returns a ``PreprocessingReport`` with per-variable diagnostics
    and the cleaned DataFrame attached as ``.cleaned_df`` (not
    serialised).
    """
    original_shape = df.shape
    total_missing = int(df.isna().sum().sum())

    variables: List[VariableReport] = []
    likert_cols: List[str] = []
    non_normal_cols: List[str] = []
    numeric_cols: List[str] = []

    for col in df.columns:
        series = df[col]
        missing_count = int(series.isna().sum())
        missing_pct = round(missing_count / max(len(series), 1) * 100.0, 2)
        unique_vals = int(series.nunique())

        is_likert, likert_min, likert_max = _detect_likert(series)
        if is_likert:
            likert_cols.append(col)

        mean_val: Optional[float] = None
        std_val: Optional[float] = None
        norm_stat: Optional[float] = None
        norm_p: Optional[float] = None
        norm_verdict: Optional[str] = None
        vif_val: Optional[float] = None

        if np.issubdtype(series.dtype, np.number):
            numeric_cols.append(col)
            clean_vals = series.dropna().values
            if len(clean_vals) > 0:
                mean_val = float(np.mean(clean_vals))
                std_val = float(np.std(clean_vals, ddof=1))
                if len(clean_vals) >= 3 and len(clean_vals) <= 5000:
                    stat, pv = shapiro(clean_vals)
                    norm_stat = float(stat)
                    norm_p = float(pv)
                    norm_verdict = "normal" if pv >= normality_alpha else "non-normal"
                    if norm_verdict == "non-normal":
                        non_normal_cols.append(col)

        variables.append(VariableReport(
            column=col,
            dtype=str(series.dtype),
            total_rows=len(series),
            missing_count=missing_count,
            missing_pct=missing_pct,
            is_likert=is_likert,
            likert_min=likert_min,
            likert_max=likert_max,
            unique_values=unique_vals,
            mean=mean_val,
            std=std_val,
            normality_stat=norm_stat,
            normality_p=norm_p,
            normality_verdict=norm_verdict,
            vif=vif_val,
        ))

    cleaned = df.copy()
    rows_removed = 0

    if missing_strategy == MissingValueStrategy.LISTWISE_DELETION:
        before = len(cleaned)
        cleaned = cleaned.dropna(how="any").reset_index(drop=True)
        rows_removed = before - len(cleaned)
    elif missing_strategy == MissingValueStrategy.MEAN_IMPUTATION:
        for col in numeric_cols:
            if cleaned[col].isna().any():
                col_mean = cleaned[col].mean()
                if pd.isna(col_mean):
                    cleaned[col] = cleaned[col].fillna(0)
                else:
                    cleaned[col] = cleaned[col].fillna(col_mean)
        for col in cleaned.columns:
            if col not in numeric_cols:
                cleaned[col] = cleaned[col].fillna(cleaned[col].mode().iloc[0] if not cleaned[col].mode().empty else "")

    # VIF computed on the cleaned numeric subset
    vif_series = _compute_vif(cleaned)
    high_vif_cols: List[str] = []
    for col in numeric_cols:
        v = vif_series.get(col)
        if v is not None and not (isinstance(v, float) and math.isnan(v)):
            vif_val = float(v)
            for vr in variables:
                if vr.column == col:
                    vr.vif = vif_val
                    break
            if vif_val >= vif_threshold:
                high_vif_cols.append(col)

    report = PreprocessingReport(
        original_shape=original_shape,
        cleaned_shape=cleaned.shape,
        missing_strategy=missing_strategy,
        total_missing_cells=total_missing,
        rows_removed=rows_removed,
        likert_columns=likert_cols,
        non_normal_columns=non_normal_cols,
        high_vif_columns=high_vif_cols,
        variables=variables,
    )
    return report, cleaned
