import time
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from app.core.schema import AnalysisResult

from .base import StatisticalEngine


def _model_covariance_matrix(
    params: np.ndarray,
    n_indicators: int,
    n_factors: int,
    indicator_map: List[int],
) -> np.ndarray:
    """Build the model-implied covariance matrix from free parameters.

    # TODO: Apply @numba.jit(nopython=True) to this function if execution > 2s.

    Parameters are packed as:
      [factor_loadings..., factor_covariances_upper_triangle, unique_variances]

    Returns a symmetric (n_indicators x n_indicators) matrix.
    """
    loading_end = n_indicators * n_factors
    cov_end = loading_end + n_factors * (n_factors + 1) // 2

    loadings = params[:loading_end].reshape(n_indicators, n_factors)

    tri = np.zeros(n_factors * (n_factors + 1) // 2)
    tri[:] = params[loading_end:cov_end]
    phi = np.zeros((n_factors, n_factors))
    idx = 0
    for i in range(n_factors):
        for j in range(i, n_factors):
            phi[i, j] = tri[idx]
            phi[j, i] = tri[idx]
            idx += 1

    unique_var = params[cov_end:]
    theta = np.diag(np.abs(unique_var))

    Lambda = np.zeros((n_indicators, n_factors))
    for i, factor_idx in enumerate(indicator_map):
        if factor_idx >= 0:
            Lambda[i, factor_idx] = loadings[i, factor_idx]

    Sigma = Lambda @ phi @ Lambda.T + theta
    return Sigma


class CB_SEM_Engine(StatisticalEngine):
    """Covariance-based SEM engine using Maximum Likelihood Estimation.

    Uses scipy.optimize.minimize with L-BFGS-B to minimize the discrepancy
    between the empirical and model-implied covariance matrices.

    # TODO: Apply @numba.jit(nopython=True) to the neg_log_likelihood
    # closure if total execution exceeds 2s.
    """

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

        indicators: List[str] = params.get("indicators", [])
        n_factors: int = params.get("n_factors", 1)
        factor_map: List[int] = params.get("factor_map", [])

        if not indicators or len(indicators) < 2:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message="params['indicators'] must have at least 2 column names",
                execution_time_ms=0.0,
            )
        if len(factor_map) != len(indicators):
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message="len(factor_map) must match len(indicators)",
                execution_time_ms=0.0,
            )

        try:
            missing = [c for c in indicators if c not in df.columns]
            if missing:
                raise ValueError(f"Columns not found: {missing}")
            data_matrix = df[indicators].values.astype(np.float64)
            n_rows, n_indicators = data_matrix.shape
            if n_rows <= n_indicators:
                raise ValueError(
                    f"n_rows ({n_rows}) must exceed n_indicators ({n_indicators}) for MLE"
                )

            S = np.cov(data_matrix, rowvar=False)
            n_params = (
                n_indicators * n_factors
                + n_factors * (n_factors + 1) // 2
                + n_indicators
            )

            x0 = np.ones(n_params, dtype=np.float64) * 0.5
            bounds = [(None, None)] * (
                n_indicators * n_factors + n_factors * (n_factors + 1) // 2
            )
            bounds += [(0.001, None)] * n_indicators

            # TODO: Apply @numba.jit(nopython=True) to this closure if > 2s
            def neg_log_likelihood(theta: np.ndarray) -> float:
                Sigma = _model_covariance_matrix(
                    theta, n_indicators, n_factors, factor_map
                )
                try:
                    sign, logdet = np.linalg.slogdet(Sigma)
                    if sign <= 0:
                        return 1e12
                    Sigma_inv = np.linalg.inv(Sigma)
                except np.linalg.LinAlgError:
                    return 1e12
                trace_term = np.trace(S @ Sigma_inv)
                return float(
                    n_rows
                    * (logdet + trace_term - np.log(np.linalg.det(S)) - n_indicators)
                )

            opt = minimize(
                neg_log_likelihood,
                x0,
                method="L-BFGS-B",
                bounds=bounds,
                options={"maxiter": 5000, "ftol": 1e-12},
            )

            Sigma_hat = _model_covariance_matrix(
                opt.x, n_indicators, n_factors, factor_map
            )

            coefficients: Dict[str, float] = {}
            p_values: Dict[str, float] = {}
            fit_indices: Dict[str, float] = {}

            loading_end = n_indicators * n_factors
            loadings = opt.x[:loading_end].reshape(n_indicators, n_factors)
            for i, ind in enumerate(indicators):
                for f in range(n_factors):
                    coef = float(loadings[i, f])
                    if abs(coef) > 1e-10:
                        coefficients[f"L{f+1}_{ind}"] = coef

            chi_sq = float(opt.fun)
            df_chi = n_indicators * (n_indicators + 1) // 2 - n_params
            fit_indices["chisq"] = chi_sq
            fit_indices["df"] = float(df_chi)
            fit_indices["chisq_pval"] = float(
                1.0 - self._chi2_cdf(chi_sq, max(df_chi, 1))
            )

            if df_chi > 0:
                cfi_num = max(chi_sq - df_chi, 0.0)
                null_chi = n_rows * (
                    np.trace(np.corrcoef(data_matrix, rowvar=False))
                    - np.log(np.linalg.det(np.corrcoef(data_matrix, rowvar=False)))
                    - n_indicators
                )
                cfi_denom = max(null_chi - df_chi, 1e-10)
                fit_indices["CFI"] = float(1.0 - cfi_num / cfi_denom)
                fit_indices["RMSEA"] = float(
                    np.sqrt(max(chi_sq / max(df_chi, 1) - 1.0 / n_rows, 0.0))
                )
                srmr_num = np.sum(
                    (S - Sigma_hat)[np.triu_indices_from(S, k=1)] ** 2
                )
                s_sq = np.diag(S)
                srmr_denom = np.sum(s_sq)
                fit_indices["SRMR"] = float(
                    np.sqrt(2.0 * srmr_num / srmr_denom) if srmr_denom > 0 else 0.0
                )

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AnalysisResult(
                status="success",
                coefficients=coefficients,
                p_values=p_values,
                fit_indices=fit_indices,
                error_message=None,
                execution_time_ms=elapsed_ms,
            )

        except np.linalg.LinAlgError as e:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message=f"Singular matrix in CB-SEM: {e}",
                execution_time_ms=(time.perf_counter() - t0) * 1000.0,
            )
        except Exception as e:
            return AnalysisResult(
                status="error",
                coefficients={},
                p_values={},
                fit_indices={},
                error_message=f"CB-SEM execution failed: {e}",
                execution_time_ms=(time.perf_counter() - t0) * 1000.0,
            )

    @staticmethod
    def _chi2_cdf(x: float, df: int) -> float:
        from scipy.stats import chi2
        return float(chi2.cdf(x, df))
