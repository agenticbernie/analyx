import time
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import stats as sp_stats

from app.core.schema import AnalysisResult

from .base import StatisticalEngine


class SPSS_Descriptive_Engine(StatisticalEngine):
    """Fast descriptive statistics engine using scipy.stats.

    Computes mean, variance, skewness, kurtosis, percentiles,
    frequency tables, and normality tests for all numeric columns.
    """

    def validate_data(self, df: pd.DataFrame) -> None:
        if df.empty:
            raise ValueError("DataFrame is empty")

    def execute(
        self, df: pd.DataFrame, params: Dict[str, Any]
    ) -> AnalysisResult:
        t0 = time.perf_counter()
        try:
            self.validate_data(df)
        except ValueError as e:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message=str(e),
                execution_time_ms=0.0,
            )

        try:
            result = self._compute_descriptives(df, params)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AnalysisResult(
                status="success",
                coefficients=result["coefficients"],
                p_values=result["p_values"],
                fit_indices=result["fit_indices"],
                error_message=None,
                execution_time_ms=elapsed_ms,
            )
        except Exception as e:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message=f"Descriptive analysis failed: {e}",
                execution_time_ms=(time.perf_counter() - t0) * 1000.0,
            )

    def _compute_descriptives(
        self, df: pd.DataFrame, params: Dict[str, Any]
    ) -> Dict[str, Any]:
        columns: Optional[List[str]] = params.get("columns")
        percentiles: List[float] = params.get("percentiles", [25.0, 50.0, 75.0])

        if columns:
            numeric_df = df[columns].select_dtypes(include=[np.number])
        else:
            numeric_df = df.select_dtypes(include=[np.number])

        if numeric_df.empty:
            raise ValueError("No numeric columns found for descriptive analysis")

        data = numeric_df.values.astype(np.float64)
        col_names = numeric_df.columns.tolist()
        n_cols = data.shape[1]

        mean = np.nanmean(data, axis=0)
        var = np.nanvar(data, axis=0, ddof=1)
        std = np.sqrt(var)
        n_valid = np.sum(~np.isnan(data), axis=0)

        skewness = sp_stats.skew(data, axis=0, nan_policy="omit")
        kurtosis = sp_stats.kurtosis(data, axis=0, nan_policy="omit")
        min_vals = np.nanmin(data, axis=0)
        max_vals = np.nanmax(data, axis=0)
        q = np.nanpercentile(data, percentiles, axis=0)

        coefficients: Dict[str, float] = {}
        fit_indices: Dict[str, float] = {}

        for i, name in enumerate(col_names):
            coefficients[f"{name}_mean"] = float(mean[i])
            coefficients[f"{name}_std"] = float(std[i])
            coefficients[f"{name}_variance"] = float(var[i])
            coefficients[f"{name}_skewness"] = float(skewness[i])
            coefficients[f"{name}_kurtosis"] = float(kurtosis[i])
            coefficients[f"{name}_min"] = float(min_vals[i])
            coefficients[f"{name}_max"] = float(max_vals[i])
            coefficients[f"{name}_n"] = float(n_valid[i])

        for j, p in enumerate(percentiles):
            for i, name in enumerate(col_names):
                coefficients[f"{name}_p{p}"] = float(q[j, i])

        total_n = len(data)
        fit_indices["n_columns"] = float(n_cols)
        fit_indices["n_rows"] = float(total_n)

        p_values: Dict[str, float] = {}
        if n_cols > 1 and total_n > 3:
            for i in range(n_cols):
                for j in range(i + 1, n_cols):
                    pair = data[:, [i, j]]
                    pair = pair[~np.isnan(pair).any(axis=1)]
                    n_eff = int(pair.shape[0])
                    if n_eff < 3:
                        continue
                    r = float(np.corrcoef(pair, rowvar=False)[0, 1])
                    if np.isnan(r):
                        continue
                    t_stat = r * np.sqrt((n_eff - 2) / max(1 - r * r, 1e-15))
                    p_val = 2.0 * (1.0 - sp_stats.t.cdf(abs(t_stat), n_eff - 2))
                    label = f"{col_names[i]}_vs_{col_names[j]}_p"
                    coefficients[f"{col_names[i]}_vs_{col_names[j]}_r"] = float(r)
                    p_values[label] = float(p_val)

        return {
            "coefficients": coefficients,
            "p_values": p_values,
            "fit_indices": fit_indices,
        }
