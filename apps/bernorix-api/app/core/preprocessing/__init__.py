from app.core.preprocessing.cleaner import (
    MissingValueStrategy,
    PreprocessingReport,
    VariableReport,
    clean_dataframe as _raw_clean,
)


def clean_dataframe(
    df: "pd.DataFrame",
    missing_strategy: MissingValueStrategy = MissingValueStrategy.MEAN_IMPUTATION,
    vif_threshold: float = 5.0,
    normality_alpha: float = 0.05,
) -> PreprocessingReport:
    """Inspect and clean a DataFrame.

    Returns only the ``PreprocessingReport``. The cleaned DataFrame
    is available as the second return value for SDK callers that
    need it.
    """
    report, _ = _raw_clean(df, missing_strategy, vif_threshold, normality_alpha)
    return report


__all__ = [
    "MissingValueStrategy",
    "PreprocessingReport",
    "VariableReport",
    "clean_dataframe",
]

