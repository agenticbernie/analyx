import os
import re
import time
from typing import Any, Dict, List

import pandas as pd

from app.core.engines import (
    CB_SEM_Engine,
    PLS_SEM_Engine,
    SPSS_Descriptive_Engine,
    StatisticalEngine,
)
from app.core.exporters import export_amos, export_spss, export_stata
from app.core.preprocessing.cleaner import (
    MissingValueStrategy,
    PreprocessingReport,
    clean_dataframe as _run_clean,
)
from app.core.schema import AnalysisRequest, AnalysisResult


class AnalyxCore:
    """Main entry point for the Analyx Core statistical engine.

    Accepts an AnalysisRequest, loads the data file, parses the model
    syntax, dispatches to the correct OOP engine, and returns a
    structured AnalysisResult — all math is executed natively in
    Python via numpy/scipy, never by an LLM.
    """

    _engines: Dict[str, StatisticalEngine] = {
        "pls_sem": PLS_SEM_Engine(),
        "cb_sem": CB_SEM_Engine(),
        "descriptive": SPSS_Descriptive_Engine(),
    }

    # ── public API ──────────────────────────────────────────────

    def run_analysis(self, request: AnalysisRequest) -> AnalysisResult:
        """Execute a statistical analysis from a validated request.

        Handles data loading, syntax parsing, engine dispatch, timing,
        and top-level error recovery.
        """
        t0 = time.perf_counter()

        engine = self._engines.get(request.method)
        if engine is None:
            return self._error(
                f"Unknown method '{request.method}'. "
                f"Supported: {list(self._engines.keys())}",
                t0,
            )

        try:
            df = self._load_data(request.data_file_path)
            params = self._build_params(request)
        except Exception as e:
            return self._error(str(e), t0)

        try:
            result = engine.execute(df, params)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AnalysisResult(
                status=result.status,
                coefficients=result.coefficients,
                p_values=result.p_values,
                fit_indices=result.fit_indices,
                error_message=result.error_message,
                execution_time_ms=elapsed_ms,
            )
        except Exception as e:
            return self._error(str(e), t0)

    def preprocess(
        self,
        data_file_path: str,
        missing_strategy: MissingValueStrategy = MissingValueStrategy.MEAN_IMPUTATION,
        vif_threshold: float = 5.0,
    ) -> PreprocessingReport:
        """Load a data file and run the cleaning pipeline.

        Returns a ``PreprocessingReport`` with per-variable diagnostics
        (missing rates, Likert flags, normality, VIF) and the cleaned
        DataFrame attached for downstream use.
        """
        df = self._load_data(data_file_path)
        report, cleaned_df = _run_clean(df, missing_strategy=missing_strategy, vif_threshold=vif_threshold)
        self._last_cleaned = cleaned_df
        return report

    def export_syntax(
        self,
        model_syntax: str,
        target: str = "spss",
        data_file_path: str = "data.csv",
        analysis_type: str = "regression",
    ) -> str:
        """Generate reproducible syntax for a given statistical package.

        Args:
            model_syntax: Lavaan-style model specification.
            target: ``spss``, ``stata``, or ``amos``.
            data_file_path: Path used in the generated syntax.
            analysis_type: ``regression``, ``factor``, or ``reliability``.

        Returns:
            A complete syntax string for the target package.
        """
        if target == "spss":
            return export_spss(model_syntax, data_file_path, analysis_type)
        if target == "stata":
            return export_stata(model_syntax, data_file_path, analysis_type)
        if target == "amos":
            return export_amos(model_syntax, analysis_type)
        raise ValueError(f"Unknown target '{target}'. Supported: spss, stata, amos")

    def validate_syntax(self, syntax: str) -> bool:
        """Basic validator for lavaan/R-style model syntax.

        Accepts regression (``~``), latent-variable (``=~``), and
        covariance (``~~``) specifications.
        """
        if not syntax or not syntax.strip():
            return False

        var_pat = r"[a-zA-Z_]\w*"
        single_reg = re.compile(
            rf"^\s*({var_pat})\s*~+\s*({var_pat}(?:\s*\+\s*{var_pat})*)\s*$"
        )
        single_latent = re.compile(
            rf"^\s*({var_pat})\s*=~\s*({var_pat}(?:\s*\+\s*{var_pat})*)\s*$"
        )
        single_cov = re.compile(
            rf"^\s*({var_pat})\s*~~\s*({var_pat})\s*$"
        )

        for line in syntax.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if single_reg.match(line):
                continue
            if single_latent.match(line):
                continue
            if single_cov.match(line):
                continue
            return False
        return True

    # ── internal helpers ───────────────────────────────────────

    def _load_data(self, path: str) -> pd.DataFrame:
        """Read a CSV, Excel, or Parquet file into a DataFrame.

        Returns an AnalysisResult (via _error) on failure instead of
        raising, so the caller can propagate it uniformly.
        """
        if not os.path.exists(path):
            raise FileNotFoundError(f"Data file not found: {path}")

        ext = os.path.splitext(path)[1].lower()
        loaders = {
            ".csv": pd.read_csv,
            ".xls": pd.read_excel,
            ".xlsx": pd.read_excel,
            ".parquet": pd.read_parquet,
            ".pq": pd.read_parquet,
        }

        loader = loaders.get(ext)
        if loader is None:
            raise ValueError(
                f"Unsupported file extension '{ext}'. "
                f"Supported: {list(loaders.keys())}"
            )

        return loader(path)

    def _build_params(self, request: AnalysisRequest) -> Dict[str, Any]:
        """Translate an AnalysisRequest into the engine-specific params dict.

        For SEM methods the model_syntax is parsed to extract construct
        mappings and the path structure.
        """
        if request.method in ("pls_sem",):
            return self._parse_lavaan(request.model_syntax, request.options)
        if request.method in ("cb_sem",):
            return self._parse_lavaan_cb(request.model_syntax, request.options)
        return request.options

    def _parse_lavaan(
        self, syntax: str, options: Dict[str, object]
    ) -> Dict[str, Any]:
        """Parse lavaan regression syntax into PLS-SEM params.

        Each line ``DV ~ IV1 + IV2`` becomes a path-structure entry.
        All variables on the left-hand side are treated as DEPENDENT
        in the path model; every unique variable becomes a single-item
        construct.
        """
        constructs: Dict[str, List[str]] = {}
        structure: Dict[str, List[str]] = {}
        all_vars: set[str] = set()

        for line in syntax.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^\s*([a-zA-Z_]\w*)\s*~+\s*(.+)$", line)
            if not m:
                continue
            dep = m.group(1)
            preds = [v.strip() for v in re.split(r"\s*\+\s*", m.group(2))]
            structure.setdefault(dep, [])
            for p in preds:
                if p not in structure[dep]:
                    structure[dep].append(p)
            all_vars.add(dep)
            all_vars.update(preds)

        for v in all_vars:
            constructs[v] = [v]

        return {
            "constructs": constructs,
            "structure": structure,
            **(options if isinstance(options, dict) else {}),
        }

    def _parse_lavaan_cb(
        self, syntax: str, options: Dict[str, object]
    ) -> Dict[str, Any]:
        """Parse lavaan syntax into CB-SEM params.

        Lines like ``F1 =~ x1 + x2 + x3`` define factor-indicator
        mappings. All measured variables become the indicator list.
        """
        indicators: List[str] = []
        factor_map: List[int] = []
        factor_idx = 0

        for line in syntax.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(
                r"^\s*([a-zA-Z_]\w*)\s*=\s*~\s*(.+)$", line
            )
            if not m:
                continue
            inds = [v.strip() for v in re.split(r"\s*\+\s*", m.group(2))]
            for ind in inds:
                if ind not in indicators:
                    indicators.append(ind)
                    factor_map.append(factor_idx)
            factor_idx += 1

        if not indicators:
            raise ValueError(
                "CB-SEM syntax requires at least one ``=~`` latent variable definition"
            )

        n_factors = factor_idx
        return {
            "n_factors": n_factors,
            "indicators": indicators,
            "factor_map": factor_map,
            **(options if isinstance(options, dict) else {}),
        }

    @staticmethod
    def _error(msg: str, t0: float) -> AnalysisResult:
        return AnalysisResult(
            status="error",
            coefficients={},
            p_values={},
            fit_indices={},
            error_message=msg,
            execution_time_ms=(time.perf_counter() - t0) * 1000.0,
        )


core = AnalyxCore()
