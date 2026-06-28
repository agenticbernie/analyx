import time
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from app.core.schema import AnalysisResult

from .base import StatisticalEngine


class PLS_SEM_Engine(StatisticalEngine):
    """PLS-SEM engine using fully vectorized numpy operations.

    Outer estimation computes latent variable scores via matrix multiply.
    Inner estimation uses sign-correlation weighting.
    All inner loops over constructs are bounded by the number of latent
    variables (typically < 20), while every row-level operation uses
    numpy vectorization for 10k+ row performance.

    # TODO: Apply @numba.jit(nopython=True) to the weight update and
    # path coefficient OLS steps if total execution exceeds 2s.
    """

    MAX_ITERATIONS = 300
    CONVERGENCE_TOLERANCE = 1e-7

    def validate_data(self, df: pd.DataFrame) -> None:
        if df.empty:
            raise ValueError("DataFrame is empty")
        if df.select_dtypes(include=[np.number]).shape[1] < 2:
            raise ValueError("DataFrame must have at least 2 numeric columns")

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

        construct_map: Dict[str, List[str]] = params.get("constructs", {})
        if not construct_map:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message="params['constructs'] mapping is required",
                execution_time_ms=0.0,
            )

        path_structure: Dict[str, List[str]] = params.get("structure", {})

        try:
            result = self._fit_pls(df, construct_map, path_structure)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AnalysisResult(
                status="success",
                coefficients=result["coefficients"],
                p_values=result["p_values"],
                fit_indices=result["fit_indices"],
                error_message=None,
                execution_time_ms=elapsed_ms,
            )
        except np.linalg.LinAlgError as e:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message=f"Singular matrix in PLS computation: {e}",
                execution_time_ms=(time.perf_counter() - t0) * 1000.0,
            )
        except Exception as e:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message=f"PLS-SEM execution failed: {e}",
                execution_time_ms=(time.perf_counter() - t0) * 1000.0,
            )

    def _fit_pls(
        self,
        df: pd.DataFrame,
        construct_map: Dict[str, List[str]],
        path_structure: Dict[str, List[str]],
    ) -> Dict[str, Any]:
        constructs = list(construct_map.keys())
        n_constructs = len(constructs)

        construct_indices: Dict[str, np.ndarray] = {}
        for name, indicators in construct_map.items():
            missing = [c for c in indicators if c not in df.columns]
            if missing:
                raise ValueError(
                    f"Columns {missing} for construct '{name}' not found in data"
                )
            col_idx = [df.columns.get_loc(c) for c in indicators]
            construct_indices[name] = np.array(col_idx, dtype=np.intp)

        all_indicators = [
            col for name in constructs for col in construct_map[name]
        ]
        n_indicators = len(all_indicators)

        X = df[all_indicators].values.astype(np.float64)
        n_rows = X.shape[0]
        if n_rows < 2:
            raise ValueError("Need at least 2 rows of data")

        X_mean = np.mean(X, axis=0)
        X_std = np.std(X, axis=0, ddof=0)
        X_std[X_std == 0.0] = 1.0
        X_scaled = (X - X_mean) / X_std

        W = np.zeros((n_indicators, n_constructs), dtype=np.float64)
        for j, name in enumerate(constructs):
            idx = construct_indices[name]
            k = len(idx)
            W[idx, j] = 1.0 / np.sqrt(k)

        for _ in range(self.MAX_ITERATIONS):
            # TODO: Apply @numba.jit to the iteration body if execution > 2s
            LV = X_scaled @ W

            corr_LV = np.corrcoef(LV, rowvar=False)
            E = np.sign(corr_LV)
            np.fill_diagonal(E, 0.0)

            Z = LV @ E

            W_new = np.zeros_like(W)
            for j, name in enumerate(constructs):
                idx = construct_indices[name]
                zj = Z[:, [j]]
                cov = (X_scaled[:, idx].T @ zj) / (n_rows - 1)
                w_new = cov.flatten()
                norm = np.linalg.norm(w_new)
                if norm > 1e-15:
                    w_new = w_new / norm
                W_new[idx, j] = w_new

            delta = np.max(np.abs(W_new - W))
            W = W_new
            if delta < self.CONVERGENCE_TOLERANCE:
                break

        LV_final = X_scaled @ W

        coefficients: Dict[str, float] = {}
        p_values: Dict[str, float] = {}
        fit_indices: Dict[str, float] = {}

        for dep_name, pred_names in path_structure.items():
            if dep_name not in constructs:
                continue
            valid_preds = [p for p in pred_names if p in constructs]
            if not valid_preds:
                continue

            y = LV_final[:, constructs.index(dep_name)]
            X_pred = LV_final[:, [constructs.index(p) for p in valid_preds]]
            n_pred = X_pred.shape[1]

            X_aug = np.column_stack([np.ones(n_rows), X_pred])
            beta = np.linalg.lstsq(X_aug, y, rcond=None)[0]

            y_pred = X_aug @ beta
            residuals = y - y_pred
            ss_res = np.sum(residuals ** 2)
            ss_tot = np.sum((y - np.mean(y)) ** 2)
            r_squared = 1.0 - ss_res / ss_tot if ss_tot > 1e-15 else 0.0

            for i, p_name in enumerate(valid_preds):
                label = f"{p_name}->{dep_name}"
                coefficients[label] = float(beta[i + 1])

                inv_xtx = np.linalg.inv(X_aug.T @ X_aug)
                se = np.sqrt(
                    ss_res / (n_rows - n_pred - 1) * inv_xtx[i + 1, i + 1]
                ) if n_rows > n_pred + 1 else 0.0
                t_stat = beta[i + 1] / se if se > 1e-15 else 0.0
                p_val = 2.0 * self._t_cdf(abs(t_stat), n_rows - n_pred - 1)
                p_val = max(0.0, min(1.0, float(p_val)))
                p_values[label] = p_val

            fit_indices[f"R2_{dep_name}"] = float(r_squared)

        for name in constructs:
            idx = construct_indices[name]
            k = len(idx)
            if k < 2:
                continue
            indicators_block = X_scaled[:, idx]
            var_i = np.var(indicators_block, axis=0, ddof=1)
            total_var = np.var(np.sum(indicators_block, axis=1), ddof=1)
            sum_var_i = np.sum(var_i)
            alpha = (
                (k / (k - 1.0)) * (1.0 - sum_var_i / total_var)
                if total_var > 1e-15
                else 0.0
            )
            fit_indices[f"Alpha_{name}"] = float(alpha)

        return {
            "coefficients": coefficients,
            "p_values": p_values,
            "fit_indices": fit_indices,
        }

    @staticmethod
    def _t_cdf(t: float, df: int) -> float:
        from scipy.special import betainc
        x = df / (df + t * t)
        return 0.5 * betainc(df / 2.0, 0.5, x)
